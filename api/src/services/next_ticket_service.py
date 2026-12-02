"""What can I take next (ADR 0032): the one read model behind REST `GET /me/available-tickets`,
`GET /me/next-tickets` and MCP `available_tickets`, `suggest_next_tickets`.

Computed on read, writes nothing (it runs `cycle_service.ensure_current` like every cycle-aware
read, so adapters commit). The rules and the score live in `core/next_tickets.py`; this module
loads the facts in a fixed number of statements, however many tickets there are:
the open phases, the not-started tickets of those phases, their dependency summaries, then for a
suggestion the caller's history (assignments, past assignments, comments, PRs) and their WIP.

Only the caller's own history is read, and only the caller sees it: there is no per-person
number about anyone else and no ranking of people. The score ranks tickets for one person.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core import next_tickets as rules
from ..core.enums import AREAS
from ..core.errors import NotFoundError, UnprocessableError
from ..core.phase_nums import normalise_num
from ..core.ticket_keys import format_ticket_key, parse_ticket_ref
from ..models import ActivityEvent, Comment, Ticket, TicketAssignee, TicketGitLink, User
from . import cycle_service, dependency_service, roadmap_service, wip_service

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
SUGGEST_DEFAULT = 5
SUGGEST_MAX = 20
UP_NEXT_MAX = 5
OPEN_WORK = ("IN_PROGRESS", "IN_REVIEW", "BLOCKED")


@dataclass(frozen=True)
class PhaseRef:
    num: str
    title: str
    started: bool
    track: str


@dataclass(frozen=True)
class AvailableTicket:
    ticket: Ticket
    phase: PhaseRef
    in_current_cycle: bool
    assigned_to_me: bool
    blocks_count: int
    depends_on: list[str]


@dataclass(frozen=True)
class AvailableView:
    cycle_key: str
    total: int  # available before the limit
    tickets: list[AvailableTicket]


@dataclass(frozen=True)
class Suggestion:
    item: AvailableTicket
    score: int
    why: str
    reasons: list[rules.Reason]
    matched: list[str]  # the caller's own past tickets the reasons name


@dataclass(frozen=True)
class UpNext:
    ticket: Ticket
    phase: PhaseRef
    after: list[str]  # keys of the caller's open tickets it waits for


@dataclass(frozen=True)
class ProfileEntry:
    value: str
    tickets: int


@dataclass(frozen=True)
class SuggestView:
    cycle_key: str
    in_progress: list[Ticket]  # the caller's IN_PROGRESS, BLOCKED and IN_REVIEW tickets
    wip: wip_service.PersonWip
    advice: str
    suggestions: list[Suggestion]
    up_next: list[UpNext]
    available_total: int
    history_tickets: int
    top_areas: list[ProfileEntry]
    top_labels: list[ProfileEntry]


def _clamp(n: int | None, default: int, top: int) -> int:
    if n is None:
        return default
    return max(1, min(int(n), top))


def _key_ids(keys: list[str]) -> tuple[int, ...]:
    return tuple(parse_ticket_ref(k) for k in keys)


@dataclass
class _Facts:
    cycle_key: str
    phases: dict[int, rules.PhaseFacts]
    phase_refs: dict[int, PhaseRef]
    tickets: dict[int, Ticket]  # not-started tickets in open phases
    facts: dict[int, rules.TicketFacts]


async def _load(db: AsyncSession, *, now: datetime | None = None) -> _Facts:
    active = await cycle_service.ensure_current(db, now)
    views = await roadmap_service.list_phases(db, view="all")
    phases = {
        v.id: rules.PhaseFacts(id=v.id, num=v.num, status=v.status, track=v.track.state)
        for v in views
    }
    refs = {
        v.id: PhaseRef(num=v.num, title=v.title, started=phases[v.id].started, track=v.track.state)
        for v in views
    }
    open_ids = [pid for pid, p in phases.items() if p.open]
    rows: list[Ticket] = []
    if open_ids:
        rows = list(
            (
                await db.execute(
                    select(Ticket)
                    .options(selectinload(Ticket.assignees))
                    .where(Ticket.status.in_(rules.NOT_STARTED), Ticket.phase_id.in_(open_ids))
                )
            )
            .scalars()
            .all()
        )
    deps = await dependency_service.row_summaries(db, [t.id for t in rows])
    facts: dict[int, rules.TicketFacts] = {}
    for t in rows:
        d = deps[t.id]
        facts[t.id] = rules.TicketFacts(
            id=t.id,
            status=t.status,
            priority=t.priority,
            area=t.area,
            labels=tuple(t.label_list),
            assignee_ids=frozenset(u.id for u in t.assignees or []),
            phase_id=t.phase_id,
            in_current_cycle=t.cycle_id == active.id,
            open_needs=_key_ids(d.blocked_by),
            needs=_key_ids(d.depends_on),
            blocks_count=d.blocks_count,
        )
    return _Facts(
        cycle_key=active.key,
        phases=phases,
        phase_refs=refs,
        tickets={t.id: t for t in rows},
        facts=facts,
    )


def _item(f: _Facts, tid: int, me: int) -> AvailableTicket:
    t, fx = f.tickets[tid], f.facts[tid]
    return AvailableTicket(
        ticket=t,
        phase=f.phase_refs[fx.phase_id],  # type: ignore[index]  # available ⇒ in a phase
        in_current_cycle=fx.in_current_cycle,
        assigned_to_me=me in fx.assignee_ids,
        blocks_count=fx.blocks_count,
        depends_on=[format_ticket_key(i) for i in sorted(fx.needs)],
    )


def _available_ids(f: _Facts, me: int) -> list[int]:
    ids = [tid for tid, fx in f.facts.items() if rules.is_available(fx, me=me, phases=f.phases)]
    return sorted(ids, key=lambda tid: rules.available_order(f.facts[tid], f.phases))


async def available(
    db: AsyncSession,
    *,
    actor: User,
    area: str | None = None,
    phase: object | None = None,
    limit: int | None = None,
    now: datetime | None = None,
) -> AvailableView:
    """Tickets the caller can take right now, in the ADR 0032 order. `area` is one ticket area,
    `phase` a phase number string (422 `invalid_phase_num`, 404 `not_found` when unknown); a phase
    that is not open simply has nothing available."""
    if area is not None and area not in AREAS:
        raise UnprocessableError("invalid_input", f"area is one of {', '.join(AREAS)}.")
    phase_num = normalise_num(phase) if phase is not None else None
    f = await _load(db, now=now)
    phase_id = None
    if phase_num is not None:
        phase_id = next((pid for pid, p in f.phases.items() if p.num == phase_num), None)
        if phase_id is None:
            raise NotFoundError("not_found", f"No phase {phase_num}.")
    ids = [
        tid
        for tid in _available_ids(f, actor.id)
        if (area is None or f.facts[tid].area == area)
        and (phase_id is None or f.facts[tid].phase_id == phase_id)
    ]
    n = _clamp(limit, DEFAULT_LIMIT, MAX_LIMIT)
    return AvailableView(
        cycle_key=f.cycle_key,
        total=len(ids),
        tickets=[_item(f, tid, actor.id) for tid in ids[:n]],
    )


# ── Suggestions ──────────────────────────────────────────────────────────────


async def _history(db: AsyncSession, actor: User) -> dict[int, str]:
    """`{ticket id: strongest role}` of the caller's own history: `done` (a DONE ticket they hold
    or held), `assigned` (started work they hold or held), `pr` (a linked PR they authored),
    `commented`. A not-started assignment is a reservation, not history. Four statements."""
    held: set[int] = set(
        (
            await db.execute(
                select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == actor.id)
            )
        ).scalars()
    )
    for tid, payload in (
        await db.execute(
            select(ActivityEvent.ticket_id, ActivityEvent.payload_json).where(
                ActivityEvent.kind == "ASSIGNEE_CHANGE"
            )
        )
    ).all():
        to = (payload or {}).get("to") if isinstance(payload, dict) else None
        if isinstance(to, list) and actor.id in to:
            held.add(tid)
    commented = set(
        (
            await db.execute(
                select(Comment.ticket_id).where(Comment.author_id == actor.id).distinct()
            )
        ).scalars()
    )
    pr_conds = []
    if actor.github_user_id is not None:
        pr_conds.append(TicketGitLink.author_github_id == actor.github_user_id)
    if actor.github_login:
        pr_conds.append(func.lower(TicketGitLink.author_login) == actor.github_login.lower())
    authored: set[int] = set()
    if pr_conds:
        authored = set(
            (
                await db.execute(
                    select(TicketGitLink.ticket_id)
                    .where(TicketGitLink.kind == "pr", or_(*pr_conds))
                    .distinct()
                )
            ).scalars()
        )
    status = dict(
        (
            await db.execute(
                select(Ticket.id, Ticket.status).where(Ticket.id.in_(held | commented | authored))
            )
        ).all()
    )
    out: dict[int, str] = {}
    for tid, st in status.items():
        if tid in held and st == "DONE":
            out[tid] = "done"
        elif tid in held and st not in (*rules.NOT_STARTED, "IDEA", "WONTFIX"):
            out[tid] = "assigned"
        elif tid in authored:
            out[tid] = "pr"
        elif tid in commented:
            out[tid] = "commented"
    return out


async def _history_facts(db: AsyncSession, ids: set[int]) -> dict[int, rules.TicketFacts]:
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(
                Ticket.id,
                Ticket.status,
                Ticket.priority,
                Ticket.area,
                Ticket.labels,
                Ticket.phase_id,
            ).where(Ticket.id.in_(ids))
        )
    ).all()
    return {
        tid: rules.TicketFacts(
            id=tid,
            status=st,
            priority=pr,
            area=area,
            labels=tuple(
                x for x in (labels if isinstance(labels, list) else []) if isinstance(x, str)
            ),
            assignee_ids=frozenset(),
            phase_id=phase_id,
            in_current_cycle=False,
            open_needs=(),
        )
        for tid, st, pr, area, labels, phase_id in rows
    }


def _advice(
    in_progress: list[Ticket], wip: wip_service.PersonWip, suggestions: list[Suggestion]
) -> str:
    active = [t for t in in_progress if t.status in ("IN_PROGRESS", "BLOCKED")]
    review = [t for t in in_progress if t.status == "IN_REVIEW"]
    if active and wip.count >= wip.limit:
        keys = ", ".join(format_ticket_key(t.id) for t in active)
        return (
            f"Finish {keys} first: you hold {wip.count} of your WIP limit {wip.limit} "
            "(in progress plus blocked). The suggestions are for after that."
        )
    if not suggestions:
        return (
            "Nothing is available to you right now. Review a teammate's pull request, or say "
            '"nothing to take" in the Help line of your daily.'
        )
    first = format_ticket_key(suggestions[0].item.ticket.id)
    if active:
        keys = ", ".join(format_ticket_key(t.id) for t in active)
        return f"You are under your WIP limit with {keys} open; {first} fits best next."
    if review:
        keys = ", ".join(format_ticket_key(t.id) for t in review)
        return f"{keys} is in review; meanwhile take {first}."
    return f"Nothing in progress: take {first} (take_ticket, or set it IN_PROGRESS)."


def _top(counter: Counter, n: int = 3) -> list[ProfileEntry]:
    return [ProfileEntry(value=str(k), tickets=v) for k, v in counter.most_common(n)]


async def suggest(
    db: AsyncSession,
    *,
    actor: User,
    limit: int | None = None,
    now: datetime | None = None,
) -> SuggestView:
    """The available tickets ranked for the caller with a `why` each, what the caller already
    has open (and whether to finish it first), and `up_next`: blocked tickets that wait only on
    the caller's own open work."""
    f = await _load(db, now=now)
    me = actor.id
    avail = _available_ids(f, me)

    in_progress = list(
        (
            await db.execute(
                select(Ticket)
                .options(selectinload(Ticket.assignees))
                .join(TicketAssignee, TicketAssignee.ticket_id == Ticket.id)
                .where(TicketAssignee.user_id == me, Ticket.status.in_(OPEN_WORK))
                .order_by(Ticket.id)
            )
        )
        .scalars()
        .all()
    )
    open_ids = {t.id for t in in_progress}
    history = await _history(db, actor)
    hist_facts = await _history_facts(db, set(history) | open_ids)
    profile = rules.build_profile(history, hist_facts, open_ids=open_ids)

    scored: list[Suggestion] = []
    for tid in avail:
        reasons = rules.score(f.facts[tid], me=me, phases=f.phases, profile=profile)
        scored.append(
            Suggestion(
                item=_item(f, tid, me),
                score=rules.total(reasons),
                why=rules.why(reasons),
                reasons=reasons,
                matched=rules.matched(reasons),
            )
        )
    order = {tid: i for i, tid in enumerate(avail)}
    scored.sort(key=lambda s: (-s.score, order[s.item.ticket.id]))
    scored = scored[: _clamp(limit, SUGGEST_DEFAULT, SUGGEST_MAX)]

    up_next: list[UpNext] = []
    if open_ids:
        waiting = [
            fx
            for fx in f.facts.values()
            if fx.open_needs
            and set(fx.open_needs) <= open_ids
            and (not fx.assignee_ids or me in fx.assignee_ids)
            and f.phases[fx.phase_id].open  # type: ignore[index]
        ]
        waiting.sort(key=lambda fx: rules.available_order(fx, f.phases))
        up_next = [
            UpNext(
                ticket=f.tickets[fx.id],
                phase=f.phase_refs[fx.phase_id],  # type: ignore[index]
                after=[format_ticket_key(i) for i in sorted(fx.open_needs)],
            )
            for fx in waiting[:UP_NEXT_MAX]
        ]

    snap = await wip_service.snapshot(db)
    wip = wip_service.person_wip(snap, me)
    return SuggestView(
        cycle_key=f.cycle_key,
        in_progress=in_progress,
        wip=wip,
        advice=_advice(in_progress, wip, scored),
        suggestions=scored,
        up_next=up_next,
        available_total=len(avail),
        history_tickets=len(history),
        top_areas=_top(profile.tickets),
        top_labels=_top(profile.label_tickets),
    )
