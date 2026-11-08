"""The fresh-link window (AUTH-PL-02, D-10, D-03, D-11, D-24, A3): forgot password is an
email-link sign-in, then a new password without the old one.

Within 15 minutes of spending a sign-in link, the access JWT (`amr: "link"`, `auth_time`) lets
`POST /auth/change-password` and an own email change on `PATCH /users/{id}` go without the
current password. Everything else (a password login, a refreshed token, a `skut_` API token, an
old or malformed claim) still needs it: 400 `invalid_current_password`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
import time_machine
from fastapi.security import HTTPAuthorizationCredentials
from httpx import AsyncClient
from sqlalchemy import select

from src.api.v1.auth import limiter
from src.core import deps
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import create_access_token, decode_token, generate_api_token
from src.models import ApiToken, AuthLink, User
from src.services import auth_link_service

CONSUME = "/api/v1/auth/email-link/consume"
CHANGE = "/api/v1/auth/change-password"
REFRESH = "/api/v1/auth/refresh"
LOGIN = "/api/v1/auth/login"
NEW_PW = "a-new-password-123"
_COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME
T0 = datetime(2026, 11, 9, 10, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch):
    # slowapi keeps its counters in process memory: start and end clean.
    for name in ("LINK_SPEND_RATE_LIMIT", "LINK_SPEND_GLOBAL_RATE_LIMIT"):
        monkeypatch.setattr(settings, name, "100000/minute")
    limiter.reset()
    yield
    limiter.reset()


async def _issue(user_id: int, purpose: str = "login") -> str:
    """Issue a sign-in link for `user_id` the way the services do, and return its raw token."""
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        assert user is not None
        issued = await auth_link_service.create_link(
            db,
            user=user,
            purpose=purpose,
            ttl=timedelta(minutes=15) if purpose == "login" else timedelta(hours=24),
            email=user.email,
            created_by_id=None,
            with_code=False,
            now=datetime.now(UTC),
        )
        await db.commit()
        return issued.token


async def _link_session(client: AsyncClient, user_id: int) -> tuple[str, str]:
    """Spend a fresh login link: (access JWT with amr=link, refresh cookie)."""
    token = await _issue(user_id)
    client.cookies.clear()
    r = await client.post(CONSUME, json={"token": token})
    assert r.status_code == 200, r.text
    refresh = r.cookies[_COOKIE]
    client.cookies.clear()
    return r.json()["access_token"], refresh


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_tracer_link_sign_in_then_new_password_without_the_old_one(
    client: AsyncClient, member: User
):
    access, old_refresh = await _link_session(client, member.id)
    assert decode_token(access).amr == "link"

    r = await client.post(CHANGE, json={"new_password": NEW_PW}, headers=_bearer(access))
    assert r.status_code == 200, r.text
    body = r.json()
    new_access = decode_token(body["access_token"])
    assert new_access.amr is None and new_access.auth_time is None
    assert body["user"]["id"] == member.id
    client.cookies.clear()

    # token_version was bumped: the link session's refresh cookie is dead.
    client.cookies.set(_COOKIE, old_refresh)
    r = await client.post(REFRESH)
    client.cookies.clear()
    assert r.status_code == 401, r.text

    r = await client.post(LOGIN, json={"username": member.username, "password": NEW_PW})
    assert r.status_code == 200, r.text


# ── helpers for the behaviour tests ────────────────────────────────────────────


def _at(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _change(client: AsyncClient, token: str, **body):
    return await client.post(CHANGE, json={"new_password": NEW_PW, **body}, headers=_bearer(token))


def _refused(r) -> None:
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_current_password"


async def _db_user(user_id: int) -> User:
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
        assert user is not None
        return user


def _forged(user: User, *, amr: object, auth_time: datetime) -> str:
    """An access JWT signed with the test secret, as if minted by a link sign-in."""
    now = datetime.now(UTC)
    payload = {
        "jti": "forged",
        "sub": str(user.id),
        "typ": "access",
        "username": user.username,
        "name": user.name,
        "iat": now,
        "exp": now + timedelta(hours=1),
        "tv": user.token_version or 0,
        "amr": amr,
        "auth_time": int(auth_time.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


# ── the window closes on time ──────────────────────────────────────────────────


async def test_the_window_is_open_at_14_59_and_closed_at_15_01(client: AsyncClient, member: User):
    with _at(T0) as clock:
        access, _ = await _link_session(client, member.id)
        clock.move_to(T0 + timedelta(minutes=14, seconds=59))
        r = await _change(client, access)
        assert r.status_code == 200, r.text

    t1 = T0 + timedelta(hours=1)
    with _at(t1) as clock:
        access, _ = await _link_session(client, member.id)
        clock.move_to(t1 + timedelta(minutes=15, seconds=1))
        _refused(await _change(client, access, new_password="another-password-456"))
    # Nothing changed: the first new password still signs in.
    r = await client.post(LOGIN, json={"username": member.username, "password": NEW_PW})
    assert r.status_code == 200, r.text


def test_link_window_open_bounds():
    assert deps.link_window_open(T0, T0) is True
    assert deps.link_window_open(T0, T0 + deps.LINK_WINDOW - timedelta(seconds=1)) is True
    assert deps.link_window_open(T0, T0 + deps.LINK_WINDOW) is False
    assert deps.link_window_open(T0, T0 - timedelta(seconds=1)) is False  # auth_time in the future
    assert deps.link_window_open(None, T0) is False


# ── it cannot be stretched or forged ───────────────────────────────────────────


async def test_a_password_session_still_needs_the_current_password(
    client: AsyncClient, member: User, member_auth: dict
):
    r = await client.post(CHANGE, json={"new_password": NEW_PW}, headers=member_auth)
    _refused(r)
    r = await client.post(
        CHANGE,
        json={"new_password": NEW_PW, "current_password": "pw-12345678"},
        headers=member_auth,
    )
    assert r.status_code == 200, r.text


async def test_a_refreshed_token_cannot_skip_the_current_password(
    client: AsyncClient, member: User
):
    _, refresh = await _link_session(client, member.id)
    client.cookies.set(_COOKIE, refresh)
    r = await client.post(REFRESH)
    client.cookies.clear()
    assert r.status_code == 200, r.text
    _refused(await _change(client, r.json()["access_token"]))


async def test_an_api_token_cannot_skip_the_current_password(client: AsyncClient, member: User):
    raw, hashed = generate_api_token()
    async with SessionLocal() as db:
        db.add(ApiToken(user_id=member.id, name="cli", token_hash=hashed))
        await db.commit()
    _refused(await _change(client, raw))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=raw)
    assert await deps.get_link_auth_time(creds) is None


async def test_get_link_auth_time_reads_only_link_access_tokens(member: User):
    def creds(token: str) -> HTTPAuthorizationCredentials:
        return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    now = datetime.now(UTC).replace(microsecond=0)
    link, _, _ = create_access_token(member.id, "member", "M", 0, amr="link", auth_time=now)
    plain, _, _ = create_access_token(member.id, "member", "M", 0)
    assert await deps.get_link_auth_time(creds(link)) == now
    assert await deps.get_link_auth_time(creds(plain)) is None
    assert await deps.get_link_auth_time(creds("not-a-jwt")) is None
    assert await deps.get_link_auth_time(None) is None


@pytest.mark.parametrize(
    ("amr", "age"),
    [
        ("link", timedelta(minutes=20)),  # too old
        (["link"], timedelta(minutes=1)),  # amr as a list is not "link"
        ("pwd", timedelta(minutes=1)),  # another method
        ("link", -timedelta(minutes=5)),  # auth_time in the future
    ],
)
async def test_a_hand_made_jwt_outside_the_rule_is_refused(
    client: AsyncClient, member: User, amr, age
):
    token = _forged(member, amr=amr, auth_time=datetime.now(UTC) - age)
    _refused(await _change(client, token))


async def test_the_link_session_dies_with_the_change(client: AsyncClient, member: User):
    access, _ = await _link_session(client, member.id)
    assert (await _change(client, access)).status_code == 200
    r = await client.get("/api/v1/auth/me", headers=_bearer(access))
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "session_revoked"


# ── it frees a must-change user, and the rules still apply ─────────────────────


async def test_a_must_change_user_signed_in_by_link_sets_a_password_without_the_temporary_one(
    client: AsyncClient, pending_user: User
):
    token = await _issue(pending_user.id, purpose="lead_login")
    r = await client.post(CONSUME, json={"token": token})
    client.cookies.clear()
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is True

    r = await _change(client, r.json()["access_token"])
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is False
    assert (await _db_user(pending_user.id)).must_change_password is False


@pytest.mark.parametrize(
    ("new_password", "code"),
    [
        ("short", "password_too_short"),
        ("WindowUser1", "password_matches_username"),
        ("pw-12345678", "password_reused"),
    ],
)
async def test_the_new_password_rules_apply_inside_the_window(
    client: AsyncClient, mk_user, new_password: str, code: str
):
    user = await mk_user("windowuser1", "Window User")
    access, _ = await _link_session(client, user.id)
    r = await _change(client, access, new_password=new_password)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == code


# ── A3: a password change cancels the user's unused sign-in links ───────────────


async def test_a_password_change_cancels_unused_login_and_lead_login_links(
    client: AsyncClient, member: User
):
    access, _ = await _link_session(client, member.id)
    login_token = await _issue(member.id, "login")
    lead_token = await _issue(member.id, "lead_login")
    await _issue(member.id, "verify_email")

    assert (await _change(client, access)).status_code == 200

    for token in (login_token, lead_token):
        r = await client.post(CONSUME, json={"token": token})
        client.cookies.clear()
        assert r.status_code == 400, r.text
        assert r.json()["code"] == "invalid_link"
    async with SessionLocal() as db:
        rows = {
            link.purpose: link
            for link in (
                await db.execute(select(AuthLink).where(AuthLink.used_at.is_(None)))
            ).scalars()
        }
    assert rows["verify_email"].superseded_at is None
    assert rows["login"].superseded_at is not None
    assert rows["lead_login"].superseded_at is not None


# ── D-03: the window also proves an own email change ───────────────────────────


async def test_an_own_email_change_inside_the_window_needs_no_password(
    client: AsyncClient, member: User
):
    access, _ = await _link_session(client, member.id)
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"email": "new@example.com"}, headers=_bearer(access)
    )
    assert r.status_code == 200, r.text
    assert r.json()["email"] == "new@example.com"
    assert (await _db_user(member.id)).email == "new@example.com"


async def test_an_own_email_change_after_the_window_needs_the_password(
    client: AsyncClient, member: User
):
    with _at(T0) as clock:
        access, _ = await _link_session(client, member.id)
        clock.move_to(T0 + timedelta(minutes=15, seconds=1))
        r = await client.patch(
            f"/api/v1/users/{member.id}",
            json={"email": "new@example.com"},
            headers=_bearer(access),
        )
    _refused(r)
    assert (await _db_user(member.id)).email is None
