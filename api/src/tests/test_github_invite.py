"""The optional org invite when a lead saves a GitHub handle (GH-02, D-20; T-04-41, T-04-42).

Every GitHub here is an `httpx.MockTransport`: no test reaches the network and no real invite is
ever sent. The token is a throwaway string.

The handle is saved and committed first; only then, with no session open, the api asks GitHub
`GET /users/{login}` → `GET /orgs/{org}/members/{login}` → `POST /orgs/{org}/invitations`, once,
never retrying, and reports `invited | already_member | failed (reason)` in the response. The
handle stays saved whatever GitHub answers. Without `send_invite` nothing is sent at all.
"""

from __future__ import annotations

import asyncio
import json
import time

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from src.api.v1 import users as users_routes
from src.core.config import settings
from src.core.db import SessionLocal, get_db
from src.core.security import hash_password
from src.integrations.github_client import (
    GitHubClient,
    GitHubForbidden,
    GitHubRateLimited,
    GitHubUnprocessable,
    InvalidRepoError,
)
from src.main import app
from src.models import User
from src.worker import runners

TOKEN = "github_pat_test_only_not_real_0123456789abcdef"
ORG = "ulbi-project-group-12"
IVAN_GH = 303


class FakeGitHub:
    """The three invite endpoints. Each answer is configurable; every request is recorded."""

    def __init__(self) -> None:
        self.user_status = 200
        self.member_status = 404
        self.invite_status = 201
        self.invite_headers: dict[str, str] = {}
        self.delay = 0.0
        self.requests: list[httpx.Request] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        path = request.url.path
        if request.method == "GET" and path.startswith("/users/"):
            login = path.removeprefix("/users/")
            if self.user_status == 200:
                return httpx.Response(200, json={"id": IVAN_GH, "login": login, "type": "User"})
            return httpx.Response(self.user_status, json={"message": "Not Found"})
        if request.method == "GET" and path.startswith(f"/orgs/{ORG}/members/"):
            return httpx.Response(self.member_status)
        if request.method == "POST" and path == f"/orgs/{ORG}/invitations":
            return httpx.Response(self.invite_status, json={"id": 1}, headers=self.invite_headers)
        return httpx.Response(418)

    @property
    def invites(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == "POST"]


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_ORG", ORG)
    monkeypatch.setattr(
        users_routes,
        "github_client",
        lambda: GitHubClient.maybe(settings, transport=httpx.MockTransport(fake)),
    )
    return fake


async def _handle(user_id: int) -> str | None:
    async with SessionLocal() as db:
        return (await db.get(User, user_id)).github_login


def _patch(client: AsyncClient, user_id: int, body: dict, headers: dict):
    return client.patch(f"/api/v1/users/{user_id}", json=body, headers=headers)


# ── The client methods (MockTransport) ──────────────────────────────────────────────────────


def _client(handler) -> GitHubClient:
    return GitHubClient(TOKEN, transport=httpx.MockTransport(handler))


async def test_get_user_returns_the_account_or_none():
    gh = _client(lambda r: httpx.Response(200, json={"id": 5, "login": "ivan-dev"}))
    assert (await gh.get_user("ivan-dev"))["id"] == 5
    gh = _client(lambda r: httpx.Response(404, json={}))
    assert await gh.get_user("ivan-dev") is None


async def test_is_member_reads_204_404_and_302():
    assert await _client(lambda r: httpx.Response(204)).is_member(ORG, "ivan-dev") is True
    assert await _client(lambda r: httpx.Response(404)).is_member(ORG, "ivan-dev") is False
    redirect = httpx.Response(302, headers={"location": "https://api.github.com/x"})
    assert await _client(lambda r: redirect).is_member(ORG, "ivan-dev") is False


async def test_invite_posts_the_invitee_id_as_a_direct_member():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(201, json={"id": 9})

    await _client(handler).invite(ORG, 303)
    (request,) = seen
    assert (request.method, request.url.path) == ("POST", f"/orgs/{ORG}/invitations")
    assert json.loads(request.content) == {"invitee_id": 303, "role": "direct_member"}
    assert request.headers["authorization"] == f"Bearer {TOKEN}"


