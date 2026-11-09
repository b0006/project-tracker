"""Self-registration through `/group12`, gated by GitHub org membership (Phase 5.1, AUTH-PL-04,
-05, -06; D-27..D-32; T-05.1-56..63).

Every GitHub here is an `httpx.MockTransport` behind the `auth.github_client` seam: no test
reaches the network. The token is a throwaway string. The mail backend is `console`, so a
registration only queues an outbox row; nothing is sent.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import time_machine
from httpx import ASGITransport, AsyncClient
from limits import parse
from sqlalchemy import func, insert, select, update

from src.api.v1 import auth as auth_routes
from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal, get_db
from src.integrations.github_client import GitHubClient
from src.main import app
from src.models import GithubUnmappedAccount, Notification, OutboundEmail, User
from src.services import registration_service, user_service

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
    monkeypatch.setattr(settings, "REGISTER_PER_LOGIN_RATE_LIMIT", "100000/minute")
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


# ── Shared checks ────────────────────────────────────────────────────────────────────────────

NOT_MEMBER_DETAIL = (
    "This GitHub account is not in the ulbi-project-group-12 organization. Ask your team lead "
    "to add you, then try again."
)
UNAVAILABLE_DETAIL = (
    "Registration is temporarily unavailable. Try again later or ask your team lead."
)
TAKEN_DETAIL = (
    "This GitHub account already has a tracker account. Sign in instead, or ask your team lead."
)


async def _assert_no_registration() -> None:
    """A refusal leaves no account, no mail and no bell notice behind."""
    assert await _users(username="ivan") == []
    assert await _count(OutboundEmail) == 0
    assert await _count(Notification) == 0


async def _assert_nothing_written() -> None:
    await _assert_no_registration()
    assert await _count(User, func.lower(User.email) == "ivan@example.com") == 0


def _assert_error(r, status: int, code: str, detail: str | None = None) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text
    if detail is not None:
        assert r.json()["detail"] == detail


async def _set(user_id: int, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


# ── Not a member: 403 not_org_member (D-29) ─────────────────────────────────────────────────


async def test_a_login_github_does_not_know_is_not_an_org_member(
    client: AsyncClient, github: FakeGitHub, lead
):
    github.user_status = 404
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 403, "not_org_member", NOT_MEMBER_DETAIL)
    assert github.paths == ["/users/ivan-dev"]  # no members call for an unknown account
    await _assert_nothing_written()


async def test_a_github_account_outside_the_org_is_not_an_org_member(
    client: AsyncClient, github: FakeGitHub, lead
):
    github.member_status = 404
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 403, "not_org_member", NOT_MEMBER_DETAIL)
    assert github.paths == ["/users/ivan-dev", f"/orgs/{ORG}/members/Ivan-Dev"]
    await _assert_nothing_written()


# ── Fail closed: 503 registration_unavailable (D-29, T-05.1-58) ────────────────────────────


@pytest.mark.parametrize(
    ("status", "headers"),
    [
        (302, {"location": f"https://api.github.com/orgs/{ORG}/public_members/Ivan-Dev"}),
        (401, {}),
        (403, {"x-ratelimit-remaining": "0"}),
        (403, {"retry-after": "60"}),
        (403, {}),
        (429, {}),
        (500, {}),
        (502, {}),
        (503, {}),
        (200, {}),  # a 2xx that is not 204 is not a yes
    ],
)
async def test_any_other_members_answer_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, status, headers
):
    github.member_status = status
    github.member_headers = headers
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert len(github.requests) == 2  # never follows the 302, never retries
    await _assert_nothing_written()


@pytest.mark.parametrize("status", [301, 401, 403, 429, 500, 503])
async def test_a_users_lookup_that_is_not_200_or_404_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, status
):
    github.user_status = status
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert github.paths == ["/users/ivan-dev"]
    await _assert_nothing_written()


@pytest.mark.parametrize(
    ("where", "error"),
    [
        ("members", httpx.ConnectTimeout),
        ("members", httpx.ReadTimeout),
        ("users", httpx.ConnectTimeout),
        ("users", httpx.ConnectError),
    ],
)
async def test_a_timeout_or_transport_error_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, where, error
):
    github.raise_on, github.raise_with = where, error
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    await _assert_nothing_written()


async def test_no_github_token_fails_closed_without_asking_github(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")  # the seam now yields None
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert github.requests == []
    await _assert_nothing_written()


@pytest.mark.parametrize("org", ["", "   "])
async def test_a_blank_github_org_fails_closed_without_asking_github(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch, org
):
    monkeypatch.setattr(settings, "GITHUB_ORG", org)
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert github.requests == []
    await _assert_nothing_written()


async def test_a_github_org_that_is_not_an_org_handle_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_ORG", "not/an-org")
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert not any(p.startswith("/orgs/") for p in github.paths)
    await _assert_nothing_written()


@pytest.mark.parametrize(
    "user_body",
    [
        {"login": "Ivan-Dev"},  # no id
        {"login": "Ivan-Dev", "id": "303"},  # id as a string
        {"login": "Ivan-Dev", "id": True},  # a bool is not an id
        {"login": "Ivan-Dev", "id": 303.0},
        {"id": IVAN_GH},  # no login
        {"login": 303, "id": IVAN_GH},
    ],
)
async def test_a_users_body_without_a_login_and_an_integer_id_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, user_body
):
    github.user_body = user_body
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert github.paths == ["/users/ivan-dev"]
    await _assert_nothing_written()


@pytest.mark.parametrize(
    "user_body",
    [
        {"login": "someone-else", "id": IVAN_GH},  # GitHub answered for another account
        {"login": "ivan-dev/../x", "id": IVAN_GH},  # not a GitHub handle at all
        {"login": "Ivan-Dev", "id": 0},
        {"login": "Ivan-Dev", "id": -303},
    ],
)
async def test_a_users_body_that_does_not_name_the_typed_account_fails_closed(
    client: AsyncClient, github: FakeGitHub, lead, user_body
):
    """The members call and the binding only ever use an id and a login GitHub returned for the
    handle that was typed (case aside): anything else is not trusted (fail closed)."""
    github.user_body = user_body
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 503, "registration_unavailable", UNAVAILABLE_DETAIL)
    assert github.paths == ["/users/ivan-dev"]
    await _assert_nothing_written()


# ── One account per GitHub account: 409 github_account_taken (D-28, T-05.1-59) ─────────────


@pytest.mark.parametrize("holder", ["active", "deactivated", "system"])
async def test_a_github_id_already_bound_to_any_account_is_taken(
    client: AsyncClient, github: FakeGitHub, lead, mk_user, holder
):
    if holder == "system":
        async with SessionLocal() as db:
            system = await user_service.github_system_user(db)
            system.github_user_id = IVAN_GH
            await db.commit()
    else:
        other = await mk_user("boris", "Boris")
        await _set(other.id, github_user_id=IVAN_GH, is_active=holder == "active")
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "github_account_taken", TAKEN_DETAIL)
    await _assert_nothing_written()


async def test_a_github_login_already_bound_in_another_case_is_taken(
    client: AsyncClient, github: FakeGitHub, lead, mk_user
):
    other = await mk_user("boris", "Boris")
    await _set(other.id, github_login="ivan-dev", github_user_id=999)
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "github_account_taken", TAKEN_DETAIL)
    await _assert_nothing_written()


async def test_a_registration_that_loses_the_unique_index_race_is_taken(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch
):
    """If another write binds the GitHub id between the checks and the insert, the unique index
    refuses the insert and the answer is still github_account_taken."""
    real = user_service._check_telegram_free

    async def racing(db, handle, *, user_id):
        await real(db, handle, user_id=user_id)
        await db.execute(
            insert(User).values(
                username="racer",
                name="Racer",
                password_hash="x",
                is_active=True,
                role="member",
                must_change_password=False,
                token_version=0,
                is_system=False,
                github_user_id=IVAN_GH,
            )
        )

    monkeypatch.setattr(user_service, "_check_telegram_free", racing)
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "github_account_taken", TAKEN_DETAIL)
    assert await _users(username="racer") == []  # the adapter never committed
    await _assert_nothing_written()


# ── The other identifiers and the field rules (D-19) ───────────────────────────────────────


async def test_a_username_taken_in_any_case_is_username_taken(
    client: AsyncClient, github: FakeGitHub, lead, mk_user
):
    await mk_user("IVAN", "Other Ivan")
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "username_taken")
    assert await _count(OutboundEmail) == 0 and await _count(Notification) == 0


async def test_an_email_taken_in_any_case_is_email_taken(
    client: AsyncClient, github: FakeGitHub, lead, mk_user
):
    other = await mk_user("boris", "Boris")
    await _set(other.id, email="ivan@EXAMPLE.com")
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "email_taken")
    await _assert_no_registration()  # boris keeps that address


async def test_a_telegram_handle_taken_in_any_case_is_telegram_taken(
    client: AsyncClient, github: FakeGitHub, lead, mk_user
):
    other = await mk_user("boris", "Boris")
    await _set(other.id, telegram_handle="IVAN_TG")
    r = await client.post(REGISTER, json=_body())
    _assert_error(r, 409, "telegram_taken")
    await _assert_nothing_written()


@pytest.mark.parametrize(
    ("overrides", "status", "code"),
    [
        ({"username": "github"}, 409, "username_taken"),
        ({"username": "ME"}, 409, "username_taken"),
        ({"username": "bad name!"}, 400, "username_invalid"),
        ({"email": "nope"}, 400, "email_invalid"),
        ({"email": "   "}, 400, "email_invalid"),
        ({"telegram_handle": "abc"}, 400, "telegram_invalid"),
        ({"telegram_handle": "@"}, 400, "telegram_invalid"),
        ({"github_login": "-bad-"}, 422, "github_login_invalid"),
        ({"github_login": "  "}, 422, "github_login_invalid"),
        ({"password": "nine-char"}, 400, "password_too_short"),
        (
            {"username": "ivan-petrov1", "password": "IVAN-PETROV1"},
            400,
            "password_matches_username",
        ),
        ({"name": "   "}, 422, "invalid_input"),
        ({"role": "lead"}, 422, None),
        ({"is_active": False}, 422, None),
    ],
)
async def test_a_validation_failure_is_refused_before_github_is_asked(
    client: AsyncClient, github: FakeGitHub, lead, overrides, status, code
):
    r = await client.post(REGISTER, json=_body(**overrides))
    assert r.status_code == status, r.text
    if code is not None:
        assert r.json()["code"] == code, r.text
    assert github.requests == []  # validation needs no network and no DB
    await _assert_nothing_written()


async def test_a_body_with_a_role_never_makes_a_lead(client: AsyncClient, github: FakeGitHub, lead):
    r = await client.post(REGISTER, json=_body(role="lead"))
    assert r.status_code == 422
    assert r.json()["errors"][0]["loc"] == ["body", "role"]
    assert await _count(User, User.role == "lead") == 1  # only the fixture lead


@pytest.mark.parametrize(
    "missing", ["github_login", "username", "name", "email", "password", "telegram_handle"]
)
async def test_every_field_is_required(client: AsyncClient, github: FakeGitHub, lead, missing):
    body = _body()
    del body[missing]
    r = await client.post(REGISTER, json=body)
    assert r.status_code == 422, r.text
    assert github.requests == []


# ── The time zone (Phase 7, D-02, D-03) ──────────────────────────────────────────────────────


@pytest.mark.parametrize("extra", [{}, {"timezone": None}, {"timezone": "Europe/Moscow"}])
async def test_no_zone_or_the_team_zone_registers_on_the_team_default(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch, extra
):
    monkeypatch.setattr(settings, "TEAM_TZ", "Europe/Moscow")
    r = await client.post(REGISTER, json=_body(**extra))
    assert r.status_code == 201, r.text
    [user] = await _users(username="ivan")
    assert user.timezone is None  # NULL: the team default, moves with TEAM_TZ
    assert r.json()["user"]["timezone"] == "Europe/Moscow"
    assert r.json()["user"]["timezone_is_default"] is True


@pytest.mark.parametrize("zone", ["UTC+3", "europe/berlin", " Europe/Berlin", "Etc/GMT-3", ""])
async def test_an_invalid_zone_is_refused_before_argon2_and_github(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch, zone
):
    hashed: list[str] = []

    async def counting_hash(plain: str) -> str:
        hashed.append("x")
        return "never-stored"

    monkeypatch.setattr(user_service, "_hash", counting_hash)
    r = await client.post(REGISTER, json=_body(timezone=zone))
    # The detail never echoes the value.
    _assert_error(r, 422, "invalid_timezone", "Pick a time zone from the list.")
    assert r.json()["field"] == "timezone"
    assert github.requests == []
    assert hashed == []
    await _assert_nothing_written()


# ── The network rule: no transaction while GitHub or Argon2 runs (T-05.1-61) ───────────────


@pytest.fixture
def captured_session():
    """Override get_db and expose the request's session, so a test can look at its state."""
    box: dict = {}

    async def _get_db():
        async with SessionLocal() as db:
            box["db"] = db
            yield db

    app.dependency_overrides[get_db] = _get_db
    try:
        yield box
    finally:
        app.dependency_overrides.pop(get_db, None)


