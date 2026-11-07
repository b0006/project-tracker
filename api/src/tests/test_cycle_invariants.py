"""The cycle membership invariant (D-15) across a scripted week: plan add, auto-add, plan remove,
re-add, plan next, a lazy close with carry-over and an early close.

After every step: each ticket whose `cycle_id` points at a non-closed cycle has exactly one
`cycle_tickets` row with a NULL outcome for that (cycle, ticket) pair, and no ticket has an open
row anywhere else (not in another cycle, not in a closed cycle).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import Cycle, CycleTicket, Ticket
from src.services import cycle_service, ticket_service

from .test_cycles import THURSDAY_W46, _travel
from .test_cycles_plan import _make

THURSDAY_W47 = datetime(2026, 11, 19, 12, tzinfo=UTC)


async def _assert_invariant(step: str) -> None:
    async with SessionLocal() as db:
        open_cycles = set(
            (await db.execute(select(Cycle.id).where(Cycle.status != "closed"))).scalars().all()
        )
        pointers = {
            (cycle_id, ticket_id)
            for ticket_id, cycle_id in (
                await db.execute(
                    select(Ticket.id, Ticket.cycle_id).where(Ticket.cycle_id.is_not(None))
                )
            ).all()
            if cycle_id in open_cycles
        }
        open_rows = [
            (cycle_id, ticket_id)
            for cycle_id, ticket_id in (
                await db.execute(
                    select(CycleTicket.cycle_id, CycleTicket.ticket_id).where(
                        CycleTicket.outcome.is_(None)
                    )
                )
            ).all()
        ]
    assert len(open_rows) == len(set(open_rows)), step  # (cycle, ticket) is the primary key
    assert set(open_rows) == pointers, step


async def _plan(lead, ref: str, add=(), remove=()) -> None:
    async with SessionLocal() as db:
        await cycle_service.plan_cycle(
            db, actor=lead, cycle_ref=ref, add=list(add), remove=list(remove), apply=True
        )
        await db.commit()


async def _status(actor, ticket_id: int, status: str) -> None:
    async with SessionLocal() as db:
        t = await db.get(Ticket, ticket_id)
        await ticket_service.update_ticket(db, actor=actor, ticket=t, patch={"status": status})
        await db.commit()


async def test_membership_invariant_holds_through_a_scripted_week(lead, alice):
    a, b, c, d = await _make(
        lead, [("A", "TODO"), ("B", "TODO"), ("C", "BACKLOG"), ("D", "TODO")], THURSDAY_W46
    )
    await _assert_invariant("start")
    with _travel(THURSDAY_W46):
        await _plan(lead, "current", add=[a, b])
        await _assert_invariant("plan add")
        await _status(alice, c, "IN_PROGRESS")
        await _assert_invariant("auto-add")
        await _plan(lead, "current", remove=[b])
        await _assert_invariant("plan remove")
        await _plan(lead, "current", add=[b])
        await _assert_invariant("re-add")
        await _plan(lead, "next", add=[d])
        await _assert_invariant("plan next")
        await _status(alice, a, "DONE")
        await _assert_invariant("done")

    with _travel(THURSDAY_W47):  # the lazy close carries B and C into W47, where D waits
        async with SessionLocal() as db:
            active = await cycle_service.ensure_current(db)
            await db.commit()
        assert active.key == "2026-W47"
        await _assert_invariant("lazy close")
        await _status(alice, d, "IN_PROGRESS")  # already in the week: nothing moves
        await _assert_invariant("start a planned ticket")

        async with SessionLocal() as db:  # the lead ends W47 early; W48 becomes current
            result = await cycle_service.close_cycle(
                db, actor=lead, cycle_ref="current", confirm=True
            )
            await db.commit()
        assert result.applied and result.successor_key == "2026-W48"
        await _assert_invariant("early close")

    async with SessionLocal() as db:
        keys = {
            t.id: (await db.get(Cycle, t.cycle_id)).key
            for t in (await db.execute(select(Ticket))).scalars()
            if t.cycle_id is not None
        }
    assert keys == {a: "2026-W46", b: "2026-W48", c: "2026-W48", d: "2026-W48"}
