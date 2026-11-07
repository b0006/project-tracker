"""Session revocation (SEC-02, D-11, D-16, D-17): the `tv` claim, a lead's reset, a self password
change and pre-phase tokens, on REST, `/auth/refresh` and the MCP verifier."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from httpx import AsyncClient

from src import mcp_server as m
from src.core.config import settings
from src.core.security import decode_token
from src.main import app

NEW_PW = "my-own-password-42"
_PW = "pw-12345678"
_COOKIE = settings.REFRESH_TOKEN_COOKIE_NAME


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _login_full(client: AsyncClient, username: str, password: str = _PW) -> tuple[str, str]:
    """Log in and return (access_token, refresh_cookie_value)."""
    r = await client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"], r.cookies[_COOKIE]


async def _refresh_with(client: AsyncClient, refresh_cookie: str):
    client.cookies.clear()
    client.cookies.set(_COOKIE, refresh_cookie)
    try:
        return await client.post("/api/v1/auth/refresh")
    finally:
        client.cookies.clear()


async def _issue_api_token(client: AsyncClient, headers: dict) -> str:
    r = await client.post("/api/v1/auth/api-tokens", json={"name": "laptop"}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["token"]


def _assert_code(r, status: int, code: str) -> None:
    assert r.status_code == status, r.text
    assert r.json()["code"] == code, r.text


# ── Tracer: a lead's reset kills every one of the teammate's sessions ────────


async def test_tracer_reset_revokes_access_refresh_and_api_tokens(
    client: AsyncClient, lead_auth, member
):
    access, refresh_cookie = await _login_full(client, member.username)
    assert decode_token(access).tv == member.token_version
    api_token = await _issue_api_token(client, _bearer(access))

    # Before the reset, all three credentials work.
    assert (await client.get("/api/v1/auth/me", headers=_bearer(access))).status_code == 200
    assert (await client.get("/api/v1/tickets", headers=_bearer(api_token))).status_code == 200
    assert (await _refresh_with(client, refresh_cookie)).status_code == 200
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None

    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    temp = body["temporary_password"]
    assert len(temp) == 16
    assert body["user"]["must_change_password"] is True
    assert "password_hash" not in r.text
    assert "$argon2" not in r.text

    # Old access token: session_revoked.
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(access)), 401, "session_revoked"
    )
    # Old refresh cookie: session_revoked, so a stolen cookie cannot mint new tokens.
    _assert_code(await _refresh_with(client, refresh_cookie), 401, "session_revoked")
    # Old skut_ token: revoked on REST and on MCP.
    _assert_code(
        await client.get("/api/v1/tickets", headers=_bearer(api_token)), 401, "invalid_token"
    )
    assert await m.ApiTokenVerifier().verify_token(api_token) is None

    # The old password is gone; the temporary one logs in and must be changed.
    r = await client.post("/api/v1/auth/login", json={"username": member.username, "password": _PW})
    _assert_code(r, 401, "invalid_credentials")
    r = await client.post(
        "/api/v1/auth/login", json={"username": member.username, "password": temp}
    )
    assert r.status_code == 200, r.text
    assert r.json()["user"]["must_change_password"] is True
    assert decode_token(r.json()["access_token"]).tv == member.token_version + 1


async def test_reset_takes_no_password_from_the_lead():
    """SEC-01: the lead can't choose the new password. The operation has no request body."""
    op = app.openapi()["paths"]["/api/v1/users/{user_id}/reset-password"]["post"]
    assert "requestBody" not in op
    assert "TemporaryPasswordResponse" in str(op["responses"]["200"])


async def test_reset_ignores_a_supplied_password(client: AsyncClient, lead_auth, member):
    r = await client.post(
        f"/api/v1/users/{member.id}/reset-password",
        json={"password": "lead-picked-password"},
        headers=lead_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["temporary_password"] != "lead-picked-password"
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": member.username, "password": "lead-picked-password"},
    )
    _assert_code(r, 401, "invalid_credentials")


async def test_member_cannot_reset(client: AsyncClient, member_auth, alice):
    r = await client.post(f"/api/v1/users/{alice.id}/reset-password", headers=member_auth)
    _assert_code(r, 403, "forbidden")


async def test_lead_cannot_reset_self(client: AsyncClient, lead_auth, lead):
    r = await client.post(f"/api/v1/users/{lead.id}/reset-password", headers=lead_auth)
    _assert_code(r, 400, "cannot_reset_self")


