"""Weekly cycles over the service and REST (CYC-01, CYC-05, CYC-06; D-08..D-17).

Time is pinned with time-machine in every test (ADR 0013). REST tests log in inside the travel
block, because a JWT minted at real time is wrong inside it (Pitfall 8).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
import time_machine
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.core.cycle_calendar import bounds
from src.core.db import SessionLocal
from src.models import Cycle
from src.services import cycle_service

TUESDAY_W46 = datetime(2026, 11, 10, 9, tzinfo=UTC)


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


async def _cycle_count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(Cycle))).scalar_one()


# ── Task 2: the current cycle exists on its own ──────────────────────────────


async def test_ensure_current_creates_and_activates_the_week_once():
    with _travel(TUESDAY_W46):
        async with SessionLocal() as db:
            first = await cycle_service.ensure_current(db)
            await db.commit()
            assert (first.key, first.status) == ("2026-W46", "active")
            assert (first.starts_at, first.ends_at) == (
                datetime(2026, 11, 8, 21, tzinfo=UTC),
                datetime(2026, 11, 15, 21, tzinfo=UTC),
            )
        async with SessionLocal() as db:
            again = await cycle_service.ensure_current(db)
            await db.commit()
            assert again.id == first.id
    assert await _cycle_count() == 1


async def test_second_active_cycle_is_refused_by_the_partial_index():
    with _travel(TUESDAY_W46):
        async with SessionLocal() as db:
            await cycle_service.ensure_current(db)
            await db.commit()
        starts_at, ends_at = bounds(2026, 47, cycle_service._tz())
        async with SessionLocal() as db:
            db.add(
                Cycle(
                    iso_year=2026,
                    iso_week=47,
                    starts_at=starts_at,
                    ends_at=ends_at,
                    status="active",
                )
            )
            with pytest.raises(IntegrityError):
                await db.flush()
            await db.rollback()


async def test_get_current_cycle_over_rest(client, lead, login):
    with _travel(TUESDAY_W46):
        auth = await login(client, lead.username)
        r = await client.get("/api/v1/cycles/current", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    c = body["cycle"]
    assert c["key"] == "2026-W46"
    assert (c["first_day"], c["last_day"]) == ("2026-11-09", "2026-11-13")
    assert c["status"] == "active"
    assert c["is_current"] is True and c["is_next"] is False
    assert body["tickets"] == []
    assert body["counts"] == {"tickets": 0, "done": 0, "unassigned": 0}


async def test_get_next_cycle_is_planned(client, lead, login):
    with _travel(TUESDAY_W46):
        auth = await login(client, lead.username)
        r = await client.get("/api/v1/cycles/next", headers=auth)
        by_key = await client.get("/api/v1/cycles/2026-w47", headers=auth)
    assert r.status_code == 200, r.text
    c = r.json()["cycle"]
    assert (c["key"], c["status"], c["is_next"], c["is_current"]) == (
        "2026-W47",
        "planned",
        True,
        False,
    )
    assert by_key.json()["cycle"]["id"] == c["id"]


@pytest.mark.parametrize("ref", ["abc", "2026-W54", "2027-W53", "2026-W00"])
async def test_malformed_cycle_key_is_422(client, lead, login, ref):
    with _travel(TUESDAY_W46):
        auth = await login(client, lead.username)
        r = await client.get(f"/api/v1/cycles/{ref}", headers=auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_cycle_key"


@pytest.mark.parametrize("ref", ["2020-W01", "2026-W44", "2026-W49"])
async def test_cycle_that_never_existed_is_404(client, lead, login, ref):
    with _travel(TUESDAY_W46):
        auth = await login(client, lead.username)
        r = await client.get(f"/api/v1/cycles/{ref}", headers=auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    # Neither a past week nor a week beyond next is created by asking for it (and an error
    # response commits nothing: the lazy lifecycle simply runs again on the next request).
    year, week = (int(part) for part in ref.split("-W"))
    async with SessionLocal() as db:
        found = await db.execute(
            select(Cycle).where(Cycle.iso_year == year, Cycle.iso_week == week)
        )
        assert found.scalar_one_or_none() is None


async def test_two_racing_first_requests_leave_one_active_cycle(file_db):
    first, second = file_db

    async def _go(maker):
        async with maker() as db:
            c = await cycle_service.ensure_current(db, TUESDAY_W46)
            await db.commit()
            return c.id

    ids = await asyncio.gather(_go(first), _go(second))
    assert ids[0] == ids[1]
    async with first() as db:
        rows = (await db.execute(select(Cycle.iso_week, Cycle.status))).all()
    assert rows == [(46, "active")]
