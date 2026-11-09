"""Per-user time zones over REST (Phase 7, PROF-TZ-01, PROF-TZ-02): the owner or a lead sets the
zone through `PATCH /users/{id}` (D-03), every user read carries the effective zone and whether it
is the team default (D-01, D-04), and team logic stays on `TEAM_TZ` (D-06)."""

from __future__ import annotations

from httpx import AsyncClient

from src.core.config import settings

# ── Tracer: a member sets their own zone and /auth/me returns it ─────────────────────────────


async def test_tracer_member_sets_their_zone_and_me_returns_it(
    client: AsyncClient, member, member_auth
):
    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["timezone"] == settings.TEAM_TZ
    assert r.json()["timezone_is_default"] is True

    r = await client.patch(
        f"/api/v1/users/{member.id}",
        json={"timezone": "Asia/Yekaterinburg"},
        headers=member_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["timezone"] == "Asia/Yekaterinburg"
    assert r.json()["timezone_is_default"] is False

    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["timezone"] == "Asia/Yekaterinburg"
    assert r.json()["timezone_is_default"] is False