async def test_invite_errors_map_to_the_client_error_classes():
    with pytest.raises(GitHubUnprocessable):
        await _client(lambda r: httpx.Response(422, json={})).invite(ORG, 303)
    with pytest.raises(GitHubForbidden):
        await _client(lambda r: httpx.Response(403, json={})).invite(ORG, 303)
    with pytest.raises(GitHubRateLimited):
        await _client(lambda r: httpx.Response(429, json={})).invite(ORG, 303)


@pytest.mark.parametrize("login", ["../orgs/x", "a/b", "", "a?b=1", "-a"])
async def test_a_bad_login_never_reaches_a_path(login):
    seen: list[httpx.Request] = []
    gh = _client(lambda r: seen.append(r) or httpx.Response(200, json={}))
    with pytest.raises(InvalidRepoError):
        await gh.get_user(login)
    with pytest.raises(InvalidRepoError):
        await gh.is_member(ORG, login)
    assert seen == []


@pytest.mark.parametrize("invitee", [0, -1, True, "303"])
async def test_a_bad_invitee_id_is_refused_before_any_request(invitee):
    seen: list[httpx.Request] = []
    gh = _client(lambda r: seen.append(r) or httpx.Response(201, json={}))
    with pytest.raises(InvalidRepoError):
        await gh.invite(ORG, invitee)
    assert seen == []


# ── The runner: never raises for a GitHub-side failure ─────────────────────────────────────


async def test_invite_to_org_maps_a_transport_failure_to_other():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom")

    outcome = await runners.invite_to_org(_client(handler), org=ORG, login="ivan-dev")
    assert (outcome.status, outcome.reason) == ("failed", "other")


async def test_invite_to_org_maps_a_rejected_token_to_forbidden():
    outcome = await runners.invite_to_org(
        _client(lambda r: httpx.Response(401, json={})), org=ORG, login="ivan-dev"
    )
    assert (outcome.status, outcome.reason) == ("failed", "forbidden")


# ── PATCH /users/{id} with send_invite ──────────────────────────────────────────────────────


