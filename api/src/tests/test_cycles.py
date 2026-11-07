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
from src.models import ActivityEvent, Cycle, CycleTicket, Notification, Ticket, User, Watcher
from src.services import cycle_service, ticket_service
from src.services.authz import SYSTEM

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


# ── Task 3: close, carry-over, early close, history ──────────────────────────

THURSDAY_W45 = datetime(2026, 11, 5, 12, tzinfo=UTC)
MONDAY_W46 = datetime(2026, 11, 8, 21, 0, 0, tzinfo=UTC)  # Monday 00:00 MSK
THURSDAY_W46 = datetime(2026, 11, 12, 12, tzinfo=UTC)


async def _seed(reporter: User, specs: list[tuple[str, str, list[int]]], at: datetime) -> list[int]:
    """Create tickets (title, status, assignee ids) and put them in the cycle active at `at`,
    through the services (never hand-written rows)."""
    ids: list[int] = []
    with _travel(at):
        async with SessionLocal() as db:
            cycle = await cycle_service.ensure_current(db)
            for title, status, assignees in specs:
                t = await ticket_service.create_ticket(
                    db,
                    actor=reporter,
                    title=title,
                    body_md="",
                    area="BACKEND",
                    status=status,
                    priority="MEDIUM",
                    type="TASK",
                    assignees=assignees,
                    labels=[],
                    due_date=None,
                )
                await cycle_service.add_ticket(
                    db, actor=SYSTEM, cycle=cycle, ticket=t, reason="plan"
                )
                ids.append(t.id)
            await db.commit()
    return ids


async def _counts() -> dict[str, int]:
    async with SessionLocal() as db:

        async def n(model) -> int:
            return (await db.execute(select(func.count()).select_from(model))).scalar_one()

        return {
            "cycles": await n(Cycle),
            "events": await n(ActivityEvent),
            "rows": await n(CycleTicket),
            "notifications": await n(Notification),
        }


async def _ensure(at: datetime) -> Cycle:
    with _travel(at):
        async with SessionLocal() as db:
            c = await cycle_service.ensure_current(db)
            await db.commit()
            return c


async def _rows(ticket_id: int) -> dict[str, CycleTicket]:
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Cycle.iso_year, Cycle.iso_week, CycleTicket)
                .join(Cycle, Cycle.id == CycleTicket.cycle_id)
                .where(CycleTicket.ticket_id == ticket_id)
            )
        ).all()
    return {f"{y}-W{w:02d}": row for y, w, row in rows}


async def _cycle_events(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(
                        ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "CYCLE_CHANGE"
                    )
                    .order_by(ActivityEvent.id)
                )
            )
            .scalars()
            .all()
        )


async def test_monday_midnight_msk_closes_the_week_and_carries_open_work(lead, alice, bob):
    done_id, wontfix_id, todo_id = await _seed(
        lead,
        [("Shipped", "DONE", []), ("Dropped", "WONTFIX", []), ("Open", "TODO", [alice.id])],
        THURSDAY_W45,
    )
    async with SessionLocal() as db:  # bob watches the open ticket
        db.add(Watcher(user_id=bob.id, ticket_id=todo_id))
        await db.commit()
    before = await _counts()
    async with SessionLocal() as db:
        todo_before = await db.get(Ticket, todo_id)
        watchers_before = set(
            (await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == todo_id)))
            .scalars()
            .all()
        )

    # One second before the boundary nothing happens.
    still = await _ensure(datetime(2026, 11, 8, 20, 59, 59, tzinfo=UTC))
    assert still.key == "2026-W45"
    assert await _counts() == before

    current = await _ensure(MONDAY_W46)
    assert (current.key, current.status) == ("2026-W46", "active")

    async with SessionLocal() as db:
        w45 = (await db.execute(select(Cycle).where(Cycle.iso_week == 45))).scalar_one()
        assert w45.status == "closed" and w45.closed_at == MONDAY_W46
        todo = await db.get(Ticket, todo_id)
        assert todo.cycle_id == current.id
        assert todo.status == todo_before.status == "TODO"
        assert [u.id for u in todo.assignees] == [alice.id]
        watchers = set(
            (await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == todo_id)))
            .scalars()
            .all()
        )
        assert watchers == watchers_before
        assert (await db.get(Ticket, done_id)).cycle_id == w45.id  # finished work stays put
        assert w45.summary_json == {
            "planned": 0,
            "added_mid_cycle": 3,
            "done": 1,
            "wontfix": 1,
            "carried": 1,
            "removed": 0,
            "carried_to": "2026-W46",
        }

    events = await _cycle_events(todo_id)
    carry = events[-1]
    assert carry.payload_json == {"from": "2026-W45", "to": "2026-W46", "reason": "carry_over"}
    assert carry.actor_id is None
    assert len([e for e in events if e.payload_json["reason"] == "carry_over"]) == 1

    assert (await _rows(done_id))["2026-W45"].outcome == "done"
    assert (await _rows(wontfix_id))["2026-W45"].outcome == "wontfix"
    rows = await _rows(todo_id)
    assert rows["2026-W45"].outcome == "carried"
    assert rows["2026-W45"].carried_to_cycle_id == current.id
    assert rows["2026-W46"].outcome is None and rows["2026-W46"].added_mid_cycle is False

    after = await _counts()
    assert after["notifications"] == before["notifications"]  # carry-over never notifies
    assert after["events"] == before["events"] + 1

    # Repeats write nothing.
    again = await _ensure(MONDAY_W46)
    assert again.id == current.id
    assert await _counts() == after


