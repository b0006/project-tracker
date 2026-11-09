"""The zone's other surfaces (Phase 7, 07-02; D-02..D-05, A14): the public zone list, the zone at
registration, `create-user --timezone` and MCP `whoami`."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from httpx import AsyncClient
from sqlalchemy import update

from src import mcp_server as m
from src.api.v1 import auth as auth_routes
from src.api.v1.auth import limiter
from src.core import timezones
from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.github_client import GitHubClient
from src.main import app
from src.mcp_server.serializers import _user
from src.models import User

from .test_cli import _run
from .test_register import ORG, REGISTER, TOKEN, FakeGitHub, _body

ZONES = "/api/v1/meta/timezones"


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    # The test_register.py fake (an org member by default), with the rate limits lifted and the
    # in-memory counters reset so no earlier test's registrations count here.
    fake = FakeGitHub()
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_ORG", ORG)
    monkeypatch.setattr(settings, "REGISTER_RATE_LIMIT", "100000/minute")
    monkeypatch.setattr(settings, "REGISTER_GLOBAL_RATE_LIMIT", "100000/minute")
    monkeypatch.setattr(settings, "REGISTER_PER_LOGIN_RATE_LIMIT", "100000/minute")
    monkeypatch.setattr(
        auth_routes,
        "github_client",
        lambda: GitHubClient.maybe(settings, transport=httpx.MockTransport(fake)),
    )
    limiter.reset()
    yield fake
    limiter.reset()


# ── The tracer: the registration page lists the zones and registers with one ─────────────────


async def test_tracer_registration_lists_zones_and_registers_with_one(
    client: AsyncClient, github: FakeGitHub, lead
):
    r = await client.get(ZONES)  # no session

    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "public, max-age=86400"
    body = r.json()
    assert body["team_timezone"] == settings.TEAM_TZ
    assert [z["name"] for z in body["zones"]] == timezones.zone_names()
    offsets = {z["name"]: z["utc_offset_minutes"] for z in body["zones"]}
    assert offsets["Asia/Kolkata"] == 330  # no DST there, so the offset is fixed
    assert offsets["UTC"] == 0

    reg = await client.post(REGISTER, json=_body(timezone="Asia/Kolkata"))
    assert reg.status_code == 201, reg.text
    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {reg.json()['access_token']}"}
    )
    assert me.status_code == 200, me.text
    assert me.json()["timezone"] == "Asia/Kolkata"
    assert me.json()["timezone_is_default"] is False


async def test_the_zone_list_has_no_db_and_no_auth_dependency():
    [route] = [
        ctx.original_route
        for ctx in iter_route_contexts(app.routes)
        if isinstance(ctx.original_route, APIRoute) and ctx.path == ZONES
    ]
    # Only the injected `Response`; no `get_db`, no `get_current_user` (T-07-04).
    assert route.dependant.dependencies == []


async def test_a_user_with_a_pending_forced_change_can_read_the_zone_list(
    client: AsyncClient, pending_auth
):
    r = await client.get(ZONES, headers=pending_auth)
    assert r.status_code == 200, r.text
    assert len(r.json()["zones"]) == len(timezones.zone_names())


# ── The lead's CLI: create-user --timezone (D-04) ────────────────────────────────────────────


@pytest.fixture
def cli_db(tmp_path: Path) -> Path:
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def _create(db: Path, *extra: str):
    return _run(
        db,
        "-m",
        "src.cli",
        "create-user",
        "--username",
        "olya",
        "--name",
        "Olya",
        "--role",
        "member",
        *extra,
        env={"TEAM_TZ": "Europe/Moscow"},
    )


def _zone_row(db: Path, username: str) -> tuple | None:
    with sqlite3.connect(db / "cli.db") as conn:
        return conn.execute(
            "SELECT timezone FROM users WHERE lower(username) = lower(?)", (username,)
        ).fetchone()


def test_create_user_with_a_zone_stores_it(cli_db: Path):
    r = _create(cli_db, "--timezone", "Asia/Kolkata")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Created user #" in r.stdout and "olya (member)" in r.stdout
    assert "Temporary password (shown once): " in r.stdout
    assert _zone_row(cli_db, "olya") == ("Asia/Kolkata",)


@pytest.mark.parametrize("extra", [(), ("--timezone", "Europe/Moscow")])
def test_create_user_without_a_zone_or_with_the_team_zone_stores_null(cli_db: Path, extra):
    r = _create(cli_db, *extra)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _zone_row(cli_db, "olya") == (None,)


def test_create_user_with_a_junk_zone_fails_and_creates_nobody(cli_db: Path):
    r = _create(cli_db, "--timezone", "junk")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Pick a time zone from the list. (code: invalid_timezone)" in r.stderr
    assert "Traceback" not in r.stderr
    assert "Temporary password" not in r.stdout
    assert _zone_row(cli_db, "olya") is None


# ── MCP whoami: the caller's zone and the team zone (D-04) ───────────────────────────────────


@pytest.fixture
def as_user(monkeypatch: pytest.MonkeyPatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _with_zone(user, zone: str):
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == user.id).values(timezone=zone))
        await db.commit()
    user.timezone = zone
    return user


async def test_whoami_names_the_callers_zone_and_the_team_zone(as_user, mk_user):
    nyc = await _with_zone(await mk_user("nyc", "New York"), "America/New_York")
    plain = await mk_user("plain", "Plain")

    as_user(nyc)
    r = await m.whoami()
    assert r["me"]["timezone"] == "America/New_York"
    assert r["team_timezone"] == settings.TEAM_TZ

    as_user(plain)
    r = await m.whoami()
    assert r["me"]["timezone"] == settings.TEAM_TZ
    assert r["team_timezone"] == settings.TEAM_TZ
    # Only `me` carries the zone: every other user object stays {id, username, name}.
    assert all(set(u) == {"id", "username", "name"} for u in r["teammates"])


async def test_other_tools_user_objects_carry_no_zone(mk_user):
    nyc = await _with_zone(await mk_user("nyc", "New York"), "America/New_York")
    assert set(_user(nyc)) == {"id", "username", "name"}