async def test_tracer_invite_sent_after_the_handle_is_saved(
    client: AsyncClient, lead_auth, alice, github
):
    r = await _patch(client, alice.id, {"github_login": "ivan-dev", "send_invite": True}, lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["invite"] == {"status": "invited", "reason": None}
    assert body["github_login"] == "ivan-dev"
    assert [(q.method, q.url.path) for q in github.requests] == [
        ("GET", "/users/ivan-dev"),
        ("GET", f"/orgs/{ORG}/members/ivan-dev"),
        ("POST", f"/orgs/{ORG}/invitations"),
    ]
    assert json.loads(github.invites[0].content) == {
        "invitee_id": IVAN_GH,
        "role": "direct_member",
    }
    assert await _handle(alice.id) == "ivan-dev"


@pytest.mark.parametrize(
    ("setup", "expected", "posts"),
    [
        ({"user_status": 404}, {"status": "failed", "reason": "user_not_found"}, 0),
        ({"member_status": 204}, {"status": "already_member", "reason": None}, 0),
        ({"invite_status": 403}, {"status": "failed", "reason": "forbidden"}, 1),
        ({"invite_status": 429}, {"status": "failed", "reason": "rate_limited"}, 1),
        (
            {"invite_status": 403, "invite_headers": {"x-ratelimit-remaining": "0"}},
            {"status": "failed", "reason": "rate_limited"},
            1,
        ),
        ({"invite_status": 422}, {"status": "failed", "reason": "other"}, 1),
        ({"invite_status": 500}, {"status": "failed", "reason": "other"}, 1),
        ({"member_status": 302}, {"status": "invited", "reason": None}, 1),
    ],
)
async def test_every_outcome_keeps_the_handle(
    client: AsyncClient, lead_auth, alice, github, setup, expected, posts
):
    for key, value in setup.items():
        setattr(github, key, value)
    r = await _patch(client, alice.id, {"github_login": "ivan-dev", "send_invite": True}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["invite"] == expected
    assert len(github.invites) == posts  # one invite at most, never a retry
    assert await _handle(alice.id) == "ivan-dev"


async def test_no_send_invite_means_no_request_at_all(
    client: AsyncClient, lead_auth, alice, github
):
    r = await _patch(client, alice.id, {"github_login": "ivan-dev"}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["invite"] is None
    r = await _patch(
        client, alice.id, {"github_login": "ivan-dev", "send_invite": False}, lead_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["invite"] is None
    assert github.requests == []


async def test_send_invite_without_a_token_is_no_token_and_no_request(
    client: AsyncClient, lead_auth, alice, github, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    r = await _patch(client, alice.id, {"github_login": "ivan-dev", "send_invite": True}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["invite"] == {"status": "failed", "reason": "no_token"}
    assert github.requests == []
    assert await _handle(alice.id) == "ivan-dev"


async def test_send_invite_with_no_handle_is_422(client: AsyncClient, lead_auth, alice, github):
    r = await _patch(client, alice.id, {"send_invite": True}, lead_auth)
    assert r.status_code == 422
    assert r.json()["code"] == "github_login_invalid"
    r = await _patch(client, alice.id, {"github_login": None, "send_invite": True}, lead_auth)
    assert r.status_code == 422
    assert r.json()["code"] == "github_login_invalid"
    assert github.requests == []


async def test_send_invite_for_an_existing_handle_invites_it(
    client: AsyncClient, lead_auth, alice, github
):
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == alice.id).values(github_login="alice-gh"))
        await db.commit()
    r = await _patch(client, alice.id, {"send_invite": True}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["invite"]["status"] == "invited"
    assert github.requests[0].url.path == "/users/alice-gh"


async def test_a_failed_save_sends_no_invite(client: AsyncClient, lead_auth, alice, bob, github):
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == bob.id).values(github_login="ivan-dev"))
        await db.commit()
    r = await _patch(client, alice.id, {"github_login": "Ivan-Dev", "send_invite": True}, lead_auth)
    assert r.status_code == 409
    assert github.requests == []


async def test_a_member_cannot_send_an_invite(client: AsyncClient, member, member_auth, github):
    r = await _patch(client, member.id, {"send_invite": True}, member_auth)
    assert r.status_code == 403
    assert r.json()["code"] == "forbidden"
    assert github.requests == []


# ── POST /users with send_invite ────────────────────────────────────────────────────────────


async def test_create_with_an_invite_reports_it_next_to_the_password(
    client: AsyncClient, lead_auth, github
):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev", "send_invite": True},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["invite"] == {"status": "invited", "reason": None}
    assert len(body["temporary_password"]) == 16
    assert body["temporary_password"] not in json.dumps(body["invite"])
    assert len(github.invites) == 1


async def test_create_keeps_the_account_and_handle_when_the_invite_fails(
    client: AsyncClient, lead_auth, github
):
    github.user_status = 404
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev", "send_invite": True},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    assert r.json()["invite"] == {"status": "failed", "reason": "user_not_found"}
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == "ivan"))).scalar_one()
    assert user.github_login == "ivan-dev"


@pytest.mark.parametrize(
    "boom",
    [httpx.DecodingError("bad content-encoding"), RuntimeError("a bug in the runner")],
)
async def test_an_unexpected_invite_crash_keeps_the_temporary_password(
    client: AsyncClient, lead_auth, monkeypatch, github, boom, caplog
):
    """WR-06 (surface): the account is committed before the invite, so a crash the client does
    not map (httpx.DecodingError is a RequestError, not a TransportError) must not turn the
    create into a 500 and lose the one-time password. It is `failed` / `other`."""

    async def crash(*_a, **_k):
        raise boom

    monkeypatch.setattr(runners, "invite_to_org", crash)
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev", "send_invite": True},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["invite"] == {"status": "failed", "reason": "other"}
    assert len(body["temporary_password"]) == 16
    assert str(boom) not in caplog.text  # the class and the stack, never the message
    assert "org invite failed unexpectedly" in caplog.text and type(boom).__name__ in caplog.text
    assert body["temporary_password"] not in caplog.text
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == "ivan"))).scalar_one()
    assert user.github_login == "ivan-dev" and user.must_change_password


