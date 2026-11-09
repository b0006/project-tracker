"""Per-user time zones over REST (Phase 7, PROF-TZ-01, PROF-TZ-02): the owner or a lead sets the
zone through `PATCH /users/{id}` (D-03), every user read carries the effective zone and whether it
is the team default (D-01, D-04), and team logic stays on `TEAM_TZ` (D-06)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.errors import UnprocessableError
from src.models import User
from src.services import user_service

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


# ── Who sets a zone: the owner or a lead (D-03) ──────────────────────────────────────────────


async def _db_zone(user_id: int) -> str | None:
    async with SessionLocal() as db:
        return (await db.get(User, user_id)).timezone


async def test_a_lead_sets_resets_and_defaults_a_teammates_zone(
    client: AsyncClient, lead_auth, member, member_auth
):
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": "America/New_York"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert (r.json()["timezone"], r.json()["timezone_is_default"]) == ("America/New_York", False)
    assert await _db_zone(member.id) == "America/New_York"
    me = (await client.get("/api/v1/auth/me", headers=member_auth)).json()
    assert (me["timezone"], me["timezone_is_default"]) == ("America/New_York", False)

    # An explicit null resets to the team default.
    r = await client.patch(f"/api/v1/users/{member.id}", json={"timezone": None}, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert (r.json()["timezone"], r.json()["timezone_is_default"]) == (settings.TEAM_TZ, True)
    assert await _db_zone(member.id) is None

    # The team zone itself is stored as NULL too, so a TEAM_TZ change moves the user with it.
    await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": "Asia/Kolkata"}, headers=lead_auth
    )
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": settings.TEAM_TZ}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert (r.json()["timezone"], r.json()["timezone_is_default"]) == (settings.TEAM_TZ, True)
    assert await _db_zone(member.id) is None
    me = (await client.get("/api/v1/auth/me", headers=member_auth)).json()
    assert (me["timezone"], me["timezone_is_default"]) == (settings.TEAM_TZ, True)


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "junk"])
async def test_a_member_cannot_set_someone_elses_zone(
    client: AsyncClient, member_auth, alice, zone
):
    # Authorization comes before the body: even a junk value is 403, never 422.
    r = await client.patch(
        f"/api/v1/users/{alice.id}", json={"timezone": zone}, headers=member_auth
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _db_zone(alice.id) is None


@pytest.mark.parametrize("zone", ["UTC+3", "localtime", "europe/moscow", " Europe/Moscow", ""])
async def test_an_invalid_zone_is_422_and_nothing_is_saved(
    client: AsyncClient, member, member_auth, zone
):
    r = await client.patch(
        f"/api/v1/users/{member.id}",
        json={"timezone": zone, "name": "Renamed"},
        headers=member_auth,
    )
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "invalid_timezone"
    assert body["field"] == "timezone"
    if zone.strip():
        assert zone.strip() not in body["detail"]
    async with SessionLocal() as db:
        stored = await db.get(User, member.id)
        assert (stored.timezone, stored.name) == (None, "Member")


async def test_an_over_long_zone_reaches_the_service_code(client: AsyncClient, member, member_auth):
    # The schema's cap (200) is loose, so 65..200 characters get the stable code, not a 422
    # schema error; above 200 the schema refuses it.
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": "A/" + "a" * 63}, headers=member_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_timezone"


async def test_team_rows_carry_every_zone_and_email_stays_hidden(
    client: AsyncClient, lead, lead_auth, member, member_auth, alice
):
    r = await client.patch(
        f"/api/v1/users/{alice.id}",
        json={"timezone": "Asia/Kolkata", "email": "alice@example.com"},
        headers=lead_auth,
    )
    assert r.status_code == 200, r.text

    rows = (await client.get("/api/v1/users", headers=member_auth)).json()
    by_id = {row["id"]: row for row in rows}
    assert {lead.id, member.id, alice.id} <= by_id.keys()
    for row in rows:
        assert isinstance(row["timezone"], str) and row["timezone"]
        assert isinstance(row["timezone_is_default"], bool)
    assert (by_id[alice.id]["timezone"], by_id[alice.id]["timezone_is_default"]) == (
        "Asia/Kolkata",
        False,
    )
    assert (by_id[lead.id]["timezone"], by_id[lead.id]["timezone_is_default"]) == (
        settings.TEAM_TZ,
        True,
    )
    assert by_id[alice.id]["email"] is None  # D-04: email stays owner and lead only
    one = (await client.get(f"/api/v1/users/{alice.id}", headers=member_auth)).json()
    assert (one["timezone"], one["email"]) == ("Asia/Kolkata", None)


async def test_create_user_stores_a_valid_zone_and_refuses_junk(lead):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        user, _ = await user_service.create_user(
            db, actor=actor, username="olya", name="Olya", timezone="Asia/Kolkata"
        )
        await db.commit()
        assert user.timezone == "Asia/Kolkata"

    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        user, _ = await user_service.create_user(
            db, actor=actor, username="ivan", name="Ivan", timezone=settings.TEAM_TZ
        )
        await db.commit()
        assert user.timezone is None

    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with pytest.raises(UnprocessableError) as exc:
            await user_service.create_user(
                db, actor=actor, username="petr", name="Petr", timezone="junk"
            )
        assert exc.value.code == "invalid_timezone"
        await db.commit()
    async with SessionLocal() as db:
        names = set((await db.execute(select(User.username))).scalars())
    assert {"olya", "ivan"} <= names
    assert "petr" not in names


async def test_a_zone_change_logs_one_audit_line_with_ids_only(
    client: AsyncClient, lead, lead_auth, member, caplog
):
    caplog.set_level(logging.INFO, logger="tracker.users")
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": "Asia/Yekaterinburg"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    records = [rec for rec in caplog.records if rec.name == "tracker.users"]
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    # Ids only: no name, no username, no zone value.
    assert records[0].getMessage() == f"user {member.id} time zone changed by {lead.id}"

    # The same zone again changes nothing and logs nothing.
    caplog.clear()
    r = await client.patch(
        f"/api/v1/users/{member.id}", json={"timezone": "Asia/Yekaterinburg"}, headers=lead_auth
    )
    assert r.status_code == 200, r.text
    assert [rec for rec in caplog.records if rec.name == "tracker.users"] == []


# ── D-06: team logic stays on TEAM_TZ for a user in another zone ─────────────────────────────

# 22:30 UTC on Thursday 12 Nov 2026 is 17:30 Thursday in New York and 01:30 Friday 13 Nov in
# Moscow: the team's day is the 13th and the team's week is 2026-W46 for everyone.
THU_2230Z = datetime(2026, 11, 12, 22, 30, tzinfo=UTC)


async def test_team_day_and_cycle_do_not_move_for_a_user_in_new_york(
    client: AsyncClient, alice, bob, login
):
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).timezone = "America/New_York"
        await db.commit()
    assert settings.TEAM_TZ == "Europe/Moscow"
    with time_machine.travel(THU_2230Z, tick=False):
        alice_auth = await login(client, alice.username)
        bob_auth = await login(client, bob.username)
        me = (await client.get("/api/v1/auth/me", headers=alice_auth)).json()
        assert me["timezone"] == "America/New_York"

        days = []
        for auth in (alice_auth, bob_auth):
            r = await client.get("/api/v1/daily/me", headers=auth)
            assert r.status_code == 200, r.text
            days.append((r.json()["day"], r.json()["tz"], r.json()["due_at"]))
        assert days[0] == days[1]
        assert days[0][0] == "2026-11-13"
        assert days[0][1] == settings.TEAM_TZ

        keys = []
        for auth in (alice_auth, bob_auth):
            r = await client.get("/api/v1/cycles/current", headers=auth)
            assert r.status_code == 200, r.text
            keys.append(r.json()["cycle"]["key"])
        assert keys[0] == keys[1] == "2026-W46"