async def test_no_transaction_is_open_while_github_answers_or_argon2_runs(
    client: AsyncClient, github: FakeGitHub, lead, captured_session, monkeypatch
):
    seen: list[tuple[str, bool]] = []
    github.on_request = lambda request: seen.append(
        (request.url.path, captured_session["db"].in_transaction())
    )
    argon: list[dict] = []
    real_hash = user_service.hash_password

    def recording_hash(plain: str) -> str:
        argon.append(
            {
                "on_loop": threading.current_thread() is threading.main_thread(),
                "in_txn": captured_session["db"].in_transaction(),
            }
        )
        return real_hash(plain)

    monkeypatch.setattr(user_service, "hash_password", recording_hash)

    r = await client.post(REGISTER, json=_body())

    assert r.status_code == 201, r.text
    assert seen == [("/users/ivan-dev", False), (f"/orgs/{ORG}/members/Ivan-Dev", False)]
    assert argon == [{"on_loop": False, "in_txn": False}]


# ── What a registration does around the account (D-21, D-22, D-32) ─────────────────────────


async def _unmapped(github_user_id: int, login: str, *, dismissed: bool = False) -> int:
    async with SessionLocal() as db:
        row = GithubUnmappedAccount(
            github_user_id=github_user_id,
            login=login,
            dismissed_at=datetime.now(UTC) if dismissed else None,
        )
        db.add(row)
        await db.commit()
        return row.id


