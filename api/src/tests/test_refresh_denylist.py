"""WR-02: refresh JWTs are single-use, logout revokes the presented one, and reuse of a spent one
after the grace window revokes every session of that user (ADR 0012)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import RevokedRefreshToken, User
from src.services import auth_service

COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME
_PW = "pw-12345678"


@pytest.fixture
def clock(monkeypatch):
    """Drive `auth_service.utcnow`; starts at the real time so token `exp` values stay ahead."""
    state = {"now": datetime.now(UTC)}
    monkeypatch.setattr(auth_service, "utcnow", lambda: state["now"])

    def advance(**delta):
        state["now"] += timedelta(**delta)

    return advance


async def _login_cookie(client: AsyncClient, username: str) -> tuple[str, str]:
    r = await client.post("/api/v1/auth/login", json={"username": username, "password": _PW})
    assert r.status_code == 200, r.text
    return r.cookies[COOKIE], r.json()["access_token"]


async def _refresh(client: AsyncClient, cookie: str):
    client.cookies.clear()
    client.cookies.set(COOKIE, cookie)
    return await client.post("/api/v1/auth/refresh")


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


async def test_refresh_issues_a_new_cookie_and_spends_the_old_one(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    r = await _refresh(client, old)
    assert r.status_code == 200, r.text
    new = r.cookies[COOKIE]
    assert new != old
    async with SessionLocal() as db:
        rows = (await db.execute(select(RevokedRefreshToken))).scalars().all()
    assert [(row.user_id, row.reason) for row in rows] == [(alice.id, "rotated")]


async def test_reuse_inside_the_grace_window_is_a_tab_race_not_theft(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    assert (await _refresh(client, old)).status_code == 200
    clock(seconds=10)
    second = await _refresh(client, old)
    assert second.status_code == 200, second.text
    assert (await _refresh(client, second.cookies[COOKIE])).status_code == 200


async def test_reuse_after_the_grace_window_revokes_every_session(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    r = await _refresh(client, old)
    assert r.status_code == 200
    current_cookie, current_access = r.cookies[COOKIE], r.json()["access_token"]

    clock(seconds=31)
    _assert_code(await _refresh(client, old), 401, "session_revoked")

    # The token_version bump was committed: the newest cookie and access token are dead too.
    _assert_code(await _refresh(client, current_cookie), 401, "session_revoked")
    client.cookies.clear()
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {current_access}"})
    _assert_code(me, 401, "session_revoked")
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 1
    # A fresh login still works.
    await _login_cookie(client, "alice")


async def test_logout_revokes_the_presented_cookie_only(client, alice, clock):
    laptop, _ = await _login_cookie(client, "alice")
    phone, _ = await _login_cookie(client, "alice")

    client.cookies.clear()
    client.cookies.set(COOKIE, laptop)
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 200, r.text

    # A copy of the laptop cookie taken before logout no longer mints access tokens.
    _assert_code(await _refresh(client, laptop), 401, "session_revoked")
    # The other device is untouched.
    assert (await _refresh(client, phone)).status_code == 200
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 0


async def test_logout_closes_the_grace_window_of_a_spent_cookie(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    assert (await _refresh(client, old)).status_code == 200
    client.cookies.clear()
    client.cookies.set(COOKIE, old)
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    _assert_code(await _refresh(client, old), 401, "session_revoked")


@pytest.mark.parametrize("cookie", [None, "garbage", "a.b.c"])
async def test_logout_without_a_usable_cookie_still_succeeds(client, cookie):
    client.cookies.clear()
    if cookie:
        client.cookies.set(COOKIE, cookie)
    r = await client.post("/api/v1/auth/logout")
    assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        assert (
            await db.execute(select(func.count()).select_from(RevokedRefreshToken))
        ).scalar_one() == 0


async def test_logout_ignores_an_access_token_in_the_cookie(client, alice):
    _, access = await _login_cookie(client, "alice")
    client.cookies.clear()
    client.cookies.set(COOKIE, access)
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    async with SessionLocal() as db:
        assert (
            await db.execute(select(func.count()).select_from(RevokedRefreshToken))
        ).scalar_one() == 0


async def test_refresh_jwt_without_jti_is_invalid(client, alice):
    now = datetime.now(UTC)
    claims = {"sub": str(alice.id), "typ": "refresh", "iat": now, "exp": now + timedelta(days=1)}
    token = jwt.encode({**claims, "tv": 0}, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    _assert_code(await _refresh(client, token), 401, "invalid_token")


async def test_expired_rows_are_pruned(client, alice, clock):
    async with SessionLocal() as db:
        db.add(
            RevokedRefreshToken(
                jti="stale",
                user_id=alice.id,
                reason="rotated",
                revoked_at=datetime.now(UTC) - timedelta(days=8),
                expires_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
        await db.commit()
    old, _ = await _login_cookie(client, "alice")
    assert (await _refresh(client, old)).status_code == 200
    async with SessionLocal() as db:
        jtis = (await db.execute(select(RevokedRefreshToken.jti))).scalars().all()
    assert "stale" not in jtis and len(jtis) == 1
