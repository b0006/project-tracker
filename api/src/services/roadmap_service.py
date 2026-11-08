"""The roadmap (Phase 5.2, RMAP-01, RMAP-03): phases, their dependencies, the 999.x backlog and
the read model every surface shows.

This module owns every roadmap rule; REST, MCP, the CLI and the importer call it, so they share
one read model (as the team views do) and one set of checks. Number and title rules come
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

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.enums import AREAS, STATUSES
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..core.phase_nums import (
    MAX_CRITERIA,
    MAX_CRITERION,
    MAX_GOAL,
    MAX_NOTES,
    MAX_SCHEDULE,
    MAX_SPEC_LABELS,
    MAX_TITLE,
    PHASE_STATUSES,
    SPEC_LABEL_RE,
    is_backlog,
    normalise_num,
    num_key,
    parse_title,
)
from ..models import Phase, PhaseLink, Ticket, User
from .authz import Actor, require_lead

OPEN_STATUSES = ("TODO", "IN_PROGRESS")
RECENTLY_CLOSED = 8
LIST_VIEWS = ("open", "done", "backlog", "all")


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


async def _progress_by_phase(db: AsyncSession) -> dict[int, ProgressView]:
    """Ticket progress of every phase that holds tickets, in one GROUP BY (D-06). `done` is
    DONE; `total` is every status except WONTFIX (dropped work is not work left), as the cycle
    progress counts; `open_tickets` is every status except DONE and WONTFIX. The rule is copied
    from the cycle progress on purpose: the roadmap read model stays its own."""
    rows = (
        await db.execute(
            select(Ticket.phase_id, Ticket.status, func.count())
            .where(Ticket.phase_id.is_not(None))
            .group_by(Ticket.phase_id, Ticket.status)
        )
    ).all()
    counts: dict[int, dict[str, int]] = {}
    for phase_id, status, n in rows:
        counts.setdefault(phase_id, {})[status] = n
    order = {s: i for i, s in enumerate(STATUSES)}
    out = {}
    for phase_id, by_status in counts.items():
        by_status = dict(sorted(by_status.items(), key=lambda kv: order.get(kv[0], len(order))))
        out[phase_id] = ProgressView(
            done=by_status.get("DONE", 0),
            total=sum(n for s, n in by_status.items() if s != "WONTFIX"),
            open_tickets=sum(n for s, n in by_status.items() if s not in ("DONE", "WONTFIX")),
            by_status=by_status,
        )
    return out


async def _views(db: AsyncSession) -> list[PhaseView]:
    """Every phase as a view, in number order."""
    phases = list((await db.execute(select(Phase))).scalars())
    links = (await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id))).all()
    progress = await _progress_by_phase(db)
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
                progress=progress.get(p.id) or _empty_progress(),
                closed_at=p.closed_at,
                revision=p.revision,
                goal=p.goal,
                success_criteria=list(p.success_criteria or []),
                created_at=p.created_at,
                updated_at=p.updated_at,
            )
        )
    return views


def _recently_closed(done: list[PhaseView]) -> list[PhaseView]:
    """The newest closes first (then by number); a DONE phase without `closed_at` is oldest."""
    floor = datetime.min.replace(tzinfo=UTC)
    by_number = sorted(done, key=lambda v: num_key(v.num))
    return sorted(by_number, key=lambda v: v.closed_at or floor, reverse=True)[:RECENTLY_CLOSED]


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
        recently_closed=_recently_closed([v for v in numbered if v.status == "DONE"]),
        backlog=backlog,
    )


async def list_phases(
    db: AsyncSession, *, view: str = "all", area: str | None = None, q: str | None = None
) -> list[PhaseView]:
    """Phases in number order (D-09). `view`: open (numbered TODO and IN_PROGRESS), done,
    backlog (999.x) or all; `area` one ticket area; `q` matches the number or the title, any
    case. An unknown view is 422 `invalid_input`."""
    if view not in LIST_VIEWS:
        raise UnprocessableError("invalid_input", "view is open, done, backlog or all.")
    views = await _views(db)
    if view == "open":
        views = [v for v in views if not v.is_backlog and v.status in OPEN_STATUSES]
    elif view == "done":
        views = [v for v in views if v.status == "DONE"]
    elif view == "backlog":
        views = [v for v in views if v.is_backlog]
    if area:
        views = [v for v in views if v.area == area]
    needle = (q or "").strip().casefold()
    if needle:
        views = [v for v in views if needle in v.num.casefold() or needle in v.title.casefold()]
    return views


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


def _invalid(field: str, detail: str) -> UnprocessableError:
    return UnprocessableError("invalid_phase", detail, extra={"field": field})


def _text(fields: dict[str, Any], name: str, limit: int, *, optional: bool) -> str | None:
    value = fields[name]
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise _invalid(name, f"{name} is text.")
    if len(value) > limit:
        raise _invalid(name, f"{name} is at most {limit} characters.")
    return value


def _validate_fields(fields: dict[str, Any], *, backlog: bool) -> dict[str, Any]:
    """Check and normalise the phase fields present in `fields` (all of them on create, the
    changed ones on update), for a backlog (999.x) phase or a numbered one. Returns the values to
    store. Codes: `invalid_phase_title` for the title; `invalid_phase` with `field` naming the
    field for goal, success criteria, schedule, notes, area, status (a backlog phase is always
    TODO) and optional; `invalid_spec_labels` for the spec labels."""
    out: dict[str, Any] = {}
    if "title" in fields:
        title = fields["title"]
        if not isinstance(title, str) or len(title.strip()) > MAX_TITLE:
            raise UnprocessableError(
                "invalid_phase_title",
                f"Write the title as «Theme — a, b, c», at most {MAX_TITLE} characters.",
            )
        title = title.strip()
        parse_title(title, backlog=backlog)
        out["title"] = title
    if "goal" in fields:
        out["goal"] = (_text(fields, "goal", MAX_GOAL, optional=True) or "").strip()
    if "success_criteria" in fields:
        raw = fields["success_criteria"]
        if raw is None:
            raw = []
        if not isinstance(raw, list) or not all(isinstance(c, str) for c in raw):
            raise _invalid("success_criteria", "success_criteria is a list of text items.")
        criteria = [c.strip() for c in raw if c.strip()]
        if len(criteria) > MAX_CRITERIA or any(len(c) > MAX_CRITERION for c in criteria):
            raise _invalid(
                "success_criteria",
                f"At most {MAX_CRITERIA} success criteria of at most {MAX_CRITERION} characters.",
            )
        out["success_criteria"] = criteria
    if "schedule" in fields:
        schedule = _text(fields, "schedule", MAX_SCHEDULE, optional=True)
        out["schedule"] = (schedule or "").strip() or None
    if "notes_md" in fields:
        notes = _text(fields, "notes_md", MAX_NOTES, optional=True)
        out["notes_md"] = notes if notes and notes.strip() else None
    if "area" in fields:
        if fields["area"] not in AREAS:
            raise _invalid("area", f"area is one of {', '.join(AREAS)}.")
        out["area"] = fields["area"]
    if "status" in fields:
        status = fields["status"]
        if status not in PHASE_STATUSES:
            raise _invalid("status", "status is TODO, IN_PROGRESS or DONE.")
        if backlog and status != "TODO":
            raise _invalid("status", "A backlog (999.x) phase is always TODO.")
        out["status"] = status
    if "optional" in fields:
        if not isinstance(fields["optional"], bool):
            raise _invalid("optional", "optional is true or false.")
        out["optional"] = fields["optional"]
    if "spec_labels" in fields:
        raw = fields["spec_labels"]
        if raw is None:
            raw = []
        labels = list(dict.fromkeys(raw)) if isinstance(raw, list) else None
        if (
            labels is None
            or len(labels) > MAX_SPEC_LABELS
            or not all(isinstance(x, str) and SPEC_LABEL_RE.fullmatch(x) for x in labels)
        ):
            raise UnprocessableError(
                "invalid_spec_labels",
                f"Spec labels look like spec:login, up to {MAX_SPEC_LABELS} per phase.",
            )
        out["spec_labels"] = labels
    return out


_CREATE_DEFAULTS: dict[str, Any] = {
    "status": "TODO",
    "goal": "",
    "success_criteria": [],
    "spec_labels": [],
    "schedule": None,
    "optional": False,
    "notes_md": None,
}
_FIELDS = ("title", "area", *_CREATE_DEFAULTS)


async def create_phase(db: AsyncSession, *, actor: Actor, data: dict[str, Any]) -> Phase:
    """A lead adds a phase (D-01, D-08). Order: role (403), number (422 `invalid_phase_num`),
    title and fields (422), number taken (409 `phase_num_taken`), dependencies (422
    `unknown_phases`, body field `nums`), insert. Created DONE sets `closed_at`. Only flushes."""
    require_lead(actor)
    num = normalise_num(data.get("num"))
    fields = {**_CREATE_DEFAULTS, **{k: data.get(k) for k in _FIELDS if k in data}}
    fields.setdefault("title", None)
    fields.setdefault("area", None)
    clean = _validate_fields(fields, backlog=is_backlog(num))
    if await find_by_num(db, num) is not None:
        raise ConflictError("phase_num_taken", "A phase already has this number.")
    depends_on = await _resolve_nums(db, data.get("depends_on") or [])
    now = _now()
    actor_id = actor.id if isinstance(actor, User) else None
    phase = Phase(
        num=num,
        **clean,
        closed_at=now if clean["status"] == "DONE" else None,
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


_EDIT_FIELDS = ("title", "area", *_CREATE_DEFAULTS)


async def _get_by_num(db: AsyncSession, num: object) -> Phase:
    """The phase with this number: 422 `invalid_phase_num` when malformed, 404 `not_found`."""
    phase = await find_by_num(db, normalise_num(num))
    if phase is None:
        raise NotFoundError()
    return phase


def _check_revision(phase: Phase, revision: object) -> None:
    if revision is None:
        raise UnprocessableError("revision_required", "Send the revision you loaded.")
    if revision != phase.revision:
        raise ConflictError(
            "stale_phase",
            "Someone else changed this phase. Reload it.",
            extra={"revision": phase.revision},
        )


def _find_cycle(edges: dict[int, list[int]], start: int) -> list[int] | None:
    """A path start → … → start along `edges` (phase id → the ids it depends on), or None. An
    iterative DFS with a visited set, so it ends on any graph (T-05.2-09); each adjacency list is
    walked in the order given, so the path found is deterministic."""
    visited = {start}
    path = [start]
    stack = [iter(edges.get(start, ()))]
    while stack:
        nxt = next(stack[-1], None)
        if nxt is None:
            stack.pop()
            path.pop()
            continue
        if nxt == start:
            return [*path, start]
        if nxt in visited:
            continue
        visited.add(nxt)
        path.append(nxt)
        stack.append(iter(edges.get(nxt, ())))
    return None


def _cycle_error(path: list[str]) -> UnprocessableError:
    return UnprocessableError(
        "phase_cycle",
        f"That makes phases wait on each other in a loop: {' → '.join(path)}.",
        extra={"path": path},
    )


async def _check_links(db: AsyncSession, phase: Phase, new_num: str, deps: list[Phase]) -> None:
    """Refuse a dependency list that would make a loop (D-04): the phase itself is `phase_cycle`
    with `path` [n, n]; otherwise every stored edge, with this phase's own edges replaced by the
    new list, is searched from this phase. The stored graph is acyclic, so a loop can only run
    through the edited phase. `path` lists numbers in dependency order, this phase under its new
    number."""
    if any(d.id == phase.id for d in deps):
        raise _cycle_error([new_num, new_num])
    nums: dict[int, str] = dict((await db.execute(select(Phase.id, Phase.num))).all())
    nums[phase.id] = new_num
    edges: dict[int, list[int]] = {}
    for phase_id, depends_on_id in (
        await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id))
    ).all():
        if phase_id != phase.id and phase_id in nums and depends_on_id in nums:
            edges.setdefault(phase_id, []).append(depends_on_id)
    edges[phase.id] = [d.id for d in deps]
    for targets in edges.values():
        targets.sort(key=lambda i: num_key(nums[i]))
    path = _find_cycle(edges, phase.id)
    if path is not None:
        raise _cycle_error([nums[i] for i in path])


async def _dependency_ids(db: AsyncSession, phase_id: int) -> set[int]:
    rows = await db.execute(select(PhaseLink.depends_on_id).where(PhaseLink.phase_id == phase_id))
    return set(rows.scalars())


# Order: role (403), number (422 `invalid_phase_num`, 404 `not_found`), revision (422
# `revision_required`, 409 `stale_phase` with the current `revision`), the new number (422
# `invalid_phase_num`), fields (422, as on create; a renumber re-checks the title and status, since
# their rules depend on the number), number taken (409 `phase_num_taken`), dependencies (422
# `unknown_phases`, `phase_cycle`). Everything is validated and normalised first, then compared
# with the stored values: a patch that changes nothing writes nothing and keeps the revision.
# Status entering DONE sets `closed_at`, leaving it clears it (D-06: the API never refuses DONE
# over open tickets, the UI confirms first). A renumber keeps the id, so tickets and links follow
# (D-03); `depends_on` replaces this phase's own edges only, so `blocks` stays the inverse.
async def update_phase(db: AsyncSession, *, actor: Actor, num: object, patch: dict) -> Phase:
    """A lead edits a phase with the `revision` they loaded (D-08, D-09). Only flushes."""
    require_lead(actor)
    phase = await _get_by_num(db, num)
    _check_revision(phase, patch.get("revision"))
    new_num = normalise_num(patch["num"]) if "num" in patch else phase.num
    renumber = new_num != phase.num
    fields = {k: patch[k] for k in _EDIT_FIELDS if k in patch}
    if renumber:
        fields.setdefault("title", phase.title)
        fields.setdefault("status", phase.status)
    clean = _validate_fields(fields, backlog=is_backlog(new_num))
    if renumber and await find_by_num(db, new_num) is not None:
        raise ConflictError("phase_num_taken", "Another phase already has this number.")
    new_deps: set[int] | None = None
    if "depends_on" in patch:
        deps = await _resolve_nums(db, patch["depends_on"] or [])
        await _check_links(db, phase, new_num, deps)
        new_deps = {d.id for d in deps}
        if new_deps == await _dependency_ids(db, phase.id):
            new_deps = None
    changed = {k: v for k, v in clean.items() if getattr(phase, k) != v}
    if not changed and not renumber and new_deps is None:
        return phase
    now = _now()
    if "status" in changed:
        if changed["status"] == "DONE":
            phase.closed_at = now
        elif phase.status == "DONE":
            phase.closed_at = None
    for key, value in changed.items():
        setattr(phase, key, value)
    if renumber:
        phase.num = new_num
    if new_deps is not None:
        await db.execute(delete(PhaseLink).where(PhaseLink.phase_id == phase.id))
        for dep_id in sorted(new_deps):
            db.add(PhaseLink(phase_id=phase.id, depends_on_id=dep_id))
    phase.revision += 1
    phase.updated_at = now
    phase.updated_by = actor.id if isinstance(actor, User) else None
    await db.flush()
    return phase


# Order: role (403), number (422 `invalid_phase_num`, 404 `not_found`), tickets (409
# `phase_has_tickets` with `count`, any status: a ticket never loses its phase), delete. The links
# in both directions go with the phase: the FKs cascade, and they are deleted explicitly too so the
# result never depends on the connection's `foreign_keys` setting. No soft archive (D-08).
async def delete_phase(db: AsyncSession, *, actor: Actor, num: object) -> None:
    """A lead deletes a phase no ticket references (D-08). Only flushes."""
    require_lead(actor)
    phase = await _get_by_num(db, num)
    count = (
        await db.execute(
            select(func.count()).select_from(Ticket).where(Ticket.phase_id == phase.id)
        )
    ).scalar_one()
    if count:
        raise ConflictError(
            "phase_has_tickets",
            f"This phase still has tickets ({count}). Move them to another phase first.",
            extra={"count": count},
        )
    await db.execute(
        delete(PhaseLink).where(
            or_(PhaseLink.phase_id == phase.id, PhaseLink.depends_on_id == phase.id)
        )
    )
    await db.delete(phase)
    await db.flush()