async def test_two_get_requests_after_the_boundary_write_one_set_of_events(client, lead, login):
    (todo_id,) = await _seed(lead, [("Open", "TODO", [])], THURSDAY_W45)
    with _travel(MONDAY_W46):
        auth = await login(client, lead.username)
        first = await client.get("/api/v1/cycles/current", headers=auth)
        second = await client.get("/api/v1/cycles/current", headers=auth)
    assert first.status_code == second.status_code == 200
    assert first.json()["cycle"]["key"] == second.json()["cycle"]["key"] == "2026-W46"
    assert [t["id"] for t in second.json()["tickets"]] == [todo_id]
    carries = [e for e in await _cycle_events(todo_id) if e.payload_json["reason"] == "carry_over"]
    assert len(carries) == 1


async def test_a_gap_of_weeks_carries_once_and_creates_no_empty_weeks(lead):
    (todo_id,) = await _seed(lead, [("Idle", "TODO", [])], THURSDAY_W45)
    current = await _ensure(datetime(2026, 11, 25, 9, tzinfo=UTC))
    assert current.key == "2026-W48"
    async with SessionLocal() as db:
        weeks = sorted((await db.execute(select(Cycle.iso_week))).scalars().all())
        assert weeks == [45, 48]
        t = await db.get(Ticket, todo_id)
        assert t.cycle_id == current.id
        info = await cycle_service.ticket_cycle_info(db, [t])
    assert info[todo_id].carry_count == 1
    assert info[todo_id].cycle_key == "2026-W48"


async def test_carried_through_the_new_year_counts_two(lead):
    (todo_id,) = await _seed(lead, [("Long one", "TODO", [])], datetime(2026, 12, 23, tzinfo=UTC))
    w53 = await _ensure(datetime(2026, 12, 30, 12, tzinfo=UTC))
    assert w53.key == "2026-W53"
    w01 = await _ensure(datetime(2027, 1, 5, 12, tzinfo=UTC))
    assert w01.key == "2027-W01"
    rows = await _rows(todo_id)
    assert {k: r.outcome for k, r in rows.items()} == {
        "2026-W52": "carried",
        "2026-W53": "carried",
        "2027-W01": None,
    }
    async with SessionLocal() as db:
        t = await db.get(Ticket, todo_id)
        info = await cycle_service.ticket_cycle_info(db, [t])
    assert info[todo_id].carry_count == 2
    assert info[todo_id].cycle_key == "2027-W01"
    assert info[todo_id].added_mid_cycle is False


async def test_manual_early_close_previews_then_closes_and_carries(client, lead, login, alice):
    open_id, _done_id = await _seed(
        lead, [("Open", "IN_PROGRESS", [alice.id]), ("Done", "DONE", [])], THURSDAY_W46
    )
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        before = await _counts()
        r = await client.post("/api/v1/cycles/current/close", json={"confirm": False}, headers=auth)
        assert r.status_code == 200, r.text
        preview = r.json()
        assert preview["applied"] is False and preview["already_closed"] is False
        assert (preview["to_carry"], preview["finished"]) == (1, 1)
        assert preview["successor_key"] == "2026-W47"
        assert preview["cycle"]["key"] == "2026-W46"
        assert await _counts() == before  # a preview writes nothing

        r = await client.post("/api/v1/cycles/current/close", json={"confirm": True}, headers=auth)
        assert r.status_code == 200, r.text
        closed = r.json()
        assert closed["applied"] is True
        assert closed["cycle"]["status"] == "closed"
        assert closed["successor_key"] == "2026-W47"
        assert closed["summary"]["carried"] == 1
        assert closed["cycle"]["closed_at"] < closed["cycle"]["ends_at"]

        cur = await client.get("/api/v1/cycles/current", headers=auth)
        assert cur.json()["cycle"]["key"] == "2026-W47"
        assert [t["id"] for t in cur.json()["tickets"]] == [open_id]

        after = await _counts()
        again = await client.post(
            "/api/v1/cycles/2026-W46/close", json={"confirm": True}, headers=auth
        )
        assert again.status_code == 200, again.text
        assert again.json()["already_closed"] is True
        assert again.json()["summary"] == closed["summary"]
        assert await _counts() == after

        planned = await client.post(
            "/api/v1/cycles/next/close", json={"confirm": True}, headers=auth
        )
        assert planned.status_code == 409, planned.text
        assert planned.json()["code"] == "cycle_not_active"

    # The closed calendar week is never re-activated later that Thursday.
    later = await _ensure(datetime(2026, 11, 12, 20, tzinfo=UTC))
    assert later.key == "2026-W47"
    events = await _cycle_events(open_id)
    assert events[-1].payload_json == {"from": "2026-W46", "to": "2026-W47", "reason": "carry_over"}
    assert events[-1].actor_id == lead.id  # an early close is attributed to the lead
    async with SessionLocal() as db:
        assert (await db.get(Ticket, open_id)).status == "IN_PROGRESS"