async def test_reset_unknown_user_is_404(client: AsyncClient, lead_auth):
    r = await client.post("/api/v1/users/99999/reset-password", headers=lead_auth)
    _assert_code(r, 404, "not_found")


async def test_reset_leaves_other_users_tokens_alone(client: AsyncClient, lead_auth, member, alice):
    alice_access, _ = await _login_full(client, alice.username)
    alice_token = await _issue_api_token(client, _bearer(alice_access))
    r = await client.post(f"/api/v1/users/{member.id}/reset-password", headers=lead_auth)
    assert r.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=_bearer(alice_access))).status_code == 200
    assert (await client.get("/api/v1/tickets", headers=_bearer(alice_token))).status_code == 200


# ── Pre-phase tokens (D-17) ──────────────────────────────────────────────────


def _hand_built(user_id: int, typ: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "jti": "legacy",
        "sub": str(user_id),
        "typ": typ,
        "username": "x",
        "name": "x",
        "iat": now,
        "exp": now + timedelta(hours=1),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


async def test_access_token_without_tv_is_invalid(client: AsyncClient, alice):
    r = await client.get("/api/v1/auth/me", headers=_bearer(_hand_built(alice.id, "access")))
    _assert_code(r, 401, "invalid_token")


async def test_refresh_token_without_tv_is_invalid(client: AsyncClient, alice):
    _assert_code(
        await _refresh_with(client, _hand_built(alice.id, "refresh")), 401, "invalid_token"
    )


async def test_non_integer_tv_is_invalid(client: AsyncClient, alice):
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(alice.id),
            "typ": "access",
            "iat": now,
            "exp": now + timedelta(hours=1),
            "tv": "0",
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    _assert_code(await client.get("/api/v1/auth/me", headers=_bearer(token)), 401, "invalid_token")


async def test_future_tv_is_revoked(client: AsyncClient, alice):
    """A tv that does not match in either direction is refused."""
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(alice.id),
            "typ": "access",
            "iat": now,
            "exp": now + timedelta(hours=1),
            "tv": 99,
        },
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(token)), 401, "session_revoked"
    )


# ── Self password change (D-17, ACCT-02 concurrency) ─────────────────────────


async def test_self_change_kills_other_sessions_but_keeps_api_tokens(client: AsyncClient, alice):
    session_a, refresh_a = await _login_full(client, alice.username)
    session_b, refresh_b = await _login_full(client, alice.username)
    api_token = await _issue_api_token(client, _bearer(session_a))

    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW, "new_password": NEW_PW},
        headers=_bearer(session_a),
    )
    assert r.status_code == 200, r.text
    fresh = r.json()["access_token"]
    fresh_refresh = r.cookies[_COOKIE]
    assert decode_token(fresh).tv == alice.token_version + 1

    # The other session and the changing session's own previous token both die.
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(session_b)), 401, "session_revoked"
    )
    _assert_code(
        await client.get("/api/v1/auth/me", headers=_bearer(session_a)), 401, "session_revoked"
    )
    _assert_code(await _refresh_with(client, refresh_b), 401, "session_revoked")
    _assert_code(await _refresh_with(client, refresh_a), 401, "session_revoked")

    # The token returned by change-password works, and so does its refresh cookie.
    assert (await client.get("/api/v1/tickets", headers=_bearer(fresh))).status_code == 200
    assert (await _refresh_with(client, fresh_refresh)).status_code == 200

    # API tokens survive a self change (only a lead reset revokes them).
    assert (await client.get("/api/v1/tickets", headers=_bearer(api_token))).status_code == 200
    assert await m.ApiTokenVerifier().verify_token(api_token) is not None


async def test_pending_user_old_token_dies_after_change(client: AsyncClient, pending_user):
    from .conftest import PENDING_PW

    old, _ = await _login_full(client, pending_user.username, PENDING_PW)
    r = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": PENDING_PW, "new_password": NEW_PW},
        headers=_bearer(old),
    )
    assert r.status_code == 200, r.text
    _assert_code(await client.get("/api/v1/auth/me", headers=_bearer(old)), 401, "session_revoked")
    r = await client.get("/api/v1/tickets", headers=_bearer(r.json()["access_token"]))
    assert r.status_code == 200
