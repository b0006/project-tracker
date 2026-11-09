"""The WIP read (D-02..D-05): the one place WIP counts are loaded.

Read-only and flush-free: nothing here writes, so the callers (`GET /wip`, and from later plans
the team views and the ticket-write warnings) need no commit for it. The rule itself lives in
`core/wip.py`; this module only loads the counts and the effective limits (the env defaults
under the lead's stored values and personal overrides, written by `team_settings_service`) and
runs them through it.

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
    PersonWip,
    ReviewWip,
    person_state,
    review_state,
)
from ..models import TeamSettings, TeamSettingsOverride, Ticket, TicketAssignee, User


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
    """The team limits every WIP surface reports (D-01): the lead's stored value where there is
    one (`team_settings`, 05.4-03), else the env default. A missing row (a `create_all` DB) or a
    NULL column is the env default."""
    row = await db.get(TeamSettings, 1)

    def pick(stored: int | None, default: int) -> int:
        return stored if stored is not None else default

    return Limits(
        person=pick(row.wip_person_limit if row else None, settings.WIP_PERSON_LIMIT),
        blocked_extra=pick(row.wip_blocked_extra if row else None, settings.WIP_BLOCKED_EXTRA),
        review=pick(row.wip_review_limit if row else None, settings.WIP_REVIEW_LIMIT),
    )


async def person_limits(db: AsyncSession) -> dict[int, int]:
    """`{user_id: personal limit}` for the active non-system users with an override (D-01c).
    A deactivated user's stored override is ignored. One statement."""
    rows = await db.execute(
        select(TeamSettingsOverride.user_id, TeamSettingsOverride.wip_person_limit)
        .join(User, User.id == TeamSettingsOverride.user_id)
        .where(User.is_active.is_(True), User.is_system.is_(False))
    )
    return {user_id: limit for user_id, limit in rows.all()}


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


async def snapshot(db: AsyncSession, *, roster: list[User] | None = None) -> WipSnapshot:
    """The review queue against its limit and every active person's WIP against theirs (their
    personal limit where the lead set one). A person with no tickets is 0 against their limit,
    never over. A caller that already loaded the roster (active, non-system, in roster order,
    as `team_query_service.team_status` does) passes it to save the statement."""
    limits = await effective_limits(db)
    personal = await person_limits(db)
    counts = await _person_counts(db)
    people: list[PersonWipRow] = []
    for user in roster if roster is not None else await _roster(db):
        in_progress, blocked = counts.get(user.id, (0, 0))
        # A personal limit replaces the team's per-person limit; the BLOCKED extra still adds.
        state = person_state(
            in_progress,
            blocked,
            person_limit=personal.get(user.id, limits.person),
            blocked_extra=limits.blocked_extra,
        )
        people.append(
            PersonWipRow(user_id=user.id, count=state.count, limit=state.limit, over=state.over)
        )
    review = review_state(await _review_count(db), limits.review)
    return WipSnapshot(limits=limits, review=review, people=people)


# ── The team views' WIP blocks (D-05): team status and My work ──


@dataclass(frozen=True)
class TeamWipView:
    limits: Limits
    review: ReviewWip


@dataclass(frozen=True)
class MyWipView:
    limits: Limits
    me: PersonWip
    review: ReviewWip


def person_wip(snap: WipSnapshot, user_id: int) -> PersonWip:
    """One person's WIP from a snapshot. Someone missing from it (deactivated, or the built-in
    account) reads 0 against the team limit, never over."""
    for p in snap.people:
        if p.user_id == user_id:
            return PersonWip(count=p.count, limit=p.limit, over=p.over)
    return PersonWip(count=0, limit=snap.limits.person, over=False)


def team_wip(snap: WipSnapshot) -> TeamWipView:
    return TeamWipView(limits=snap.limits, review=snap.review)


def my_wip(snap: WipSnapshot, user_id: int) -> MyWipView:
    return MyWipView(limits=snap.limits, me=person_wip(snap, user_id), review=snap.review)


# ── Write-time warnings (D-06): after a take, a move or an assignment ──


@dataclass(frozen=True)
class WipWarningView:
    kind: str  # "person" or "review"
    user_id: int | None  # person warnings only
    name: str | None  # person warnings only, plain like every team tool
    count: int
    limit: int


async def ticket_state(db: AsyncSession, ticket_id: int) -> tuple[str, set[int]] | None:
    """`(status, assignee ids)` of a ticket read by query (never the relationship, which the REST
    handler refreshes only after the commit), or None when there is no such ticket. The adapters
    call it before a write and pass it to `warnings_after`."""
    status = (
        await db.execute(select(Ticket.status).where(Ticket.id == ticket_id))
    ).scalar_one_or_none()
    if status is None:
        return None
    ids = (
        (
            await db.execute(
                select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == ticket_id)
            )
        )
        .scalars()
        .all()
    )
    return status, set(ids)