async def test_an_invite_crash_logs_its_stack_but_no_token_or_response_body(
    client: AsyncClient, lead_auth, monkeypatch, github, caplog
):
    """IN-05 R2: the catch-all logged only the class name, so a runner bug could not be found
    from the logs. It now logs the stack (file, line, function) of the exception and its cause,
    but no exception message: one that quotes the token or a GitHub response body stays out."""
    body_text = '{"message": "private response body", "documentation_url": "x"}'

    def helper_that_breaks() -> None:
        raise ValueError(f"GitHub answered {body_text}")

    async def crash(*_a, **_k):
        try:
            helper_that_breaks()
        except ValueError as inner:
            raise RuntimeError(f"Authorization: Bearer {TOKEN}") from inner

    monkeypatch.setattr(runners, "invite_to_org", crash)
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev", "send_invite": True},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    assert r.json()["invite"] == {"status": "failed", "reason": "other"}
    [record] = [rec for rec in caplog.records if "org invite failed" in rec.getMessage()]
    logged = record.getMessage()
    assert record.exc_info is None  # no logging traceback, which would print the message
    assert "RuntimeError" in logged and "ValueError" in logged
    assert "in crash" in logged and "in helper_that_breaks" in logged
    assert "test_github_invite.py" in logged
    # Source lines are code (the f-string template, not its value), so only values matter.
    for secret in (TOKEN, "private response body", r.json()["temporary_password"]):
        assert secret not in caplog.text


async def test_an_unexpected_invite_crash_on_patch_keeps_the_saved_handle(
    client: AsyncClient, lead_auth, alice, monkeypatch, github
):
    async def crash(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(runners, "invite_to_org", crash)
    r = await _patch(client, alice.id, {"github_login": "alice-gh", "send_invite": True}, lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["invite"] == {"status": "failed", "reason": "other"}
    assert await _handle(alice.id) == "alice-gh"


async def test_create_without_send_invite_has_no_invite(client: AsyncClient, lead_auth, github):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "ivan-dev"},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    assert r.json()["invite"] is None
    assert github.requests == []


async def test_create_with_send_invite_and_no_handle_is_422(client: AsyncClient, lead_auth, github):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "send_invite": True},
        headers=lead_auth,
    )
    assert r.status_code == 422
    assert r.json()["code"] == "github_login_invalid"
    assert github.requests == []
    async with SessionLocal() as db:
        found = await db.execute(select(User).where(User.username == "ivan"))
        assert found.scalar_one_or_none() is None


async def test_a_member_cannot_create_with_an_invite(client: AsyncClient, member_auth, github):
    r = await client.post(
        "/api/v1/users",
        json={"username": "ivan", "name": "Ivan", "github_login": "x", "send_invite": True},
        headers=member_auth,
    )
    assert r.status_code == 403
    assert github.requests == []


# ── No transaction is open while GitHub is slow (T-04-42) ───────────────────────────────────


async def test_no_transaction_is_open_while_the_invite_waits_on_github(
    client: AsyncClient, file_db, github
):
    first, second = file_db
    async with first() as db:
        for username, role in (("lead", "lead"), ("ivan", "member")):
            db.add(
                User(
                    username=username,
                    name=username.title(),
                    role=role,
                    password_hash=hash_password("pw-12345678"),
                    is_active=True,
                    must_change_password=False,
                )
            )
        await db.commit()
        ivan_id = (await db.execute(select(User.id).where(User.username == "ivan"))).scalar_one()

    async def _db():
        async with first() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    try:
        login = await client.post(
            "/api/v1/auth/login", json={"username": "lead", "password": "pw-12345678"}
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        github.delay = 2.0
        task = asyncio.create_task(
            _patch(client, ivan_id, {"github_login": "ivan-dev", "send_invite": True}, headers)
        )
        await asyncio.sleep(0.5)  # the handler is now waiting on GitHub
        assert not task.done()
        assert github.requests  # the invite sequence has started
        started = time.monotonic()
        async with second() as db:
            await db.execute(update(User).where(User.id == ivan_id).values(name="Ivan 2"))
            await db.commit()
        assert time.monotonic() - started < 1.0
        r = await task
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200, r.text
    assert r.json()["invite"] == {"status": "invited", "reason": None}
    async with second() as db:
        ivan = await db.get(User, ivan_id)
        assert (ivan.github_login, ivan.name) == ("ivan-dev", "Ivan 2")
