"""The zone's other surfaces (Phase 7, 07-02; D-02..D-05, A14): the public zone list, the zone at
registration, `create-user --timezone` and MCP `whoami`."""

from __future__ import annotations

import httpx
import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from httpx import AsyncClient

from src.api.v1 import auth as auth_routes
from src.api.v1.auth import limiter
from src.core import timezones
from src.core.config import settings
from src.integrations.github_client import GitHubClient
from src.main import app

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
