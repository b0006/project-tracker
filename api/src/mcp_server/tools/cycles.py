"""Weekly cycle tools (D-14, D-20, D-24): read the week, list past weeks, read a week's history,
take a free ticket, and, lead-only, plan the week (preview, then apply) and close it early.

Cycles are named `current`, `next` or an ISO week key like `2026-W46` (Monday to Friday, Moscow
time by default). Every tool calls the same `cycle_service` functions as the REST handlers, after
`_actor(db)`, and commits: reading a cycle may close the previous week (ADR 0014). The lead check
for `close_cycle` lives in the service, before the key is parsed.
"""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ...core.db import SessionLocal
from ...core.ticket_keys import parse_ticket_ref
from ...models import Ticket, User
from ...schemas.ticket import TicketRefInput
from ...services import cycle_service, wip_service
from ..auth import _actor
from ..serializers import _ticket_brief, _ticket_full, cycle_dict, wip_warning_dicts
from ..server import mcp, mcp_adapter


def _cycle(view: cycle_service.CycleView) -> dict[str, Any]:
    return cycle_dict(view.cycle, is_current=view.is_current, is_next=view.is_next)


def _history_row(r: cycle_service.HistoryRow) -> dict[str, Any]:
    return {
        "key": r.key,
        "id": r.ticket_id,
        "title": r.title,  # plain short title, like every list row (D-25)
        "status": r.status,
        "added_at": r.added_at.isoformat(),
        "added_mid_cycle": r.added_mid_cycle,
        "outcome": r.outcome,
        "carried_to": r.carried_to,
        "removed_at": r.removed_at.isoformat() if r.removed_at else None,
    }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def cycle_status(cycle: str = "current") -> dict[str, Any]:
    """This week's (or another week's) plan: the window, counts, every ticket in the cycle with
    its Mid-cycle / Carried xN badges, and the unassigned open tickets anyone can take.
    `cycle` is `current` (default), `next` or a key like `2026-W46`. Weeks run Monday to Friday,
    Moscow time."""
    async with SessionLocal() as db:
        await _actor(db)
        detail = await cycle_service.cycle_detail(db, cycle)
        _, free = await cycle_service.cycle_unassigned(db, detail.view.cycle.key)
        info = await cycle_service.ticket_cycle_info(db, detail.tickets)
        await db.commit()  # persist any lazy close
        rows = {t.id: _ticket_brief(t, info[t.id]) for t in detail.tickets}
        return {
            "cycle": _cycle(detail.view),
            "counts": detail.counts,
            "tickets": [rows[t.id] for t in detail.tickets],
            "unassigned": [rows[t.id] for t in free if t.id in rows],
        }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def list_cycles(limit: int = 10) -> dict[str, Any]:
    """Weekly cycles, newest first (up to 50): key, Monday to Friday dates, status
    (planned / active / closed) and, for closed weeks, the close-time summary counts."""
    async with SessionLocal() as db:
        await _actor(db)
        views = await cycle_service.list_cycles(db, limit=limit)
        await db.commit()
        return {
            "items": [_cycle(v) | {"summary": v.cycle.summary_json} for v in views],
        }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def cycle_history(cycle: str) -> dict[str, Any]:
    """What happened in a week: planned, added mid-cycle, done (done and won't-fix), slipped
    (carried to a later week, with its key) and removed tickets, plus the summary counts.
    `cycle` is `current`, `next` or a key like `2026-W45`."""
    async with SessionLocal() as db:
        await _actor(db)
        h = await cycle_service.cycle_history(db, cycle)
        await db.commit()
        return {
            "cycle": _cycle(h.view),
            "planned": [_history_row(r) for r in h.planned],
            "added_mid_cycle": [_history_row(r) for r in h.added_mid_cycle],
            "done": [_history_row(r) for r in h.done],
            "slipped": [_history_row(r) for r in h.slipped],
            "removed": [_history_row(r) for r in h.removed],
            "summary": h.summary,
        }


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
@mcp_adapter
async def close_cycle(cycle: str = "current", confirm: bool = False) -> dict[str, Any]:
    """Lead-only. Close the active week early and carry its unfinished tickets to the next week,
    which becomes the current one at once. Weeks also close by themselves at Monday 00:00 Moscow
    time, so this is only for ending a week early. `cycle` is `current` (default) or the active
    week's key like `2026-W46`.
    Without confirm=true this only previews (how many tickets move, how many are finished, the
    next week's key); ask the user before passing confirm=true. Closing an already closed week
    returns its summary and changes nothing."""
    async with SessionLocal() as db:
        me = await _actor(db)
        result = await cycle_service.close_cycle(db, actor=me, cycle_ref=cycle, confirm=confirm)
        await db.commit()
        return {
            "cycle": _cycle(result.view),
            "applied": result.applied,
            "already_closed": result.already_closed,
            "to_carry": result.to_carry,
            "finished": result.finished,
            "successor_key": result.successor_key,
            "summary": result.summary,
        }