async def test_the_unmapped_prompt_for_the_same_github_id_is_resolved(
    client: AsyncClient, github: FakeGitHub, lead
):
    same = await _unmapped(IVAN_GH, "Ivan-Dev")
    other = await _unmapped(404, "someone")
    r = await client.post(REGISTER, json=_body())
    assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        assert await db.get(GithubUnmappedAccount, same) is None
        assert await db.get(GithubUnmappedAccount, other) is not None


async def test_only_active_human_leads_are_told(
    client: AsyncClient, github: FakeGitHub, lead, mk_user, member
):
    gone = await mk_user("oldlead", "Old Lead", role="lead")
    await _set(gone.id, is_active=False)
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        system.role = "lead"
        await db.commit()
        system_id = system.id
    r = await client.post(REGISTER, json=_body())
    assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        told = (await db.execute(select(Notification.user_id))).scalars().all()
    assert told == [lead.id]
    assert gone.id not in told and system_id not in told and member.id not in told


async def test_the_audit_line_names_the_ids_and_nothing_secret(
    client: AsyncClient, github: FakeGitHub, lead, caplog
):
    # INFO, the production level: aiosqlite's DEBUG lines echo SQL parameters, which no
    # deployment logs.
    with caplog.at_level(logging.INFO):
        r = await client.post(REGISTER, json=_body())
    assert r.status_code == 201, r.text
    [user] = await _users(username="ivan")
    text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert f"self-registration user={user.id} github_user_id={IVAN_GH}" in text
    for secret in (_PW, "Ivan@Example.com", "ivan@example.com", "ivan_tg", TOKEN):
        assert secret not in text


