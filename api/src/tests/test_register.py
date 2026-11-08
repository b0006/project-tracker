"""Self-registration through `/group12`, gated by GitHub org membership (Phase 5.1, AUTH-PL-04,
-05, -06; D-27..D-32; T-05.1-56..63).

Every GitHub here is an `httpx.MockTransport` behind the `auth.github_client` seam: no test
reaches the network. The token is a throwaway string. The mail backend is `console`, so a
registration only queues an outbox row; nothing is sent.
"""

from __future__ import annotations

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.api.v1 import auth as auth_routes
from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.github_client import GitHubClient
from src.models import Notification, OutboundEmail, User

REGISTER = "/api/v1/auth/register"
TOKEN = "github_pat_test_only_not_real_0123456789abcdef"
ORG = "ulbi-project-group-12"
IVAN_GH = 303
_PW = "ivan-pass-2026"


def _body(**overrides) -> dict:
    body = {
        "github_login": "ivan-dev",
        "username": "ivan",
        "name": "Ivan Petrov",
        "email": "Ivan@Example.com",
        "password": _PW,
        "telegram_handle": "@ivan_tg",
    }
    body.update(overrides)
    return body


class FakeGitHub:
    """`GET /users/{login}` and `GET /orgs/{org}/members/{login}`. Each answer is configurable
    and every request is recorded; anything else is a 418, so a stray call fails loudly."""

    def __init__(self) -> None:
        self.user_status = 200
        self.user_body: dict | None = {"login": "Ivan-Dev", "id": IVAN_GH, "type": "User"}
        self.member_status = 204
        self.member_headers: dict[str, str] = {}
        self.raise_on: str | None = None  # "users" | "members": raise `raise_with` there
        self.raise_with: type[Exception] = httpx.ConnectTimeout
        self.on_request = None  # called with the request before answering
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.on_request is not None:
            self.on_request(request)
        path = request.url.path
        if request.method == "GET" and path.startswith("/users/"):
            if self.raise_on == "users":
                raise self.raise_with("boom", request=request)
            if self.user_status == 200:
                return httpx.Response(200, json=self.user_body)
            return httpx.Response(self.user_status, json={"message": "Not Found"})
        if request.method == "GET" and path.startswith(f"/orgs/{ORG}/members/"):
            if self.raise_on == "members":
                raise self.raise_with("boom", request=request)
            return httpx.Response(self.member_status, headers=self.member_headers)
        return httpx.Response(418)

    @property
    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi counts in process memory: start and end clean, and lift the limits so no test here
    # trips a 429 by accident (05.1-18 tests the limits themselves).
    monkeypatch.setattr(settings, "REGISTER_RATE_LIMIT", "100000/minute")
    monkeypatch.setattr(settings, "REGISTER_GLOBAL_RATE_LIMIT", "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_ORG", ORG)
    monkeypatch.setattr(
        auth_routes,
        "github_client",
        lambda: GitHubClient.maybe(settings, transport=httpx.MockTransport(fake)),
    )
    return fake


async def _users(**where) -> list[User]:
    async with SessionLocal() as db:
        stmt = select(User).where(User.is_system.is_(False))
        for key, value in where.items():
            stmt = stmt.where(getattr(User, key) == value)
        return list((await db.execute(stmt.order_by(User.id))).scalars().all())


async def _count(model, *where) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar()


# ── The tracer: a member of the org registers and is signed in ─────────────────────────────


async def test_tracer_an_org_member_registers_and_is_signed_in_as_a_new_member(
    client: AsyncClient, github: FakeGitHub, lead, mk_user
):
    second_lead = await mk_user("lead2", "Second Lead", role="lead")

    r = await client.post(REGISTER, json=_body())

    assert r.status_code == 201, r.text
    body = r.json()
    assert body["access_token"]
    assert body["user"]["username"] == "ivan"
    assert body["user"]["role"] == "member"
    assert settings.REFRESH_TOKEN_COOKIE_NAME in r.cookies
    # GitHub was asked with the typed login, then the members call with the canonical one.
    assert github.paths == ["/users/ivan-dev", f"/orgs/{ORG}/members/Ivan-Dev"]
    assert all(req.headers["authorization"] == f"Bearer {TOKEN}" for req in github.requests)

    [user] = await _users(username="ivan")
    assert user.role == "member"
    assert user.is_active is True
    assert user.must_change_password is False
    assert user.name == "Ivan Petrov"
    assert user.email == "Ivan@Example.com"
    assert user.email_verified_at is None
    assert user.telegram_handle == "ivan_tg"
    assert user.github_login == "Ivan-Dev"
    assert user.github_user_id == IVAN_GH
    assert user.self_registered_at is not None

    async with SessionLocal() as db:
        mails = (await db.execute(select(OutboundEmail))).scalars().all()
        notices = (
            (await db.execute(select(Notification).order_by(Notification.user_id))).scalars().all()
        )
    assert [(m.kind, m.to_email) for m in mails] == [("verify_email", "Ivan@Example.com")]
    assert [(n.user_id, n.reason, n.subject_user_id, n.link) for n in notices] == [
        (lead.id, "member_joined", user.id, f"/users?user={user.id}"),
        (second_lead.id, "member_joined", user.id, f"/users?user={user.id}"),
    ]

    # The session works at once.
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200 and me.json()["username"] == "ivan"
