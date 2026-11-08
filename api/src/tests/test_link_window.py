"""The fresh-link window (AUTH-PL-02, D-10, D-03, D-11, D-24, A3): forgot password is an
email-link sign-in, then a new password without the old one.

Within 15 minutes of spending a sign-in link, the access JWT (`amr: "link"`, `auth_time`) lets
`POST /auth/change-password` and an own email change on `PATCH /users/{id}` go without the
current password. Everything else (a password login, a refreshed token, a `skut_` API token, an
old or malformed claim) still needs it: 400 `invalid_current_password`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from src.api.v1.auth import limiter
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.security import decode_token
from src.models import User
from src.services import auth_link_service

CONSUME = "/api/v1/auth/email-link/consume"
CHANGE = "/api/v1/auth/change-password"
REFRESH = "/api/v1/auth/refresh"
LOGIN = "/api/v1/auth/login"
NEW_PW = "a-new-password-123"
_COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME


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
