"""The roadmap (Phase 5.2, RMAP-01, RMAP-03): phases, their dependencies, the 999.x backlog and
the read model every surface shows.

This module owns every roadmap rule; REST, MCP, the CLI and the importer call it, so they share
one read model (like `team_query_service`) and one set of checks. Number and title rules come
from the pure `core/phase_nums.py`.

Rules (same as `docs_service`):
- reads are for any active user; writes are lead-only, with `require_lead(actor)` as the first
  statement, before any parse or lookup (ADR 0010), so a member never learns more than
  "forbidden";
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`;
- "blocks" is the inverse of `phase_links`, computed here on every read, never stored (D-04);
- phase progress is computed on read from the tickets in the phase (D-06).

Views are built from one load of all phases, one load of all links and one GROUP BY over the
tickets: the table is small (tens of rows), so it is loaded whole and sorted in Python with
`num_key`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..core.phase_nums import is_backlog, normalise_num, num_key, parse_title
from ..models import Phase, PhaseLink, Ticket, User
from .authz import Actor, require_lead

OPEN_STATUSES = ("TODO", "IN_PROGRESS")


def _now() -> datetime:
    return datetime.now(UTC)


# ── Views (the schemas' converters turn these into REST / MCP shapes) ─────────


@dataclass(frozen=True)
class LinkView:
    num: str
    title: str
    status: str


@dataclass(frozen=True)
class ProgressView:
    done: int
    total: int
    open_tickets: int
    by_status: dict[str, int]


@dataclass(frozen=True)
class PhaseView:
    id: int
    num: str
    title: str
    theme: str | None
    scope: list[str]
    is_backlog: bool
    area: str
    status: str
    optional: bool
    schedule: str | None
    spec_labels: list[str]
    notes_md: str | None
    depends_on: list[LinkView]
    blocks: list[LinkView]
    ready: bool
    progress: ProgressView
    closed_at: datetime | None
    revision: int
    goal: str
    success_criteria: list[str]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class RoadmapView:
    counts: dict[str, int]
    open: list[PhaseView]
    recently_closed: list[PhaseView]
    backlog: list[PhaseView]


@dataclass(frozen=True)
class PhaseDetailView:
    phase: PhaseView
    tickets: list[Ticket]


@dataclass(frozen=True)
class PhaseRefView:
    id: int
    num: str
    title: str


# ── Reads ─────────────────────────────────────────────────────────────────────


async def find_by_num(db: AsyncSession, num: str) -> Phase | None:
    """The phase with this (already normalised) number, or None."""
    return (await db.execute(select(Phase).where(Phase.num == num))).scalar_one_or_none()


async def phase_index(db: AsyncSession) -> dict[int, PhaseRefView]:
    """id → (num, title) of every phase, in one query, for ticket rows that name their phase."""
    rows = (await db.execute(select(Phase.id, Phase.num, Phase.title))).all()
    return {pid: PhaseRefView(id=pid, num=num, title=title) for pid, num, title in rows}


def _split_title(p: Phase, backlog: bool) -> tuple[str | None, list[str]]:
    """Theme and scope of a stored title. Writes validate the title, so this never fails for a
    row the service wrote; a row that does not parse reads as a free-text title rather than
    making every roadmap read fail."""
    try:
        return parse_title(p.title, backlog=backlog)
    except UnprocessableError:
        return None, []


def _empty_progress() -> ProgressView:
    return ProgressView(done=0, total=0, open_tickets=0, by_status={})


async def _views(db: AsyncSession) -> list[PhaseView]:
    """Every phase as a view, in number order."""
    phases = list((await db.execute(select(Phase))).scalars())
    links = (await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id))).all()
    by_id = {p.id: p for p in phases}
    deps: dict[int, list[Phase]] = {}
    dependants: dict[int, list[Phase]] = {}
    for phase_id, depends_on_id in links:
        if phase_id in by_id and depends_on_id in by_id:
            deps.setdefault(phase_id, []).append(by_id[depends_on_id])
            dependants.setdefault(depends_on_id, []).append(by_id[phase_id])

    def refs(items: list[Phase]) -> list[LinkView]:
        return [
            LinkView(num=x.num, title=x.title, status=x.status)
            for x in sorted(items, key=lambda x: num_key(x.num))
        ]

    views = []
    for p in sorted(phases, key=lambda x: num_key(x.num)):
        backlog = is_backlog(p.num)
        theme, scope = _split_title(p, backlog)
        depends_on = refs(deps.get(p.id, []))
        views.append(
            PhaseView(
                id=p.id,
                num=p.num,
                title=p.title,
                theme=theme,
                scope=scope,
                is_backlog=backlog,
                area=p.area,
                status=p.status,
                optional=p.optional,
                schedule=p.schedule,
                spec_labels=list(p.spec_labels or []),
                notes_md=p.notes_md,
                depends_on=depends_on,
                blocks=refs(dependants.get(p.id, [])),
                ready=all(d.status == "DONE" for d in depends_on),
                progress=_empty_progress(),
                closed_at=p.closed_at,
                revision=p.revision,
                goal=p.goal,
                success_criteria=list(p.success_criteria or []),
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return views


async def overview(db: AsyncSession) -> RoadmapView:
    """The roadmap page (D-10): counts, the open phases, the recently closed ones and the
    backlog."""
    views = await _views(db)
    numbered = [v for v in views if not v.is_backlog]
    backlog = [v for v in views if v.is_backlog]
    counts = {s: sum(1 for v in numbered if v.status == s) for s in ("TODO", "IN_PROGRESS", "DONE")}
    counts["backlog"] = len(backlog)
    return RoadmapView(
        counts=counts,
        open=[v for v in numbered if v.status in OPEN_STATUSES],
        recently_closed=[v for v in numbered if v.status == "DONE"],
        backlog=backlog,
    )


async def list_phases(
    db: AsyncSession, *, view: str = "all", area: str | None = None, q: str | None = None
) -> list[PhaseView]:
    """Phases in number order."""
    return await _views(db)


async def detail(db: AsyncSession, num: object) -> PhaseDetailView:
    """One phase with its tickets (by id). 422 `invalid_phase_num` for a malformed number, 404
    `not_found` for a well-formed one that does not exist."""
    key = normalise_num(num)
    view = next((v for v in await _views(db) if v.num == key), None)
    if view is None:
        raise NotFoundError()
    tickets = list(
        (await db.execute(select(Ticket).where(Ticket.phase_id == view.id).order_by(Ticket.id)))
        .scalars()
        .all()
    )
    return PhaseDetailView(phase=view, tickets=tickets)


# ── Writes (lead only) ────────────────────────────────────────────────────────


async def _resolve_nums(db: AsyncSession, raw_list: object) -> list[Phase]:
    """The phases a `depends_on` list names, each through `normalise_num`, deduplicated in
    order. Numbers that exist nowhere are 422 `unknown_phases` with `nums` in number order."""
    if not isinstance(raw_list, list):
        raise UnprocessableError("invalid_phase_num", "depends_on is a list of phase numbers.")
    nums = list(dict.fromkeys(normalise_num(raw) for raw in raw_list))
    if not nums:
        return []
    found = {
        p.num: p for p in (await db.execute(select(Phase).where(Phase.num.in_(nums)))).scalars()
    }
    missing = sorted((n for n in nums if n not in found), key=num_key)
    if missing:
        raise UnprocessableError(
            "unknown_phases",
            f"No phase has the number {', '.join(missing)}.",
            extra={"nums": missing},
        )
    return [found[n] for n in nums]


async def create_phase(db: AsyncSession, *, actor: Actor, data: dict[str, Any]) -> Phase:
    """A lead adds a phase (D-01, D-08). Order: role, number, title, fields, number taken (409
    `phase_num_taken`), dependencies (422 `unknown_phases`), insert. Only flushes."""
    require_lead(actor)
    num = normalise_num(data.get("num"))
    backlog = is_backlog(num)
    title = data.get("title")
    if not isinstance(title, str):
        raise UnprocessableError("invalid_phase_title", "Write the title as «Theme — a, b, c».")
    title = title.strip()
    parse_title(title, backlog=backlog)
    if await find_by_num(db, num) is not None:
        raise ConflictError("phase_num_taken", "A phase already has this number.")
    depends_on = await _resolve_nums(db, data.get("depends_on") or [])
    now = _now()
    actor_id = actor.id if isinstance(actor, User) else None
    phase = Phase(
        num=num,
        title=title,
        area=data.get("area"),
        goal=data.get("goal") or "",
        success_criteria=list(data.get("success_criteria") or []),
        status=data.get("status") or "TODO",
        spec_labels=list(data.get("spec_labels") or []),
        schedule=data.get("schedule"),
        optional=bool(data.get("optional", False)),
        notes_md=data.get("notes_md"),
        revision=1,
        created_at=now,
        updated_at=now,
        created_by=actor_id,
        updated_by=actor_id,
    )
    db.add(phase)
    await db.flush()
    for dep in depends_on:
        db.add(PhaseLink(phase_id=phase.id, depends_on_id=dep.id))
    await db.flush()
    return phase