async def test_the_new_member_can_sign_in_with_the_password_afterwards(
    client: AsyncClient, github: FakeGitHub, lead
):
    r = await client.post(REGISTER, json=_body())
    assert r.status_code == 201, r.text
    for ident in ("ivan", "IVAN@example.com"):
        login = await client.post("/api/v1/auth/login", json={"username": ident, "password": _PW})
        assert login.status_code == 200, login.text


async def test_the_service_validates_without_touching_the_db():
    """`validate` is pure: no session is passed and none is needed."""
    from src.schemas import RegisterRequest

    inp = registration_service.validate(RegisterRequest(**_body(github_login="@ivan-dev ")))
    assert (inp.github_login, inp.username, inp.email, inp.telegram_handle) == (
        "ivan-dev",
        "ivan",
        "Ivan@Example.com",
        "ivan_tg",
    )


# ── Rate limits: per client, for all clients, per GitHub login (D-30, 05.1-18) ───────────────

PETR_GH = 404


def _limits(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    """Set the register limits for one test (the autouse fixture lifts all three)."""
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def _assert_rate_limited(r) -> None:
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited", r.text


async def test_tracer_one_github_login_is_capped_before_argon2_and_github(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_PER_LOGIN_RATE_LIMIT="2/hour")
    hashed: list[str] = []
    real_hash = registration_service.hash_password

    async def counting_hash(inp):
        hashed.append(inp.github_login)
        return await real_hash(inp)

    monkeypatch.setattr(registration_service, "hash_password", counting_hash)
    github.member_status = 404  # GitHub refuses: nothing is written, the attempt still counts

    codes = [(await client.post(REGISTER, json=_body())).status_code for _ in range(2)]
    assert codes == [403, 403]
    third = await client.post(REGISTER, json=_body())
    _assert_rate_limited(third)
    # Only the first two attempts reached GitHub and Argon2.
    assert github.paths == [
        "/users/ivan-dev",
        f"/orgs/{ORG}/members/Ivan-Dev",
        "/users/ivan-dev",
        f"/orgs/{ORG}/members/Ivan-Dev",
    ]
    assert hashed == ["ivan-dev", "ivan-dev"]

    # Another login is not affected.
    github.user_body = {"login": "petr-dev", "id": PETR_GH, "type": "User"}
    r = await client.post(
        REGISTER, json=_body(github_login="petr-dev", username="petr", email="petr@example.com")
    )
    _assert_error(r, 403, "not_org_member")
    assert github.paths[-2:] == ["/users/petr-dev", f"/orgs/{ORG}/members/petr-dev"]
    assert hashed[-1] == "petr-dev"
    await _assert_nothing_written()


def _client_at(address: str) -> AsyncClient:
    """A client whose requests come from `address` (slowapi keys the per-client limit on it)."""
    transport = ASGITransport(app=app, client=(address, 1234))
    return AsyncClient(transport=transport, base_url="http://test")


async def test_one_client_over_its_limit_is_refused_before_github(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_RATE_LIMIT="2/hour")
    github.member_status = 404
    logins = ["ivan-dev", "petr-dev", "oleg-dev"]  # three logins: the per-login cap is not it
    results = []
    for login in logins:
        github.user_body = {"login": login, "id": IVAN_GH, "type": "User"}
        results.append(await client.post(REGISTER, json=_body(github_login=login)))
    assert [r.status_code for r in results[:2]] == [403, 403]
    _assert_rate_limited(results[2])
    assert "/users/oleg-dev" not in github.paths  # the refused attempt never reached GitHub
    assert len(github.requests) == 4

    # Another client address still gets through.
    async with _client_at("198.51.100.7") as other:
        r = await other.post(REGISTER, json=_body(github_login="oleg-dev"))
    _assert_error(r, 403, "not_org_member")


async def test_all_clients_together_are_capped(
    github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_GLOBAL_RATE_LIMIT="3/hour")
    github.member_status = 404
    codes = []
    for n in range(4):
        async with _client_at(f"198.51.100.{n + 1}") as c:
            codes.append(await c.post(REGISTER, json=_body()))
    assert [r.status_code for r in codes[:3]] == [403, 403, 403]
    _assert_rate_limited(codes[3])
    assert len(github.requests) == 6  # three attempts reached GitHub, the fourth did not


def test_the_per_client_register_limit_is_evaluated_before_the_global_one():
    # Both limits are callables, so slowapi keeps them in `_dynamic_route_limits` (not
    # `_route_limits`) and evaluates them in list order, bottom decorator first. It stops at the
    # first refusal, so a client over its own limit never spends the global bucket.
    name = "src.api.v1.auth.register"
    assert name not in limiter._route_limits
    groups = limiter._dynamic_route_limits[name]
    assert [g.key_function.__name__ for g in groups] == [
        "get_remote_address",
        "_register_global_key",
    ]


async def test_one_client_over_its_limit_does_not_drain_the_global_bucket(
    github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_RATE_LIMIT="2/hour", REGISTER_GLOBAL_RATE_LIMIT="3/hour")
    github.member_status = 404
    async with _client_at("198.51.100.1") as greedy:
        codes = [(await greedy.post(REGISTER, json=_body())).status_code for _ in range(5)]
    assert codes == [403, 403, 429, 429, 429]
    async with _client_at("198.51.100.2") as polite:
        first = await polite.post(REGISTER, json=_body())
        second = await polite.post(REGISTER, json=_body())
    _assert_error(first, 403, "not_org_member")  # the global bucket had one attempt left
    _assert_rate_limited(second)


async def test_every_spelling_of_one_login_shares_the_per_login_cap(
    github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_PER_LOGIN_RATE_LIMIT="2/hour")
    github.member_status = 404
    # Different client addresses: the cap is per login, for all clients together.
    results = []
    for n, login in enumerate(["IVAN-DEV", "@ivan-dev", "ivan-dev"]):
        async with _client_at(f"198.51.100.{n + 1}") as c:
            results.append(await c.post(REGISTER, json=_body(github_login=login)))
    assert [r.status_code for r in results[:2]] == [403, 403]
    _assert_rate_limited(results[2])
    assert github.paths.count(f"/orgs/{ORG}/members/Ivan-Dev") == 2


async def test_the_per_login_cap_frees_up_after_an_hour_and_on_reset(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_PER_LOGIN_RATE_LIMIT="2/hour")
    github.member_status = 404
    t0 = datetime(2026, 11, 11, 9, 0, tzinfo=UTC)
    with time_machine.travel(t0, tick=False) as traveller:
        for _ in range(2):
            _assert_error(await client.post(REGISTER, json=_body()), 403, "not_org_member")
        _assert_rate_limited(await client.post(REGISTER, json=_body()))
        traveller.move_to(t0 + timedelta(minutes=59))
        _assert_rate_limited(await client.post(REGISTER, json=_body()))
        traveller.move_to(t0 + timedelta(hours=1, seconds=1))
        _assert_error(await client.post(REGISTER, json=_body()), 403, "not_org_member")
        _assert_error(await client.post(REGISTER, json=_body()), 403, "not_org_member")
        _assert_rate_limited(await client.post(REGISTER, json=_body()))
        limiter.reset()
        _assert_error(await client.post(REGISTER, json=_body()), 403, "not_org_member")


async def test_a_validation_failure_spends_no_per_login_attempt(
    client: AsyncClient, github: FakeGitHub, lead, monkeypatch: pytest.MonkeyPatch
):
    _limits(monkeypatch, REGISTER_PER_LOGIN_RATE_LIMIT="1/hour")
    item = parse("1/hour")
    for _ in range(3):
        r = await client.post(REGISTER, json=_body(github_login="-bad-"))
        assert r.status_code in (400, 422), r.text
        assert r.json()["code"] != "rate_limited"
    for _ in range(3):  # a valid login with a bad password: refused before the cap too
        r = await client.post(REGISTER, json=_body(password="short"))
        assert r.status_code in (400, 422), r.text
        assert r.json()["code"] != "rate_limited"
    assert github.requests == []
    for login in ("-bad-", "ivan-dev"):
        assert limiter.limiter.get_window_stats(item, "register-login", login).remaining == 1

    github.member_status = 404
    _assert_error(await client.post(REGISTER, json=_body()), 403, "not_org_member")
    _assert_rate_limited(await client.post(REGISTER, json=_body()))


async def test_options_report_registration_only_with_a_token_and_an_org(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_ORG", ORG)
    assert (await client.get("/api/v1/auth/options")).json()["registration"] is True
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    assert (await client.get("/api/v1/auth/options")).json()["registration"] is False