@pytest.mark.parametrize("ref", ["current", "abc"])
async def test_member_cannot_close_a_cycle(client, member, login, ref):
    with _travel(THURSDAY_W46):
        auth = await login(client, member.username)
        r = await client.post(f"/api/v1/cycles/{ref}/close", json={"confirm": True}, headers=auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_lead_closing_a_malformed_key_gets_422(client, lead, login):
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        r = await client.post("/api/v1/cycles/abc/close", json={"confirm": True}, headers=auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_cycle_key"


async def test_history_has_five_groups_and_the_list_is_newest_first(client, lead, login):
    planned_id, extra_id, removed_id = await _seed(
        lead, [("Planned", "TODO", []), ("Extra", "DONE", []), ("Gone", "TODO", [])], THURSDAY_W45
    )
    async with SessionLocal() as db:  # make the first row "planned" and remove the third
        row = (
            await db.execute(select(CycleTicket).where(CycleTicket.ticket_id == planned_id))
        ).scalar_one()
        cycle = await db.get(Cycle, row.cycle_id)
        row.added_mid_cycle = False
        gone = await db.get(Ticket, removed_id)
        with _travel(THURSDAY_W45):
            await cycle_service.remove_ticket(db, actor=SYSTEM, cycle=cycle, ticket=gone)
        await db.commit()

    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        h = await client.get("/api/v1/cycles/2026-W45/history", headers=auth)
        listed = await client.get("/api/v1/cycles?status=closed&limit=20", headers=auth)
        everything = await client.get("/api/v1/cycles", headers=auth)
    assert h.status_code == 200, h.text
    body = h.json()
    assert body["cycle"]["key"] == "2026-W45"
    keys = {
        g: [r["key"] for r in body[g]]
        for g in ("planned", "added_mid_cycle", "done", "slipped", "removed")
    }
    assert keys == {
        "planned": [f"UL-{planned_id}"],
        "added_mid_cycle": [f"UL-{extra_id}", f"UL-{removed_id}"],
        "done": [f"UL-{extra_id}"],
        "slipped": [f"UL-{planned_id}"],
        "removed": [f"UL-{removed_id}"],
    }
    assert body["slipped"][0]["carried_to"] == "2026-W46"
    assert body["removed"][0]["removed_at"] is not None
    assert body["summary"]["carried"] == 1 and body["summary"]["removed"] == 1

    assert listed.status_code == 200, listed.text
    assert [c["key"] for c in listed.json()["items"]] == ["2026-W45"]
    assert [c["key"] for c in everything.json()["items"]] == ["2026-W46", "2026-W45"]


async def test_generic_patch_cannot_move_a_ticket_between_cycles(client, lead, login):
    (todo_id,) = await _seed(lead, [("Pinned", "TODO", [])], THURSDAY_W46)
    async with SessionLocal() as db:
        cycle_id = (await db.get(Ticket, todo_id)).cycle_id
    with _travel(THURSDAY_W46):
        auth = await login(client, lead.username)
        r = await client.patch(
            f"/api/v1/tickets/UL-{todo_id}", json={"cycle_id": cycle_id + 100}, headers=auth
        )
    assert r.status_code == 200, r.text
    async with SessionLocal() as db:
        assert (await db.get(Ticket, todo_id)).cycle_id == cycle_id


async def test_watchers_dashboard_shows_the_tracker_carry_event(client, lead, alice, login):
    (todo_id,) = await _seed(lead, [("Watched", "TODO", [])], THURSDAY_W45)
    async with SessionLocal() as db:
        db.add(Watcher(user_id=alice.id, ticket_id=todo_id))
        await db.commit()
    with _travel(MONDAY_W46):
        await _ensure(MONDAY_W46)
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/dashboard", headers=auth)
    assert r.status_code == 200, r.text
    kinds = [(e["kind"], e["actor_id"]) for e in r.json()["my_watched_updates"]]
    assert ("CYCLE_CHANGE", None) in kinds
