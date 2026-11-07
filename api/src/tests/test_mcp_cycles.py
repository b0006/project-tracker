"""MCP cycle tools (D-14, D-24, D-26): cycle_status, list_cycles, cycle_history, close_cycle and
whoami.cycle, called directly with the identity monkeypatched and the clock pinned (ADR 0013)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import ActivityEvent, Cycle, CycleTicket, Ticket

from .test_cycles import THURSDAY_W45, THURSDAY_W46, _seed, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _writes() -> tuple[int, int, int]:
    async with SessionLocal() as db:
        return (
            (await db.execute(select(func.count()).select_from(Cycle))).scalar_one(),
            (await db.execute(select(func.count()).select_from(ActivityEvent))).scalar_one(),
            (await db.execute(select(func.count()).select_from(CycleTicket))).scalar_one(),
        )


async def test_cycle_status_shows_the_window_tickets_and_unassigned(as_user, lead, alice):
    taken, free, done = await _seed(
        lead,
        [("Taken", "TODO", [alice.id]), ("Free", "TODO", []), ("Done", "DONE", [])],
        THURSDAY_W46,
    )
    as_user(alice)
    with _travel(THURSDAY_W46):
        r = await m.cycle_status()
        nxt = await m.cycle_status("next")
        by_key = await m.cycle_status("2026-W46")
    assert r["cycle"] == {
        "key": "2026-W46",
        "first_day": "2026-11-09",
        "last_day": "2026-11-13",
        "starts_at": "2026-11-08T21:00:00+00:00",
        "ends_at": "2026-11-15T21:00:00+00:00",
        "status": "active",
        "is_current": True,
        "is_next": False,
    }
    assert r["counts"] == {"tickets": 3, "done": 1, "unassigned": 1}
    assert [t["key"] for t in r["tickets"]] == [f"UL-{taken}", f"UL-{free}", f"UL-{done}"]
    assert all(next(iter(t)) == "key" for t in r["tickets"])  # key first
    assert [t["key"] for t in r["unassigned"]] == [f"UL-{free}"]
    assert r["tickets"][0]["added_mid_cycle"] is True and r["tickets"][0]["carry_count"] == 0
    assert (nxt["cycle"]["key"], nxt["cycle"]["status"], nxt["cycle"]["is_next"]) == (
        "2026-W47",
        "planned",
        True,
    )
    assert by_key["cycle"]["key"] == "2026-W46"


async def test_cycle_status_rejects_a_malformed_key(as_user, alice):
    as_user(alice)
    with (
        _travel(THURSDAY_W46),
        pytest.raises(m.ToolError, match=re.escape("(code: invalid_cycle_key)")),
    ):
        await m.cycle_status("abc")


async def test_list_cycles_and_history(as_user, lead, alice):
    (todo,) = await _seed(lead, [("Slips <b>", "TODO", [])], THURSDAY_W45)
    as_user(alice)
    with _travel(THURSDAY_W46):
        listed = await m.list_cycles(limit=10)
        h = await m.cycle_history("2026-W45")
    assert [c["key"] for c in listed["items"]] == ["2026-W46", "2026-W45"]
    assert h["cycle"]["key"] == "2026-W45"
    assert set(h) >= {"planned", "added_mid_cycle", "done", "slipped", "removed", "summary"}
    slipped = h["slipped"]
    assert [r["key"] for r in slipped] == [f"UL-{todo}"]
    assert slipped[0]["title"] == "Slips <b>"  # plain short title in rows (D-25)
    assert slipped[0]["carried_to"] == "2026-W46"
    assert h["summary"]["carried"] == 1


async def test_close_cycle_previews_by_default_then_closes(as_user, lead, alice):
    (todo,) = await _seed(lead, [("Open", "IN_PROGRESS", [alice.id])], THURSDAY_W46)
    as_user(lead)
    with _travel(THURSDAY_W46):
        before = await _writes()
        preview = await m.close_cycle()
        assert await _writes() == before
        assert preview["applied"] is False
        assert (preview["to_carry"], preview["finished"], preview["successor_key"]) == (
            1,
            0,
            "2026-W47",
        )
        closed = await m.close_cycle(confirm=True)
        assert closed["applied"] is True
        assert closed["cycle"]["status"] == "closed"
        status = await m.cycle_status()
    assert status["cycle"]["key"] == "2026-W47"
    assert [t["key"] for t in status["tickets"]] == [f"UL-{todo}"]
    assert status["tickets"][0]["carry_count"] == 1


async def test_member_cannot_close_a_cycle_over_mcp(as_user, member):
    as_user(member)
    with _travel(THURSDAY_W46):
        for args in ({}, {"cycle": "abc", "confirm": True}):
            with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
                await m.close_cycle(**args)


async def test_whoami_includes_the_current_cycle(as_user, alice):
    as_user(alice)
    with _travel(datetime(2026, 12, 30, 12, tzinfo=UTC)):
        r = await m.whoami()
    assert r["cycle"] == {
        "key": "2026-W53",
        "first_day": "2026-12-28",
        "last_day": "2027-01-01",
        "status": "active",
    }


# ── plan_cycle and auto-add over MCP (02-04) ─────────────────────────────────


async def _plan_counts() -> tuple[int, int, int]:
    async with SessionLocal() as db:
        return (
            (await db.execute(select(func.count()).select_from(CycleTicket))).scalar_one(),
            (
                await db.execute(
                    select(func.count()).select_from(Ticket).where(Ticket.cycle_id.is_not(None))
                )
            ).scalar_one(),
            (await db.execute(select(func.count()).select_from(ActivityEvent))).scalar_one(),
        )


async def test_plan_cycle_previews_by_default_then_applies(as_user, lead):
    as_user(lead)
    with _travel(THURSDAY_W46):
        a = await m.create_ticket(title="Plan me", area="BACKEND")
        before = await _plan_counts()
        preview = await m.plan_cycle("current", add=[a["key"]])
        assert await _plan_counts() == before
        assert preview["applied"] is False
        assert preview["cycle"]["key"] == "2026-W46"
        assert preview["items"] == [
            {"key": a["key"], "id": a["id"], "title": "Plan me", "action": "add", "reason": None}
        ]
        applied = await m.plan_cycle("current", add=[a["id"]], apply=True)
        assert applied["applied"] is True and applied["added"] == 1
        again = await m.plan_cycle("current", add=[a["key"]], apply=True)
        assert [(i["action"], i["reason"]) for i in again["items"]] == [
            ("skip", "already_in_cycle")
        ]
        status = await m.cycle_status()
    assert [t["key"] for t in status["tickets"]] == [a["key"]]
    with (
        _travel(THURSDAY_W46),
        pytest.raises(m.ToolError, match=re.escape("(code: invalid_ticket_key)")),
    ):
        await m.plan_cycle("current", add=["abc"])


async def test_member_cannot_plan_over_mcp(as_user, member):
    as_user(member)
    with _travel(THURSDAY_W46):
        for args in ({"cycle": "current"}, {"cycle": "abc", "add": ["x"], "apply": True}):
            with pytest.raises(m.ToolError, match=re.escape("(code: forbidden)")):
                await m.plan_cycle(**args)


async def test_mcp_update_ticket_to_in_progress_joins_the_week(as_user, alice):
    as_user(alice)
    with _travel(THURSDAY_W46):
        t = await m.create_ticket(title="Start me", area="FRONTEND")
        await m.update_ticket(t["key"], status="IN_PROGRESS")
        status = await m.cycle_status()
    assert [row["key"] for row in status["tickets"]] == [t["key"]]
    assert status["tickets"][0]["added_mid_cycle"] is True
