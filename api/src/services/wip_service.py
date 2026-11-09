"""The WIP read (D-02..D-05): the one place WIP counts are loaded.

Read-only and flush-free: nothing here writes, so the callers (`GET /wip`, and from later plans
the team views and the ticket-write warnings) need no commit for it. The rule itself lives in
`core/wip.py`; this module only loads the counts and the effective limits and runs them through it.

It imports only `core`, `models` and `sqlalchemy` at module top, so `team_query_service` and the
ticket adapters can import it without an import cycle.

Every count is a grouped statement, never a query per person or per ticket (T-05.4-04). The
built-in GitHub account and deactivated users never count and never appear (`is_system`, never
by username).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.wip import (
    REVIEW_STATUS,
    WIP_STATUSES,
    Limits,
    ReviewWip,
    person_state,
    review_state,
)
from ..models import Ticket, TicketAssignee, User


@dataclass(frozen=True)
class PersonWipRow:
    user_id: int
    count: int
    limit: int
    over: bool


@dataclass(frozen=True)
class WipSnapshot:
    limits: Limits
    review: ReviewWip
    people: list[PersonWipRow]  # every active non-system user, in roster order


async def effective_limits(db: AsyncSession) -> Limits:
    """The limits every WIP surface reports (D-01). Here the env defaults; 05.4-03 layers the
    lead's stored settings behind this same function, so its callers never change (`db` is
    already taken for that)."""
    return Limits(
        person=settings.WIP_PERSON_LIMIT,
        blocked_extra=settings.WIP_BLOCKED_EXTRA,
        review=settings.WIP_REVIEW_LIMIT,
    )


async def _person_counts(db: AsyncSession) -> dict[int, tuple[int, int]]:
    """`{user_id: (in_progress, blocked)}` for active non-system assignees, any cycle or none.
    A ticket with two assignees counts once for each. One grouped statement."""
    rows = await db.execute(
        select(TicketAssignee.user_id, Ticket.status, func.count())
        .join(Ticket, Ticket.id == TicketAssignee.ticket_id)
        .join(User, User.id == TicketAssignee.user_id)
        .where(
            Ticket.status.in_(WIP_STATUSES),
            User.is_active.is_(True),
            User.is_system.is_(False),
        )
        .group_by(TicketAssignee.user_id, Ticket.status)
    )
    counts: dict[int, tuple[int, int]] = {}
    for user_id, status, n in rows.all():
        in_progress, blocked = counts.get(user_id, (0, 0))
        if status == "BLOCKED":
            blocked += n
        else:
            in_progress += n
        counts[user_id] = (in_progress, blocked)
    return counts


async def _review_count(db: AsyncSession) -> int:
    """Every IN_REVIEW ticket, team-wide and in any cycle (D-03), whoever is assigned."""
    return (
        await db.execute(
            select(func.count()).select_from(Ticket).where(Ticket.status == REVIEW_STATUS)
        )
    ).scalar_one()


async def _roster(db: AsyncSession) -> list[User]:
    """Active people, never the built-in GitHub account, in name then username order (the
    order of `team_query_service._roster_order`, never by workload)."""
    rows = (
        (await db.execute(select(User).where(User.is_active.is_(True), User.is_system.is_(False))))
        .scalars()
        .all()
    )
    return sorted(rows, key=lambda u: (u.name.casefold(), u.username.casefold()))


async def snapshot(db: AsyncSession) -> WipSnapshot:
    """The review queue against its limit and every active person's WIP against theirs. A person
    with no tickets is 0 against their limit, never over."""
    limits = await effective_limits(db)
    counts = await _person_counts(db)
    people: list[PersonWipRow] = []
    for user in await _roster(db):
        in_progress, blocked = counts.get(user.id, (0, 0))
        state = person_state(
            in_progress, blocked, person_limit=limits.person, blocked_extra=limits.blocked_extra
        )
        people.append(
            PersonWipRow(user_id=user.id, count=state.count, limit=state.limit, over=state.over)
        )
    review = review_state(await _review_count(db), limits.review)
    return WipSnapshot(limits=limits, review=review, people=people)
