"""Weekly cycles: the lazy lifecycle, close and carry-over, membership and history (D-08..D-17).

A cycle is one ISO week in `TEAM_TZ` (`core/cycle_calendar.py`). Nobody creates or closes one by
hand: `ensure_current(db, now)` runs at the start of every cycle-aware operation, closes (oldest
first) every non-closed cycle whose window has ended, and returns the active cycle, creating and
activating the calendar week's cycle when there is none (D-12, ADR 0014).

Rules (same as `user_service`):
- authorization is checked here (`require_lead`, before any lookup), not only in the adapters;
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`. Because
  `ensure_current` may close a cycle, every adapter that calls into this module commits, GETs
  included, or the close is rolled back and redone on the next request;
- `tickets.cycle_id` (the current-cycle pointer) changes only through
  `ticket_service.update_ticket`, so every move writes a `CYCLE_CHANGE` event via `log_event`;
  `cycle_tickets` (the membership history) is written only here;
- past weeks are never created: a gap of several weeks closes into the cycle for "now";
- a closed cycle is never re-activated or reopened.

`now` is a parameter everywhere so tests and the future worker can pass the instant; it defaults
to the current UTC time and must be aware.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, exists, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.cycle_calendar import (
    bounds,
    cycle_key,
    next_week,
    parse_cycle_key,
    prev_week,
    week_of,
)
from ..core.enums import CLOSED_STATUSES, CYCLE_STATUSES
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..core.ticket_keys import format_ticket_key, parse_ticket_ref
from ..models import Cycle, CycleTicket, Ticket, TicketAssignee, User
from .authz import SYSTEM, Actor, require_lead
from .ticket_service import _add_watcher, get_ticket_by_ref, update_ticket


def _tz() -> ZoneInfo:
    return ZoneInfo(settings.TEAM_TZ)


def _at(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("cycle_service needs an aware `now`")
    return now.astimezone(UTC)


async def _find(db: AsyncSession, iso_year: int, iso_week: int) -> Cycle | None:
    return (
        await db.execute(
            select(Cycle).where(Cycle.iso_year == iso_year, Cycle.iso_week == iso_week)
        )
    ).scalar_one_or_none()


async def _get_or_create(
    db: AsyncSession, iso_year: int, iso_week: int, *, status: str = "planned"
) -> Cycle:
    """The cycle row for an ISO week, created with `status` if it does not exist yet."""
    existing = await _find(db, iso_year, iso_week)
    if existing is not None:
        return existing
    starts_at, ends_at = bounds(iso_year, iso_week, _tz())
    cycle = Cycle(
        iso_year=iso_year,
        iso_week=iso_week,
        starts_at=starts_at,
        ends_at=ends_at,
        status=status,
    )
    db.add(cycle)
    await db.flush()
    return cycle


async def _active(db: AsyncSession) -> Cycle | None:
    return (await db.execute(select(Cycle).where(Cycle.status == "active"))).scalar_one_or_none()


async def _oldest_due(db: AsyncSession, now: datetime) -> Cycle | None:
    """The oldest non-closed cycle whose window has ended. `now` is bound as a parameter (never
    CURRENT_TIMESTAMP), so tests and the worker control the clock."""
    return (
        await db.execute(
            select(Cycle)
            .where(Cycle.status != "closed", Cycle.ends_at <= now)
            .order_by(Cycle.starts_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()


# ── Membership rows (D-15) ───────────────────────────────────────────────────


async def _upsert_row(
    db: AsyncSession, *, cycle: Cycle, ticket: Ticket, now: datetime, added_mid_cycle: bool
) -> CycleTicket:
    """Create the (cycle, ticket) row, or reset it when the ticket comes back (re-adding clears a
    `removed` outcome). Writers are serialised by BEGIN IMMEDIATE, so get-then-mutate is safe."""
    row = await db.get(CycleTicket, (cycle.id, ticket.id))
    if row is None:
        row = CycleTicket(cycle_id=cycle.id, ticket_id=ticket.id)
        db.add(row)
    row.added_at = now
    row.added_mid_cycle = added_mid_cycle
    row.outcome = None
    row.removed_at = None
    row.carried_to_cycle_id = None
    await db.flush()
    return row


async def add_ticket(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle: Cycle,
    ticket: Ticket,
    reason: str,
    now: datetime | None = None,
    event_extra: dict[str, Any] | None = None,
) -> CycleTicket:
    """Point `ticket` at `cycle` (through `update_ticket`, so a CYCLE_CHANGE event is written)
    and write its membership row. `reason` is plan | carry_over | auto_add.

    `added_mid_cycle` is `now >= cycle.starts_at`, except for carry-over: carried work is planned
    work of the new cycle. A ticket already in the cycle with an open row is a no-op. A row the
    ticket still has in another non-closed cycle is marked `removed` (it was moved, not
    finished); carry-over leaves the closing row to `_close`, which marks it `carried`.
    """
    now = _at(now)
    if ticket.cycle_id == cycle.id:
        row = await db.get(CycleTicket, (cycle.id, ticket.id))
        if row is not None and row.outcome is None:
            return row
    elif ticket.cycle_id is not None and reason != "carry_over":
        previous = await db.get(Cycle, ticket.cycle_id)
        if previous is not None and previous.status != "closed":
            old_row = await db.get(CycleTicket, (previous.id, ticket.id))
            if old_row is not None and old_row.outcome is None:
                old_row.outcome = "removed"
                old_row.removed_at = now

    await update_ticket(
        db,
        actor=actor,
        ticket=ticket,
        patch={"cycle_id": cycle.id},
        cycle_reason=reason,
        event_extra=event_extra,
    )
    mid_cycle = False if reason == "carry_over" else now >= cycle.starts_at
    return await _upsert_row(db, cycle=cycle, ticket=ticket, now=now, added_mid_cycle=mid_cycle)


async def remove_ticket(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle: Cycle,
    ticket: Ticket,
    now: datetime | None = None,
) -> None:
    """Take `ticket` out of `cycle`: the pointer is cleared (CYCLE_CHANGE, reason `plan`) and
    the row keeps `outcome='removed'` with `removed_at`, so the history still shows it."""
    now = _at(now)
    if ticket.cycle_id == cycle.id:
        await update_ticket(
            db, actor=actor, ticket=ticket, patch={"cycle_id": None}, cycle_reason="plan"
        )
    row = await db.get(CycleTicket, (cycle.id, ticket.id))
    if row is not None and row.outcome is None:
        row.outcome = "removed"
        row.removed_at = now
        await db.flush()


# ── Close and carry-over (D-13, D-14) ────────────────────────────────────────


async def _successor_key(db: AsyncSession, closing: Cycle, now: datetime) -> tuple[int, int]:
    """Where `closing`'s unfinished work goes. Read-only.

    The earliest existing non-closed cycle after `closing` that has not ended yet; else the
    week after `closing` while `now` is still inside (or before) it, i.e. an early close; else
    the cycle containing `now`. Past weeks are never chosen, so a gap of three weeks adds one
    carry, not three (Pitfall 7).
    """
    existing = (
        await db.execute(
            select(Cycle)
            .where(
                Cycle.id != closing.id,
                Cycle.status != "closed",
                Cycle.starts_at > closing.starts_at,
                Cycle.ends_at > now,
            )
            .order_by(Cycle.starts_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing.iso_year, existing.iso_week
    if now < closing.ends_at:
        week = next_week(closing.iso_year, closing.iso_week)
    else:
        week = week_of(now, _tz())
    # Defensive: never hand work to a closed week; move forward to the first open one.
    while (found := await _find(db, *week)) is not None and found.status == "closed":
        week = next_week(*week)
    return week


async def _successor(db: AsyncSession, closing: Cycle, now: datetime) -> Cycle:
    return await _get_or_create(db, *await _successor_key(db, closing, now))


async def _tickets_in(db: AsyncSession, cycle: Cycle) -> list[Ticket]:
    return list(
        (await db.execute(select(Ticket).where(Ticket.cycle_id == cycle.id).order_by(Ticket.id)))
        .scalars()
        .all()
    )


async def _close(
    db: AsyncSession,
    cycle: Cycle,
    *,
    actor: Actor,
    now: datetime,
    successor: Cycle | None = None,
) -> None:
    """Close `cycle` in the caller's transaction: outcomes for finished tickets, carry-over of
    the rest into the successor, leftovers marked removed, the summary snapshot, then
    `status = 'closed'`. Flushed before anything else is activated: the partial unique index
    `uq_cycles_one_active` is checked per statement (Pitfall 5). Does not activate anything.

    Carry-over goes through `add_ticket` → `update_ticket` → `log_event(notify=False)`: a
    CYCLE_CHANGE event per ticket, no notifications, status, assignees and watchers untouched.
    """
    if cycle.status == "closed":
        return
    for ticket in await _tickets_in(db, cycle):
        if ticket.status in CLOSED_STATUSES:
            row = await db.get(CycleTicket, (cycle.id, ticket.id))
            if row is None:  # defensive: a pointer without a row
                row = await _upsert_row(
                    db, cycle=cycle, ticket=ticket, now=now, added_mid_cycle=False
                )
            row.outcome = "done" if ticket.status == "DONE" else "wontfix"
            continue
        if successor is None:
            successor = await _successor(db, cycle, now)
        row = await db.get(CycleTicket, (cycle.id, ticket.id))
        if row is None:
            row = await _upsert_row(db, cycle=cycle, ticket=ticket, now=now, added_mid_cycle=False)
        await add_ticket(
            db, actor=actor, cycle=successor, ticket=ticket, reason="carry_over", now=now
        )
        row.outcome = "carried"
        row.carried_to_cycle_id = successor.id

    rows = list(
        (await db.execute(select(CycleTicket).where(CycleTicket.cycle_id == cycle.id)))
        .scalars()
        .all()
    )
    for row in rows:
        if row.outcome is None:  # the ticket left this cycle without a recorded removal
            row.outcome = "removed"
            row.removed_at = now
    carried = sum(1 for r in rows if r.outcome == "carried")
    cycle.summary_json = {
        "planned": sum(1 for r in rows if not r.added_mid_cycle),
        "added_mid_cycle": sum(1 for r in rows if r.added_mid_cycle),
        "done": sum(1 for r in rows if r.outcome == "done"),
        "wontfix": sum(1 for r in rows if r.outcome == "wontfix"),
        "carried": carried,
        "removed": sum(1 for r in rows if r.outcome == "removed"),
        "carried_to": successor.key if successor is not None and carried else None,
    }
    cycle.closed_at = now
    cycle.status = "closed"
    await db.flush()


async def ensure_current(db: AsyncSession, now: datetime | None = None) -> Cycle:
    """Close every due cycle (oldest first), then return the active cycle, creating and
    activating the calendar week's cycle when there is none (D-12). Idempotent: when nothing is
    due it costs two indexed queries and writes nothing."""
    now = _at(now)
    # Bounded: each pass closes one cycle, and closed cycles are never due again.
    while (due := await _oldest_due(db, now)) is not None:
        await _close(db, due, actor=SYSTEM, now=now)

    active = await _active(db)
    if active is not None:
        # The calendar week, or the week after it when a lead closed the week early (D-14).
        return active

    iso_year, iso_week = week_of(now, _tz())
    cycle = await _get_or_create(db, iso_year, iso_week)
    # Defensive: a closed week is never re-activated (Pitfall 6); move on to the next one.
    while cycle.status == "closed":
        cycle = await _get_or_create(db, *next_week(cycle.iso_year, cycle.iso_week))
    cycle.status = "active"
    await db.flush()
    return cycle


async def resolve_cycle(db: AsyncSession, ref: str, now: datetime | None = None) -> Cycle:
    """`current` | `next` | `2026-W46` → the cycle.

    - `current`: the active cycle (after the lazy lifecycle has run).
    - `next`: the week after the active one, created as `planned` if needed.
    - a key: the active or next week as above; any other existing cycle; otherwise 404
      `not_found` (past weeks and weeks beyond next are never created). A malformed key is 422
      `invalid_cycle_key`.
    """
    now = _at(now)
    value = ref.strip().lower() if isinstance(ref, str) else ""
    parsed = None if value in ("current", "next") else parse_cycle_key(ref)

    active = await ensure_current(db, now)
    following = next_week(active.iso_year, active.iso_week)
    if value == "current":
        return active
    if value == "next":
        return await _get_or_create(db, *following)

    assert parsed is not None
    if parsed == (active.iso_year, active.iso_week):
        return active
    if parsed == following:
        return await _get_or_create(db, *following)
    existing = await _find(db, *parsed)
    if existing is None:
        raise NotFoundError("not_found", f"Cycle {cycle_key(*parsed)} doesn't exist.")
    return existing


async def resolve_report_cycle(
    db: AsyncSession, ref: str, now: datetime | None = None
) -> tuple[Cycle, str]:
    """`current` | `previous` | `2026-W45` → (cycle, week) for a Friday report (D-02).

    `week` is `current` (the active cycle), `previous` (the week before it, which stays editable
    for late Monday submissions) or `past` (any other existing cycle, read-only). After an early
    close the active cycle is next week, so `previous` is the week just closed (Pitfall 12).

    Never creates a row: past weeks are never created (ADR 0014), and next week is not a report
    week. `previous` with no row for last week, or a key for a week that never existed, is 404
    `not_found`; `next`, any key after the active week (a planned next week included, so it is
    never shown as `past`) and anything unparseable are 422 `invalid_cycle_key`.
    """
    now = _at(now)
    value = ref.strip().lower() if isinstance(ref, str) else ""
    parsed = None if value in ("current", "previous") else parse_cycle_key(ref)

    active = await ensure_current(db, now)
    preceding = prev_week(active.iso_year, active.iso_week)
    if value == "current" or parsed == (active.iso_year, active.iso_week):
        return active, "current"
    if value == "previous" or parsed == preceding:
        row = await _find(db, *preceding)
        if row is None:
            raise NotFoundError("not_found", "There was no cycle last week.")
        return row, "previous"

    assert parsed is not None
    if parsed > (active.iso_year, active.iso_week):  # ISO (year, week) pairs order as tuples
        raise UnprocessableError(
            "invalid_cycle_key", "Reports exist only for this week and earlier."
        )
    existing = await _find(db, *parsed)
    if existing is None:
        raise NotFoundError("not_found", f"Cycle {cycle_key(*parsed)} doesn't exist.")
    return existing, "past"


@dataclass
class CycleView:
    """A cycle plus its position relative to the active one."""

    cycle: Cycle
    is_current: bool
    is_next: bool


async def view_of(db: AsyncSession, cycle: Cycle) -> CycleView:
    """Flags for `cycle`, relative to the active cycle (the caller ran `ensure_current`)."""
    active = await _active(db)
    if active is None:
        return CycleView(cycle=cycle, is_current=False, is_next=False)
    following = next_week(active.iso_year, active.iso_week)
    return CycleView(
        cycle=cycle,
        is_current=cycle.id == active.id,
        is_next=(cycle.iso_year, cycle.iso_week) == following,
    )


@dataclass
class CycleDetail:
    view: CycleView
    tickets: list[Ticket] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)


async def cycle_detail(db: AsyncSession, ref: str, now: datetime | None = None) -> CycleDetail:
    """The cycle, its flags, the tickets that point at it (by id) and the counts
    `{tickets, done, unassigned}`; `unassigned` = open tickets with no assignees."""
    cycle = await resolve_cycle(db, ref, now)
    tickets = await _tickets_in(db, cycle)
    done = sum(1 for t in tickets if t.status in CLOSED_STATUSES)
    unassigned = sum(1 for t in tickets if t.status not in CLOSED_STATUSES and not t.assignees)
    return CycleDetail(
        view=await view_of(db, cycle),
        tickets=tickets,
        counts={"tickets": len(tickets), "done": done, "unassigned": unassigned},
    )


@dataclass
class CloseResult:
    view: CycleView
    applied: bool
    already_closed: bool
    to_carry: int
    finished: int
    successor_key: str | None
    summary: dict[str, Any] | None


async def close_cycle(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle_ref: str,
    confirm: bool,
    now: datetime | None = None,
) -> CloseResult:
    """Lead-only manual close (D-14). Without `confirm` it is a preview and writes nothing beyond
    what the lazy lifecycle itself must write.

    - a closed cycle returns its stored summary with `already_closed` and writes nothing (D-13);
    - a planned cycle is 409 `cycle_not_active`;
    - the active cycle may close early: its unfinished tickets are carried (attributed to the
      lead), and the successor (next week) becomes active at once. The closed week is never
      re-activated.
    """
    require_lead(actor)  # before the key is even parsed (T-02-10)
    now = _at(now)
    await ensure_current(db, now)
    cycle = await resolve_cycle(db, cycle_ref, now)

    if cycle.status == "closed":
        summary = cycle.summary_json or {}
        return CloseResult(
            view=await view_of(db, cycle),
            applied=False,
            already_closed=True,
            to_carry=0,
            finished=int(summary.get("done", 0)) + int(summary.get("wontfix", 0)),
            successor_key=summary.get("carried_to"),
            summary=cycle.summary_json,
        )
    if cycle.status != "active":
        raise ConflictError("cycle_not_active", "Only the active cycle can be closed.")

    tickets = await _tickets_in(db, cycle)
    finished = sum(1 for t in tickets if t.status in CLOSED_STATUSES)
    to_carry = len(tickets) - finished
    if not confirm:
        return CloseResult(
            view=await view_of(db, cycle),
            applied=False,
            already_closed=False,
            to_carry=to_carry,
            finished=finished,
            successor_key=cycle_key(*await _successor_key(db, cycle, now)),
            summary=None,
        )

    successor = await _successor(db, cycle, now)
    await _close(db, cycle, actor=actor, now=now, successor=successor)
    successor.status = "active"
    await db.flush()
    return CloseResult(
        view=await view_of(db, cycle),
        applied=True,
        already_closed=False,
        to_carry=to_carry,
        finished=finished,
        successor_key=successor.key,
        summary=cycle.summary_json,
    )


# ── History, list, badges (D-16, D-17) ───────────────────────────────────────


@dataclass
class HistoryRow:
    ticket_id: int
    key: str
    title: str
    status: str
    assignees: list[int]
    added_at: datetime
    added_mid_cycle: bool
    outcome: str | None
    carried_to: str | None
    removed_at: datetime | None


@dataclass
class CycleHistory:
    view: CycleView
    planned: list[HistoryRow]
    added_mid_cycle: list[HistoryRow]
    done: list[HistoryRow]
    slipped: list[HistoryRow]
    removed: list[HistoryRow]
    summary: dict[str, Any] | None


async def cycle_history(
    db: AsyncSession, cycle_ref: str, now: datetime | None = None
) -> CycleHistory:
    """The five D-17 groups, all queries on `cycle_tickets`: planned (not added mid-cycle),
    added mid-cycle, done (done and wontfix), slipped (carried, with the carried-to key) and
    removed (with removed_at). A ticket can appear in two groups (planned and slipped)."""
    cycle = await resolve_cycle(db, cycle_ref, now)
    pairs = (
        await db.execute(
            select(CycleTicket, Ticket)
            .join(Ticket, Ticket.id == CycleTicket.ticket_id)
            .where(CycleTicket.cycle_id == cycle.id)
            .order_by(Ticket.id)
        )
    ).all()
    target_ids = {r.carried_to_cycle_id for r, _ in pairs if r.carried_to_cycle_id is not None}
    keys: dict[int, str] = {}
    if target_ids:
        for c in (await db.execute(select(Cycle).where(Cycle.id.in_(target_ids)))).scalars():
            keys[c.id] = c.key
    rows = [
        HistoryRow(
            ticket_id=t.id,
            key=format_ticket_key(t.id),
            title=t.title,
            status=t.status,
            assignees=[u.id for u in (t.assignees or [])],
            added_at=r.added_at,
            added_mid_cycle=r.added_mid_cycle,
            outcome=r.outcome,
            carried_to=keys.get(r.carried_to_cycle_id) if r.carried_to_cycle_id else None,
            removed_at=r.removed_at,
        )
        for r, t in pairs
    ]
    return CycleHistory(
        view=await view_of(db, cycle),
        planned=[r for r in rows if not r.added_mid_cycle],
        added_mid_cycle=[r for r in rows if r.added_mid_cycle],
        done=[r for r in rows if r.outcome in ("done", "wontfix")],
        slipped=[r for r in rows if r.outcome == "carried"],
        removed=[r for r in rows if r.outcome == "removed"],
        summary=cycle.summary_json,
    )


async def list_cycles(
    db: AsyncSession,
    *,
    status: str | None = None,
    limit: int = 20,
    now: datetime | None = None,
) -> list[CycleView]:
    """Cycles newest first (by `starts_at`), optionally one status. Runs the lazy lifecycle."""
    if status is not None and status not in CYCLE_STATUSES:
        raise UnprocessableError("invalid_input", f"status must be one of {CYCLE_STATUSES}")
    await ensure_current(db, now)
    stmt = select(Cycle).order_by(Cycle.starts_at.desc()).limit(max(1, min(limit, 50)))
    if status is not None:
        stmt = stmt.where(Cycle.status == status)
    return [await view_of(db, c) for c in (await db.execute(stmt)).scalars().all()]


@dataclass(frozen=True)
class TicketCycleInfo:
    cycle_key: str | None
    added_mid_cycle: bool
    carry_count: int


async def ticket_cycle_info(db: AsyncSession, tickets: list[Ticket]) -> dict[int, TicketCycleInfo]:
    """Badge data per ticket id, in two batched queries (D-16): the ticket's current cycle key,
    whether it was added mid-cycle (only while that cycle is not closed), and "Carried xN" =
    the number of its `cycle_tickets` rows with `outcome='carried'`."""
    if not tickets:
        return {}
    cycle_ids = {t.cycle_id for t in tickets if t.cycle_id is not None}
    cycles: dict[int, Cycle] = {}
    if cycle_ids:
        for c in (await db.execute(select(Cycle).where(Cycle.id.in_(cycle_ids)))).scalars():
            cycles[c.id] = c
    rows = (
        await db.execute(
            select(
                CycleTicket.ticket_id,
                CycleTicket.cycle_id,
                CycleTicket.added_mid_cycle,
                CycleTicket.outcome,
            ).where(CycleTicket.ticket_id.in_([t.id for t in tickets]))
        )
    ).all()
    carries: dict[int, int] = {}
    mid: set[tuple[int, int]] = set()
    for ticket_id, cycle_id, added_mid_cycle, outcome in rows:
        if outcome == "carried":
            carries[ticket_id] = carries.get(ticket_id, 0) + 1
        if added_mid_cycle and outcome is None:
            mid.add((ticket_id, cycle_id))
    out: dict[int, TicketCycleInfo] = {}
    for t in tickets:
        cycle = cycles.get(t.cycle_id) if t.cycle_id is not None else None
        out[t.id] = TicketCycleInfo(
            cycle_key=cycle.key if cycle is not None else None,
            added_mid_cycle=bool(
                cycle is not None and cycle.status != "closed" and (t.id, cycle.id) in mid
            ),
            carry_count=carries.get(t.id, 0),
        )
    return out


# ── Take and the unassigned list (D-20, D-21) ────────────────────────────────


async def take_ticket(
    db: AsyncSession, *, actor: User, ref: str | int, now: datetime | None = None
) -> Ticket:
    """The caller assigns themselves to a ticket nobody owns (D-20). Any member or lead may.

    - a closed ticket is 409 `ticket_closed`;
    - a ticket already assigned to exactly the caller is a no-op success (no event);
    - a ticket with any other assignee is 409 `already_taken`;
    - otherwise the caller becomes the only assignee through `update_ticket` (one normal
      ASSIGNEE_CHANGE event) and a watcher. The status is never touched.

    The assignees are read inside this BEGIN IMMEDIATE transaction, so of two concurrent takers
    the second sees the first one's assignment and gets `already_taken` (T-02-17).
    """
    await ensure_current(db, now)  # D-12: the week is never stale
    ticket = await get_ticket_by_ref(db, ref)
    if ticket.status in CLOSED_STATUSES:
        raise ConflictError("ticket_closed", "This ticket is already closed.")
    owners = {u.id for u in (ticket.assignees or [])}
    if owners == {actor.id}:
        return ticket
    if owners:
        raise ConflictError("already_taken", "Someone else already took this ticket.")
    await update_ticket(db, actor=actor, ticket=ticket, patch={"assignees": [actor.id]})
    # The assignee branch of update_ticket never auto-watches the actor (Pitfall 4).
    await _add_watcher(db, user_id=actor.id, ticket_id=ticket.id)
    await db.flush()
    return ticket


def _unowned():
    return ~exists().where(TicketAssignee.ticket_id == Ticket.id)


async def cycle_unassigned(
    db: AsyncSession, ref: str, now: datetime | None = None
) -> tuple[Cycle, list[Ticket]]:
    """Open tickets (not DONE / WONTFIX) of the cycle with no assignee, by id (D-21)."""
    cycle = await resolve_cycle(db, ref, now)
    tickets = (
        (
            await db.execute(
                select(Ticket)
                .where(
                    Ticket.cycle_id == cycle.id,
                    Ticket.status.notin_(sorted(CLOSED_STATUSES)),
                    _unowned(),
                )
                .order_by(Ticket.id)
            )
        )
        .scalars()
        .all()
    )
    return cycle, list(tickets)


# ── Planning with a preview (D-18, D-19) and the IN_PROGRESS auto-add (D-22) ──

PLAN_MAX_REFS = 200  # per list (RESEARCH A5; T-02-18)


@dataclass
class PlanItem:
    key: str
    ticket_id: int | None
    title: str | None
    action: str  # add | remove | skip
    reason: str | None  # skip reason: ticket_closed | already_in_cycle | not_in_cycle |
    # in_current_cycle | not_found


@dataclass
class PlanResult:
    view: CycleView
    items: list[PlanItem]
    applied: bool
    added: int
    removed: int
    skipped: int


def _plan_ids(refs: list[str | int] | None) -> list[int]:
    """Parse and deduplicate (keeping order). A malformed ref fails the whole plan with 422
    `invalid_ticket_key`; more than PLAN_MAX_REFS refs is 422 `invalid_plan`."""
    refs = list(refs or [])
    if len(refs) > PLAN_MAX_REFS:
        raise UnprocessableError("invalid_plan", f"Plan at most {PLAN_MAX_REFS} tickets per list.")
    return list(dict.fromkeys(parse_ticket_ref(r) for r in refs))


def _item(ticket_id: int, ticket: Ticket | None, action: str, reason: str | None) -> PlanItem:
    return PlanItem(
        key=format_ticket_key(ticket_id),
        ticket_id=ticket.id if ticket is not None else None,
        title=ticket.title if ticket is not None else None,
        action=action,
        reason=reason,
    )


async def plan_cycle(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle_ref: str,
    add: list[str | int] | None,
    remove: list[str | int] | None,
    apply: bool,
    now: datetime | None = None,
) -> PlanResult:
    """Lead-only planning of the current or the next cycle (D-18). The same call previews
    (`apply=False`, writes nothing to `cycle_tickets` or `tickets.cycle_id`) and applies, so the
    preview is exactly what applies (D-19). Applying twice gives the same state; the second call
    reports `already_in_cycle` / `not_in_cycle` skips.

    - add: a closed ticket is skipped (`ticket_closed`), one already in the target
      (`already_in_cycle`), one in the active cycle while planning next (`in_current_cycle`:
      carry-over handles it), a missing one (`not_found`). A ticket in no cycle, or in a closed
      one (Pitfall 9), is added; planning current with a ticket in next moves it (A3).
    - remove: a ticket not in the target is `not_in_cycle`, a missing one `not_found`.

    Every move goes through `add_ticket` / `remove_ticket` → `update_ticket` (CYCLE_CHANGE,
    reason `plan`). Each ticket is read inside this BEGIN IMMEDIATE transaction right before it is
    classified and applied, so a concurrent change shows up as a skip, never a lost update.
    """
    require_lead(actor)  # first: a member gets forbidden even for a bad key (T-02-16)
    now = _at(now)
    add_ids = _plan_ids(add)
    remove_ids = _plan_ids(remove)
    if set(add_ids) & set(remove_ids):
        raise UnprocessableError("invalid_plan", "A ticket can't be added and removed in one plan.")

    target = await resolve_cycle(db, cycle_ref, now)
    if target.status == "closed":
        raise ConflictError("cycle_read_only", "Past cycles can't be changed.")
    active = await ensure_current(db, now)
    view = await view_of(db, target)
    if not (view.is_current or view.is_next):
        raise ConflictError("cycle_read_only", "Past cycles can't be changed.")

    items: list[PlanItem] = []
    for ticket_id in add_ids:
        ticket = await db.get(Ticket, ticket_id)
        if ticket is None:
            items.append(_item(ticket_id, None, "skip", "not_found"))
        elif ticket.status in CLOSED_STATUSES:
            items.append(_item(ticket_id, ticket, "skip", "ticket_closed"))
        elif ticket.cycle_id == target.id:
            items.append(_item(ticket_id, ticket, "skip", "already_in_cycle"))
        elif view.is_next and ticket.cycle_id == active.id:
            items.append(_item(ticket_id, ticket, "skip", "in_current_cycle"))
        else:
            # No cycle, a closed cycle, or next week while planning current: all are adds.
            items.append(_item(ticket_id, ticket, "add", None))
            if apply:
                await add_ticket(
                    db, actor=actor, cycle=target, ticket=ticket, reason="plan", now=now
                )

    for ticket_id in remove_ids:
        ticket = await db.get(Ticket, ticket_id)
        if ticket is None:
            items.append(_item(ticket_id, None, "skip", "not_found"))
        elif ticket.cycle_id != target.id:  # target is never closed here
            items.append(_item(ticket_id, ticket, "skip", "not_in_cycle"))
        else:
            items.append(_item(ticket_id, ticket, "remove", None))
            if apply:
                await remove_ticket(db, actor=actor, cycle=target, ticket=ticket, now=now)

    return PlanResult(
        view=view,
        items=items,
        applied=apply,
        added=sum(1 for i in items if i.action == "add"),
        removed=sum(1 for i in items if i.action == "remove"),
        skipped=sum(1 for i in items if i.action == "skip"),
    )


async def auto_add(
    db: AsyncSession,
    *,
    actor: Actor,
    ticket: Ticket,
    active: Cycle,
    now: datetime | None = None,
    event_extra: dict[str, Any] | None = None,
) -> CycleTicket | None:
    """D-22: a ticket that moved into IN_PROGRESS joins the active cycle. A ticket already in it
    gets nothing. Otherwise `add_ticket(reason="auto_add")`: one CYCLE_CHANGE, no notification
    of its own, `added_mid_cycle` once the cycle has started, and a planned next-week row marked
    `removed`. Called only by `ticket_service` (update_ticket, create_ticket)."""
    if ticket.cycle_id == active.id:
        return None
    return await add_ticket(
        db,
        actor=actor,
        cycle=active,
        ticket=ticket,
        reason="auto_add",
        now=now,
        event_extra=event_extra,
    )


# ── The ?cycle= filter (D-23) ────────────────────────────────────────────────


async def cycle_filter(
    db: AsyncSession, value: str | None, now: datetime | None = None
) -> ColumnElement[bool] | None:
    """`current | next | none | 2026-W46` → a condition on `Ticket`, or None for no filter.

    - None or blank: no filter, so an unfiltered list is exactly what it was before;
    - `current`: the active cycle (after the lazy lifecycle);
    - `next`: the week after the active one (no row yet → nothing matches; a read never creates
      it);
    - `none`: no cycle, or a closed one (a finished ticket of a past week is in no current plan,
      Pitfall 9);
    - a key: that cycle; a well-formed key that never existed matches nothing (an empty list,
      not an error). Anything else is 422 `invalid_cycle_key`.
    """
    if value is None or not value.strip():
        return None
    word = value.strip().lower()
    active = await ensure_current(db, now)
    if word == "current":
        return Ticket.cycle_id == active.id
    if word == "next":
        found = await _find(db, *next_week(active.iso_year, active.iso_week))
    elif word == "none":
        closed = select(Cycle.id).where(Cycle.status == "closed")
        return or_(Ticket.cycle_id.is_(None), Ticket.cycle_id.in_(closed))
    else:
        found = await _find(db, *parse_cycle_key(value))
    return Ticket.cycle_id == found.id if found is not None else false()
