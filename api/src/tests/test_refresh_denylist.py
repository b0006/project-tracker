"""WR-02: refresh JWTs are single-use and logout revokes the presented one. WR-31: reuse of a spent
one after the grace window revokes every session of that user only when its successor has been
used too; a lost refresh response ends only that browser's session (ADR 0012)."""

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


async def test_reuse_after_the_grace_window_with_a_used_successor_is_theft(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    r = await _refresh(client, old)
    assert r.status_code == 200
    # The successor is used: whoever holds it is a second holder of this session.
    r = await _refresh(client, r.cookies[COOKIE])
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


async def test_lost_refresh_response_ends_only_this_browser(client, alice, clock):
    # WR-31: the server rotated, the response never arrived, the browser kept the old cookie and
    # the user reloaded a minute later. No second holder exists, so no logout everywhere.
    laptop, _ = await _login_cookie(client, "alice")
    phone, phone_access = await _login_cookie(client, "alice")
    lost = await _refresh(client, laptop)
    assert lost.status_code == 200
    lost_successor = lost.cookies[COOKIE]

    clock(seconds=60)
    _assert_code(await _refresh(client, laptop), 401, "invalid_token")

    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 0
    # The other device keeps its session, access token and refresh cookie alike.
    client.cookies.clear()
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {phone_access}"})
    assert me.status_code == 200, me.text
    assert (await _refresh(client, phone)).status_code == 200
    # The never-delivered successor was cancelled: a thief who spent the cookie first and kept
    # the successor cannot use it either.
    _assert_code(await _refresh(client, lost_successor), 401, "session_revoked")
    # Presenting the stale cookie again is still not theft.
    _assert_code(await _refresh(client, laptop), 401, "invalid_token")
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 0
    await _login_cookie(client, "alice")


async def test_spent_row_records_its_successor(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    r = await _refresh(client, old)
    new_jti = jwt.decode(r.cookies[COOKIE], options={"verify_signature": False})["jti"]
    old_jti = jwt.decode(old, options={"verify_signature": False})["jti"]
    async with SessionLocal() as db:
        row = await db.get(RevokedRefreshToken, old_jti)
    assert row.reason == "rotated" and row.successor_jti == new_jti


async def test_grace_window_reissues_the_same_chain(client, alice, clock):
    # IN-32: inside the window the second presenter used to get an unlisted, independent chain,
    # so a later replay of either chain was never detected.
    old, _ = await _login_cookie(client, "alice")
    first = (await _refresh(client, old)).cookies[COOKIE]
    clock(seconds=10)
    second = (await _refresh(client, old)).cookies[COOKIE]

    def jti(token: str) -> str:
        return jwt.decode(token, options={"verify_signature": False})["jti"]

    assert jti(second) == jti(first)
    # One copy moves the chain on twice (the next successor is used, too). The other copy is not
    # an independent, still-valid chain any more: once its window is over, its replay is caught.
    third = (await _refresh(client, second)).cookies[COOKIE]
    assert (await _refresh(client, third)).status_code == 200
    clock(seconds=31)
    _assert_code(await _refresh(client, first), 401, "session_revoked")
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 1


async def test_grace_window_does_not_rearm_a_logged_out_successor(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    successor = (await _refresh(client, old)).cookies[COOKIE]
    client.cookies.clear()
    client.cookies.set(COOKIE, successor)
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    clock(seconds=5)
    _assert_code(await _refresh(client, old), 401, "session_revoked")


async def test_row_spent_before_0008_is_linked_in_the_grace_window(client, alice, clock):
    old, _ = await _login_cookie(client, "alice")
    payload = jwt.decode(old, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    async with SessionLocal() as db:
        db.add(
            RevokedRefreshToken(
                jti=payload["jti"],
                user_id=alice.id,
                reason="rotated",
                revoked_at=auth_service.utcnow(),
                expires_at=datetime.fromtimestamp(payload["exp"], UTC),
                successor_jti=None,
            )
        )
        await db.commit()
    first = await _refresh(client, old)
    assert first.status_code == 200, first.text
    second = await _refresh(client, old)
    assert (
        jwt.decode(first.cookies[COOKIE], options={"verify_signature": False})["jti"]
        == (jwt.decode(second.cookies[COOKIE], options={"verify_signature": False})["jti"])
    )
    # A pre-0008 row with no successor, reused after the window: refused, not treated as theft.
    async with SessionLocal() as db:
        db.add(
            RevokedRefreshToken(
                jti="legacy-spent",
                user_id=alice.id,
                reason="rotated",
                revoked_at=auth_service.utcnow() - timedelta(minutes=5),
                expires_at=auth_service.utcnow() + timedelta(days=1),
            )
        )
        await db.commit()
    now = datetime.now(UTC)
    legacy = jwt.encode(
        {
            "jti": "legacy-spent",
            "sub": str(alice.id),
            "typ": "refresh",
            "iat": now,
            "exp": now + timedelta(days=1),
            "tv": 0,
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    _assert_code(await _refresh(client, legacy), 401, "invalid_token")
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 0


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


async def test_logout_racing_a_refresh_also_revokes_the_rotated_cookie(client, alice, clock):
    # WR-33: the refresh spent A and issued B; the logout, sent with A, landed after it. The
    # browser may have stored B, so B must die with the logout.
    a, _ = await _login_cookie(client, "alice")
    b = (await _refresh(client, a)).cookies[COOKIE]
    client.cookies.clear()
    client.cookies.set(COOKIE, a)
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    _assert_code(await _refresh(client, b), 401, "session_revoked")
    _assert_code(await _refresh(client, a), 401, "session_revoked")
    async with SessionLocal() as db:
        assert (await db.get(User, alice.id)).token_version == 0


async def test_logout_with_a_spent_cookie_revokes_the_newest_link(client, alice, clock):
    a, _ = await _login_cookie(client, "alice")
    b = (await _refresh(client, a)).cookies[COOKIE]
    c = (await _refresh(client, b)).cookies[COOKIE]
    client.cookies.clear()
    client.cookies.set(COOKIE, a)
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    _assert_code(await _refresh(client, c), 401, "session_revoked")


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