async def warnings_after(
    db: AsyncSession,
    *,
    actor: User,
    ticket_id: int,
    before_status: str,
    before_assignee_ids: set[int],
    take: bool = False,
) -> list[WipWarningView]:
    """The WIP warnings one write earned, read from the flushed state before the commit (D-06).

    Called only by the REST take / PATCH adapters and the MCP `take_ticket` / `update_ticket`
    tools, never by `ticket_service`, so GitHub and worker moves never warn. It only reads: a
    warning never refuses or rolls back the change it describes.

    Person candidates: on a take, the actor (taking is starting, RESEARCH A1: an actor who is
    over after a take is warned even when the taken ticket stays TODO); otherwise every
    current assignee of an IN_PROGRESS or BLOCKED ticket whose load this write made heavier:
    their count went up (a move into IN_PROGRESS / BLOCKED, or being added to such a ticket) or
    their limit went down (BLOCKED → IN_PROGRESS losing the blocked extra). A move that keeps
    or lightens the load (IN_PROGRESS → BLOCKED, a title edit) never re-warns someone who was
    already over. Only the active non-system candidates who are now over their effective limit
    warn. Order: the actor first, then roster order, then the review warning (a move into
    IN_REVIEW, the one write that raises the queue, that put it over its limit, count > limit).
    """
    current = await ticket_state(db, ticket_id)
    if current is None:
        return []
    status, assignee_ids = current

    candidates: set[int] = set()
    if take:
        candidates.add(actor.id)
    if status in WIP_STATUSES:
        candidates |= assignee_ids  # filtered below to the ones whose load got heavier
    review_move = before_status != REVIEW_STATUS and status == REVIEW_STATUS

    warnings: list[WipWarningView] = []
    limits = await effective_limits(db) if candidates or review_move else None
    if candidates and limits is not None:
        personal = await person_limits(db)
        counts = await _person_counts(db)
        people = (
            (
                await db.execute(
                    select(User).where(
                        User.id.in_(candidates),
                        User.is_active.is_(True),
                        User.is_system.is_(False),
                    )
                )
            )
            .scalars()
            .all()
        )
        ordered = sorted(
            people, key=lambda u: (u.id != actor.id, u.name.casefold(), u.username.casefold())
        )
        for user in ordered:
            in_progress, blocked = counts.get(user.id, (0, 0))
            person_limit = personal.get(user.id, limits.person)
            state = person_state(
                in_progress, blocked, person_limit=person_limit, blocked_extra=limits.blocked_extra
            )
            if not state.over:
                continue
            if not (take and user.id == actor.id):
                # Their state before this write: the same counts with this ticket's share moved
                # back from (status, now assigned) to (before_status, assigned before).
                ip_before = (
                    in_progress
                    - (status == "IN_PROGRESS" and user.id in assignee_ids)
                    + (before_status == "IN_PROGRESS" and user.id in before_assignee_ids)
                )
                bl_before = (
                    blocked
                    - (status == "BLOCKED" and user.id in assignee_ids)
                    + (before_status == "BLOCKED" and user.id in before_assignee_ids)
                )
                before = person_state(
                    ip_before,
                    bl_before,
                    person_limit=person_limit,
                    blocked_extra=limits.blocked_extra,
                )
                if state.count <= before.count and state.limit >= before.limit:
                    continue  # no heavier than before this write: no new warning
            warnings.append(
                WipWarningView(
                    kind="person",
                    user_id=user.id,
                    name=user.name,
                    count=state.count,
                    limit=state.limit,
                )
            )
    if review_move and limits is not None:
        review = review_state(await _review_count(db), limits.review)
        if review.over:
            warnings.append(
                WipWarningView(
                    kind="review", user_id=None, name=None, count=review.count, limit=review.limit
                )
            )
    return warnings


def warning_message(w: WipWarningView, *, actor_id: int) -> str:
    """The plain D-06 line an MCP client reads for one warning."""
    if w.kind == "review":
        return f"WIP warning: review queue is over its limit ({w.count}/{w.limit}). Review first."
    if w.user_id == actor_id:
        return (
            f"WIP warning: you now have {w.count} tickets in progress (limit {w.limit}). "
            "Finish or move one before starting another."
        )
    return f"WIP warning: {w.name} now has {w.count} tickets in progress (limit {w.limit})."
