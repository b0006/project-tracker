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
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.cycle_calendar import bounds, cycle_key, next_week, parse_cycle_key, week_of
from ..core.enums import CLOSED_STATUSES
from ..core.errors import NotFoundError
from ..models import Cycle, Ticket
from .authz import SYSTEM, Actor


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


async def _close(db: AsyncSession, cycle: Cycle, *, actor: Actor, now: datetime) -> None:
    """Close `cycle`. Flushed before anything else is activated: the partial unique index
    `uq_cycles_one_active` is checked per statement (Pitfall 5)."""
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
    tickets = list(
        (await db.execute(select(Ticket).where(Ticket.cycle_id == cycle.id).order_by(Ticket.id)))
        .scalars()
        .all()
    )
    done = sum(1 for t in tickets if t.status in CLOSED_STATUSES)
    unassigned = sum(1 for t in tickets if t.status not in CLOSED_STATUSES and not t.assignees)
    return CycleDetail(
        view=await view_of(db, cycle),
        tickets=tickets,
        counts={"tickets": len(tickets), "done": done, "unassigned": unassigned},
    )
