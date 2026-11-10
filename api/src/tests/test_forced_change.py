"""The forced-change gate (ACCT-02, D-14), proven on every REST route and every MCP tool.

Both matrices are built from the live app (`app.routes`, `mcp.list_tools()`), never from a
hand-written list, so a new route or tool is covered the moment it exists. A route only escapes
the gate by being listed in ALLOWED_FOR_PENDING.
"""

from __future__ import annotations

import asyncio
import re

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from httpx import AsyncClient
from sqlalchemy import update

from src import mcp_server as m
from src.core.db import SessionLocal
from src.core.security import generate_api_token
from src.main import app
from src.models import ApiToken, User

ALLOWED_FOR_PENDING = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/auth/change-password"),
    ("POST", "/api/v1/csp-report"),  # public: browsers send CSP reports without credentials
    ("POST", "/api/v1/github/webhook"),  # public: GitHub signs every delivery with an HMAC
    ("GET", "/api/v1/auth/options"),  # public: the login page reads it with no session yet
    ("POST", "/api/v1/auth/email-link"),  # public: asking for a sign-in link needs no session
    ("POST", "/api/v1/auth/email-link/consume"),  # public: spending the link opens the session
    ("POST", "/api/v1/auth/email-link/code"),  # public: spending the emailed code, likewise
    ("POST", "/api/v1/auth/verify-email"),  # public: confirming an address needs no session (D-20)
    ("POST", "/api/v1/auth/register"),  # public: registration has no session yet (D-28)
    ("GET", "/api/v1/meta/timezones"),  # public: the registration page lists zones before sign-in
    # public: calendar apps fetch with the token in the path, no session
    ("GET", "/api/v1/calendar/{token}.ics"),
}


def _gated_routes() -> list[tuple[str, str]]:
    # FastAPI 0.161 keeps included routers nested in `app.routes` (`_IncludedRouter`), so walk them
    # with iter_route_contexts to get each APIRoute's effective (prefixed) path.
    out: list[tuple[str, str]] = []
    for ctx in iter_route_contexts(app.routes):
        if not isinstance(ctx.original_route, APIRoute) or not ctx.path.startswith("/api/v1"):
            continue
        method = sorted(ctx.methods)[0]
        if (method, ctx.path) in ALLOWED_FOR_PENDING:
            continue
        out.append((method, ctx.path))
    return sorted(set(out))


GATED_ROUTES = _gated_routes()


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _assert_gated(r) -> None:
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "password_change_required", r.text


def test_allow_list_names_real_routes():
    # A stale entry would silently hide nothing today but mask a renamed route tomorrow.
    real = {
        (m_, ctx.path)
        for ctx in iter_route_contexts(app.routes)
        if isinstance(ctx.original_route, APIRoute)
        for m_ in ctx.methods
    }
    assert real >= ALLOWED_FOR_PENDING


def test_matrix_is_not_empty():
    assert len(GATED_ROUTES) > 20
    assert ("POST", "/api/v1/auth/api-tokens") in GATED_ROUTES
    assert ("PATCH", "/api/v1/users/{user_id}") in GATED_ROUTES


@pytest.mark.parametrize(("method", "path"), GATED_ROUTES)
async def test_pending_jwt_is_refused_everywhere(client: AsyncClient, pending_auth, method, path):
    r = await client.request(method, _concrete(path), headers=pending_auth)
    _assert_gated(r)


@pytest.fixture
async def pending_api_token(mk_user) -> dict:
    """A `skut_` token issued while the user was normal, then the flag set directly in the DB."""
    user = await mk_user("tokenholder", "Token Holder")
    raw, hashed = generate_api_token()
    async with SessionLocal() as db:
        db.add(ApiToken(user_id=user.id, name="cli", token_hash=hashed))
        await db.execute(update(User).where(User.id == user.id).values(must_change_password=True))
        await db.commit()
    return {"Authorization": f"Bearer {raw}"}


@pytest.mark.parametrize(("method", "path"), GATED_ROUTES)
async def test_pending_api_token_is_refused_everywhere(
    client: AsyncClient, pending_api_token, method, path
):
    r = await client.request(method, _concrete(path), headers=pending_api_token)
    _assert_gated(r)


async def test_pending_user_can_still_read_me(client: AsyncClient, pending_auth):
    r = await client.get("/api/v1/auth/me", headers=pending_auth)
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True


async def test_pending_api_token_can_read_me(client: AsyncClient, pending_api_token):
    r = await client.get("/api/v1/auth/me", headers=pending_api_token)
    assert r.status_code == 200
    assert r.json()["must_change_password"] is True


# ── MCP ──────────────────────────────────────────────────────────────────────

_SAMPLE = {"integer": 1, "string": "x", "boolean": True, "array": []}

MCP_TOOLS = asyncio.run(m.mcp.list_tools())


def _args(tool) -> dict:
    schema = tool.input_schema
    props = schema.get("properties", {})
    return {name: _SAMPLE[props[name].get("type", "string")] for name in schema.get("required", [])}


def test_mcp_matrix_is_not_empty():
    assert {t.name for t in MCP_TOOLS} >= {"whoami", "create_ticket", "update_ticket"}
    # The GitHub tools (D-29) are in the matrix: `_SAMPLE` fills their required arguments by type.
    assert {t.name for t in MCP_TOOLS} >= {"ticket_dev_status", "link_pr"}


@pytest.mark.parametrize("tool", MCP_TOOLS, ids=lambda t: t.name)
async def test_pending_user_is_refused_by_every_mcp_tool(monkeypatch, pending_user, tool):
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: pending_user.id)
    with pytest.raises(Exception, match="Password change required"):
        await m.mcp.call_tool(tool.name, _args(tool))