@mcp.tool(annotations=ToolAnnotations(idempotent_hint=True))
@mcp_adapter
async def take_ticket(ticket: TicketRefInput) -> dict[str, Any]:
    """Assign yourself to a ticket nobody owns. Already yours: no change. Someone else's:
    already_taken. A closed ticket: ticket_closed. The status stays as it is; you also start
    watching the ticket. Find free tickets with cycle_status (its `unassigned` list).
    `wip_warnings` (always present, empty when none) says, with a plain `message`, when you are
    now over your WIP limit; the take is saved anyway.

    - ticket: a key like UL-42 (a bare 42 also works)
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        before = await wip_service.ticket_state(db, parse_ticket_ref(ticket))
        taken = await cycle_service.take_ticket(db, actor=me, ref=ticket)
        assert before is not None  # take_ticket raised 404 for a missing ticket
        before_status, before_ids = before
        warnings = await wip_service.warnings_after(
            db,
            actor=me,
            ticket_id=taken.id,
            before_status=before_status,
            before_assignee_ids=before_ids,
            take=True,
        )
        await db.commit()
        t = (
            await db.execute(
                select(Ticket).options(selectinload(Ticket.assignees)).where(Ticket.id == taken.id)
            )
        ).scalar_one()
        info = await cycle_service.ticket_cycle_info(db, [t])
        result = _ticket_full(t, await db.get(User, t.reporter_id), info[t.id])
        result["wip_warnings"] = wip_warning_dicts(warnings, actor_id=me.id)
        return result


@mcp.tool(annotations=ToolAnnotations(idempotent_hint=True))
@mcp_adapter
async def plan_cycle(
    cycle: str,
    add: list[TicketRefInput] | None = None,
    remove: list[TicketRefInput] | None = None,
    apply: bool = False,
) -> dict[str, Any]:
    """Lead-only. Preview by default: shows what would be added, removed or skipped and why.
    Call again with apply=true only after the user agreed.

    - cycle: `current` or `next` (or that week's key like 2026-W47); past weeks are read-only
    - add / remove: ticket keys like UL-42 (bare numbers work), at most 200 each
    - skip reasons: ticket_closed, already_in_cycle, not_in_cycle, in_current_cycle (planning
      next with a ticket of this week: it carries over by itself), not_found
    Calling apply=true twice changes nothing the second time.
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        result = await cycle_service.plan_cycle(
            db, actor=me, cycle_ref=cycle, add=add or [], remove=remove or [], apply=apply
        )
        await db.commit()
        return {
            "cycle": _cycle(result.view),
            "applied": result.applied,
            "added": result.added,
            "removed": result.removed,
            "skipped": result.skipped,
            "items": [
                {
                    "key": i.key,
                    "id": i.ticket_id,
                    "title": i.title,  # plain short title, like every list row (D-25)
                    "action": i.action,
                    "reason": i.reason,
                }
                for i in result.items
            ],
        }
