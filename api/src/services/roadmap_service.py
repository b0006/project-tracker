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

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import phase_track
from ..core.config import settings
from ..core.dep_graph import find_cycle
from ..core.enums import AREAS, PRIORITIES, STATUSES, TYPES
from ..core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
)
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
from ..core.ticket_keys import format_ticket_key
from ..models import Phase, PhaseImport, PhaseLink, Ticket, TicketImport, User
from ..schemas.roadmap_import import (
    ImportLinkRow,
    ImportLinkSkip,
    ImportPhaseCounts,
    ImportPhaseRow,
    ImportReport,
    ImportTicketCounts,
    ImportTicketRow,
    KeyRange,
    RoadmapFile,
)
from . import ticket_service
from .authz import Actor, is_lead, require_lead

OPEN_STATUSES = ("TODO", "IN_PROGRESS")
RECENTLY_CLOSED = 8
LIST_VIEWS = ("open", "done", "backlog", "all")


def _now() -> datetime:
    return datetime.now(UTC)


def team_today(now: datetime | None = None) -> date:
    """Today's `TEAM_TZ` day: the day the on-track rule measures against (team logic never
    reads a person's zone)."""
    return (now or _now()).astimezone(ZoneInfo(settings.TEAM_TZ)).date()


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
    start_date: date | None
    due_date: date | None
    track: phase_track.PhaseTrack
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
class ProjectTicketsView:
    total: int
    done: int
    in_progress: int
    remaining: int
    wontfix: int
    by_status: dict[str, int]


@dataclass(frozen=True)
class RoadmapView:
    counts: dict[str, int]
    open: list[PhaseView]
    recently_closed: list[PhaseView]
    backlog: list[PhaseView]
    # The overall on-track line over the numbered phases (ADR 0031).
    track: phase_track.OverallTrack
    # Every ticket of the project, in any phase or none, by group (the project progress bar).
    tickets: ProjectTicketsView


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


# The project progress bar's "in progress" group: work someone has started and not finished.
IN_PROGRESS_STATUSES = ("IN_PROGRESS", "IN_REVIEW")


async def _project_tickets(db: AsyncSession) -> ProjectTicketsView:
    """Every ticket of the project, whatever its phase (or none), in one GROUP BY. `total` is
    every status but WONTFIX, as the phase progress counts; `done` is DONE; `in_progress` is
    IN_PROGRESS and IN_REVIEW; `remaining` is the rest of `total` (IDEA, BACKLOG, TODO,
    BLOCKED). `wontfix` is reported apart; `by_status` holds every status present, in
    workflow order."""
    rows = (await db.execute(select(Ticket.status, func.count()).group_by(Ticket.status))).all()
    order = {s: i for i, s in enumerate(STATUSES)}
    by_status = dict(sorted(((s, n) for s, n in rows), key=lambda kv: order.get(kv[0], len(order))))
    total = sum(n for s, n in by_status.items() if s != "WONTFIX")
    done = by_status.get("DONE", 0)
    in_progress = sum(by_status.get(s, 0) for s in IN_PROGRESS_STATUSES)
    return ProjectTicketsView(
        total=total,
        done=done,
        in_progress=in_progress,
        remaining=total - done - in_progress,
        wontfix=by_status.get("WONTFIX", 0),
        by_status=by_status,
    )


async def _views(db: AsyncSession, *, today: date | None = None) -> list[PhaseView]:
    """Every phase as a view, in number order. `track` is the on-track signal against `today`
    (the `TEAM_TZ` day by default), computed on read by `core/phase_track`."""
    today = today or team_today()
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
        phase_progress = progress.get(p.id) or _empty_progress()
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
                start_date=p.start_date,
                due_date=p.due_date,
                track=phase_track.phase_track(
                    status=p.status,
                    start=p.start_date,
                    due=p.due_date,
                    done=phase_progress.done,
                    total=phase_progress.total,
                    today=today,
                ),
                spec_labels=list(p.spec_labels or []),
                notes_md=p.notes_md,
                depends_on=depends_on,
                blocks=refs(dependants.get(p.id, [])),
                ready=all(d.status == "DONE" for d in depends_on),
                progress=phase_progress,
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


async def overview(db: AsyncSession, *, today: date | None = None) -> RoadmapView:
    """The roadmap page (D-10): counts, the open phases, the recently closed ones, the backlog
    and the overall on-track line over the numbered phases (the backlog has no plan)."""
    today = today or team_today()
    views = await _views(db, today=today)
    numbered = [v for v in views if not v.is_backlog]
    backlog = [v for v in views if v.is_backlog]
    counts = {s: sum(1 for v in numbered if v.status == s) for s in ("TODO", "IN_PROGRESS", "DONE")}
    counts["backlog"] = len(backlog)
    return RoadmapView(
        counts=counts,
        open=[v for v in numbered if v.status in OPEN_STATUSES],
        recently_closed=_recently_closed([v for v in numbered if v.status == "DONE"]),
        backlog=backlog,
        track=phase_track.overall_track(
            (
                phase_track.TrackInput(
                    status=v.status,
                    start=v.start_date,
                    due=v.due_date,
                    done=v.progress.done,
                    total=v.progress.total,
                )
                for v in numbered
            ),
            today=today,
        ),
        tickets=await _project_tickets(db),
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


_DATE_FIELDS = ("start_date", "due_date")


def _check_window(start: date | None, due: date | None, *, field: str = "due_date") -> None:
    """The window rule (`phase_track.check_window`) as 422 `invalid_phase` with `field`."""
    try:
        phase_track.check_window(start, due, field=field)
    except phase_track.PhaseDateError as e:
        raise _invalid(e.field, e.detail) from None


def _validate_fields(fields: dict[str, Any], *, backlog: bool) -> dict[str, Any]:
    """Check and normalise the phase fields present in `fields` (all of them on create, the
    changed ones on update), for a backlog (999.x) phase or a numbered one. Returns the values to
    store. Codes: `invalid_phase_title` for the title; `invalid_phase` with `field` naming the
    field for goal, success criteria, schedule, the dates (each one alone: the window rule is
    `_check_window`, which needs both), notes, area, status (a backlog phase is always TODO) and
    optional; `invalid_spec_labels` for the spec labels."""
    out: dict[str, Any] = {}
    if "title" in fields:
        title = fields["title"]
        if not isinstance(title, str) or len(title.strip()) > MAX_TITLE:
            raise UnprocessableError(
                "invalid_phase_title",
                f"Write the title as «Theme — a, b, c», at most {MAX_TITLE} characters.",
            )
        title = title.strip()
        if not title:  # a backlog title is free text, but never blank (its parse checks nothing)
            raise UnprocessableError("invalid_phase_title", "A phase needs a title.")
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
    for name in _DATE_FIELDS:
        if name in fields:
            try:
                out[name] = phase_track.parse_date(fields[name], name)
            except phase_track.PhaseDateError as e:
                raise _invalid(e.field, e.detail) from None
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
    "start_date": None,
    "due_date": None,
    "optional": False,
    "notes_md": None,
}
_FIELDS = ("title", "area", *_CREATE_DEFAULTS)


async def create_phase(db: AsyncSession, *, actor: Actor, data: dict[str, Any]) -> Phase:
    """A lead adds a phase (D-01, D-08). Order: role (403), number (422 `invalid_phase_num`),
    title and fields (422; the dates are both set or both null, `start_date` not after
    `due_date`), number taken (409 `phase_num_taken`), dependencies (422
    `unknown_phases`, body field `nums`), insert. Created DONE sets `closed_at`. Only flushes."""
    require_lead(actor)
    num = normalise_num(data.get("num"))
    fields = {**_CREATE_DEFAULTS, **{k: data.get(k) for k in _FIELDS if k in data}}
    fields.setdefault("title", None)
    fields.setdefault("area", None)
    clean = _validate_fields(fields, backlog=is_backlog(num))
    _check_window(clean["start_date"], clean["due_date"])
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
    path = find_cycle(edges, phase.id)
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
    if "start_date" in clean or "due_date" in clean:
        # The window is checked on the result: a date left out keeps its stored value, so one
        # date alone moves an existing window, and a first window or a clear sends both.
        _check_window(
            clean.get("start_date", phase.start_date),
            clean.get("due_date", phase.due_date),
            field="due_date" if "due_date" in clean else "start_date",
        )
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
# in both directions go with the phase: the FKs cascade, and they are deleted explicitly too, so
# the links never depend on the connection's `foreign_keys` setting. The importer's record of the
# phase (`phase_imports.phase_id`) is cleared only by its ON DELETE SET NULL, which needs
# `foreign_keys=ON` (every app engine sets it, `core/db.py`); phase ids are AUTOINCREMENT and
# never reused, so even a stale record could not come to name another phase. No soft archive
# (D-08).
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


# ── The roadmap importer (RMAP-05, D-15..D-18a) ───────────────────────────────

IMPORT_SOURCE = "slack-analog-roadmap"
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
# The cap as every 413 names it (both importers, both REST adapters and the CLI): "2 MB (2,097,152
# bytes)", built from the number so the wording never drifts from the real cap.
DOCUMENT_CAP_TEXT = f"{MAX_DOCUMENT_BYTES // (1024 * 1024)} MB ({MAX_DOCUMENT_BYTES:,} bytes)"
MAX_IMPORT_ERRORS = 50
# WR-05: the whole apply holds the SQLite write lock, which other requests wait on for at most
# `busy_timeout` (5 s): 500 tickets keep it well inside that (the real file has 118). The file
# model (`schemas/roadmap_import.py`) caps the phases and backlog items, 100 each.
MAX_IMPORT_TICKETS = 500
MOSCOW_LABELS = ("must", "should", "could")
SPLIT_LABEL = "split"
# D-18: the tickets of phases whose number starts with 1-5 are TODO, every other one BACKLOG.
TODO_PHASES = range(1, 6)

# One Title-case Cyrillic word, a single capital letter included: the file's DoD texts all start
# with the preposition «К» («К пт W3 …»), and «Пользователь» or «Кто-то» match too.  # noqa: RUF003
_CYR_TITLECASE = re.compile(
    "[\u0410-\u042f\u0401][\u0430-\u044f\u0451]*(?:-[\u0430-\u044f\u0451]+)*"
)
_FIRST_WORD = re.compile(r"(\S+)(.*)", re.S)
_SENTENCE_END = (".", "!", "?", "…")
_WORD_TRAIL = ".,;:!?…"  # punctuation a first word may carry («Работает?»)
# A key of the document may be echoed in an error path only when it is a plain identifier.
_SAFE_KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
# The 422 `invalid_roadmap_file` detail; the REST adapter uses it for a body that is not JSON.
INVALID_FILE_DETAIL = "This file doesn't match the roadmap format."
_PHASE_COMPARE = (
    "title",
    "area",
    "status",
    "goal",
    "success_criteria",
    "schedule",
    "optional",
    "spec_labels",
    "notes_md",
)
# The file's name for a phase field, for error paths.
_FILE_FIELD = {"schedule": "weeks", "notes_md": "why_deferred"}


def dod_sentence(dod: str) -> str:
    """The ticket body of an imported ticket (D-18): «Готово, когда » + the DoD, with its first
    letter lower-cased only when the first word is a Title-case Cyrillic word (see
    `_CYR_TITLECASE`; trailing punctuation does not count). Everything else keeps its case: all-caps acronyms (CI), anything with a
    digit (2FA, W1), Latin words (Docker) and anything that starts with a backtick, a quote or «.
    The text is kept as written (only the ends are stripped; inner whitespace is untouched, so
    code spans survive); a period is added unless it already ends with . ! ? or …"""
    m = _FIRST_WORD.fullmatch(dod.strip())
    first, rest = (m.group(1), m.group(2)) if m else ("", "")
    if _CYR_TITLECASE.fullmatch(first.rstrip(_WORD_TRAIL)):
        first = first[0].lower() + first[1:]
    out = f"Готово, когда {first}{rest}"
    return out if out.endswith(_SENTENCE_END) else out + "."


def source_key(num: str, title: str) -> str:
    """The idempotency key of an imported ticket (D-17): the phase number in the file, a colon
    and the title with its whitespace collapsed, casefolded."""
    return f"{num}:{' '.join(title.split()).casefold()}"


def _error_path(loc: tuple | list) -> str:
    """`("phases", 3, "area")` → `phases[3].area`. A key that is not a plain identifier is
    shown as `?`, so no document text reaches the answer (T-05.2-18)."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            name = part if _SAFE_KEY.fullmatch(str(part)) else "?"
            out += f".{name}" if out else name
    return out or "document"


def _invalid_file(errors: list[dict[str, str]]) -> UnprocessableError:
    return UnprocessableError(
        "invalid_roadmap_file", INVALID_FILE_DETAIL, extra={"errors": errors[:MAX_IMPORT_ERRORS]}
    )


@dataclass
class _FilePhase:
    """One phase or backlog item of the file, checked: `num` is None when it is malformed or a
    duplicate; `clean` holds the values to store (only the valid ones)."""

    path: str
    num: str | None
    backlog: bool
    title: str
    clean: dict[str, Any]
    deps: list[str] = field(default_factory=list)
    blocks: set[str] = field(default_factory=set)
    tickets: list[_FileTicket] = field(default_factory=list)


@dataclass
class _FileTicket:
    title: str
    body_md: str
    type: str
    area: str
    priority: str
    status: str
    labels: list[str]
    source_key: str
    tz_refs: list[str]
    extra: dict[str, Any]


def _check_values(
    raw: dict[str, Any], *, backlog: bool, path: str, errors: list[dict[str, str]]
) -> dict[str, Any]:
    """Each phase field through `_validate_fields` on its own, so every bad field is listed."""
    clean: dict[str, Any] = {}
    for name, value in raw.items():
        try:
            clean.update(_validate_fields({name: value}, backlog=backlog))
        except UnprocessableError as e:
            errors.append({"path": f"{path}.{_FILE_FIELD.get(name, name)}", "message": e.detail})
    return clean


def _check_num(raw: str, path: str, errors: list[dict[str, str]]) -> str | None:
    try:
        return normalise_num(raw)
    except UnprocessableError as e:
        errors.append({"path": path, "message": e.detail})
        return None


def _check_ticket(
    ft: Any, *, num: str | None, path: str, errors: list[dict[str, str]]
) -> _FileTicket | None:
    """One file ticket against the tracker's enums and label rule (D-16, D-18): labels are
    `spec:*` plus at most one MoSCoW tier and `split`; the tier and `split` go to the import
    row's `extra`, the ticket gets its spec labels and `size:S|M|L`."""
    before = len(errors)
    for name, allowed in (("type", TYPES), ("area", AREAS), ("priority", PRIORITIES)):
        if getattr(ft, name) not in allowed:
            errors.append(
                {"path": f"{path}.{name}", "message": f"{name} is one of {', '.join(allowed)}."}
            )
    if not ft.title.strip():
        errors.append({"path": f"{path}.title", "message": "The title is empty."})
    if not ft.dod.strip():
        errors.append({"path": f"{path}.dod", "message": "The definition of done is empty."})
    spec: list[str] = []
    tiers: list[str] = []
    split = False
    for k, label in enumerate(ft.labels):
        if label.startswith("spec:"):
            if SPEC_LABEL_RE.fullmatch(label):
                spec.append(label)
            else:
                errors.append(
                    {"path": f"{path}.labels[{k}]", "message": "Spec labels look like spec:login."}
                )
        elif label in MOSCOW_LABELS:
            tiers.append(label)
        elif label == SPLIT_LABEL:
            split = True
        else:
            errors.append(
                {
                    "path": f"{path}.labels[{k}]",
                    "message": "A label is spec:…, must, should, could or split.",
                }
            )
    if len(set(tiers)) > 1:
        errors.append(
            {
                "path": f"{path}.labels",
                "message": "A ticket has at most one of must, should, could.",
            }
        )
    labels = [*dict.fromkeys(spec), f"size:{ft.size}"]
    if len(labels) > ticket_service.LABELS_MAX:
        errors.append(
            {
                "path": f"{path}.labels",
                "message": f"A ticket can have at most {ticket_service.LABELS_MAX} labels.",
            }
        )
    if num is None or len(errors) > before:
        return None
    return _FileTicket(
        title=ft.title.strip(),
        body_md=dod_sentence(ft.dod),
        type=ft.type,
        area=ft.area,
        priority=ft.priority,
        status="TODO" if num_key(num)[0] in TODO_PHASES else "BACKLOG",
        labels=labels,
        source_key=source_key(num, ft.title),
        tz_refs=list(ft.tz_refs),
        extra={
            "moscow": tiers[0] if tiers else None,
            "split": split,
            "suggested_owner": ft.owner,
            "size": ft.size,
        },
    )


async def _check_file(db: AsyncSession, parsed: RoadmapFile) -> tuple[list[_FilePhase], list[dict]]:
    """The semantic checks of D-16 over a document that matched `RoadmapFile`: enums, numbers
    (numbered phases outside 999.x, backlog items inside it, no duplicates), the title rule and
    every other phase field rule, spec labels, ticket caps and duplicate titles, dependencies
    that resolve in the file or the tracker, and no dependency loop among the file's own edges
    (in the file's numbers: such a file is malformed). Stored edges are not searched here: the
    file's numbers need not name the same phases as the tracker's (a phase matches by its
    `phase_imports` row), so `import_roadmap` checks the edges it would add against the stored
    ones by phase id instead. Returns the checked entries and the problems, in document order."""
    errors: list[dict[str, str]] = []
    entries: list[_FilePhase] = []
    seen: set[str] = set()

    def number(raw: str, path: str, *, backlog: bool) -> str | None:
        num = _check_num(raw, f"{path}.num", errors)
        if num is None:
            return None
        if is_backlog(num) != backlog:
            errors.append(
                {
                    "path": f"{path}.num",
                    "message": "A backlog item is numbered 999.x."
                    if backlog
                    else "A numbered phase can't be 999.x; list it under backlog.",
                }
            )
            return None
        if num in seen:
            errors.append({"path": f"{path}.num", "message": f"Phase {num} appears twice."})
            return None
        seen.add(num)
        return num

    total_tickets = 0
    for i, fp in enumerate(parsed.phases):
        path = f"phases[{i}]"
        num = number(fp.num, path, backlog=False)
        clean = _check_values(
            {
                "title": fp.title,
                "area": fp.area,
                "status": fp.status,
                "goal": fp.goal,
                "success_criteria": fp.success_criteria,
                "schedule": fp.weeks,
                "start_date": fp.start_date,
                "due_date": fp.due_date,
                "optional": fp.optional,
                "spec_labels": fp.spec_labels,
                "notes_md": None,
            },
            backlog=False,
            path=path,
            errors=errors,
        )
        if "start_date" in clean and "due_date" in clean:
            try:
                phase_track.check_window(clean["start_date"], clean["due_date"])
            except phase_track.PhaseDateError as e:
                errors.append({"path": f"{path}.{e.field}", "message": e.detail})
        entry = _FilePhase(path=path, num=num, backlog=False, title=fp.title, clean=clean)
        keys: set[str] = set()
        for j, ft in enumerate(fp.tickets):
            total_tickets += 1
            tpath = f"{path}.tickets[{j}]"
            ticket = _check_ticket(ft, num=num, path=tpath, errors=errors)
            if ticket is None:
                continue
            if ticket.source_key in keys:
                errors.append(
                    {"path": f"{tpath}.title", "message": "Another ticket in this phase has it."}
                )
                continue
            keys.add(ticket.source_key)
            entry.tickets.append(ticket)
        entries.append(entry)
    if total_tickets > MAX_IMPORT_TICKETS:
        errors.append(
            {"path": "phases", "message": f"At most {MAX_IMPORT_TICKETS} tickets in one file."}
        )

    for i, fb in enumerate(parsed.backlog):
        path = f"backlog[{i}]"
        num = number(fb.num, path, backlog=True)
        clean = _check_values(
            {"title": fb.title, "area": fb.area, "notes_md": fb.why_deferred},
            backlog=True,
            path=path,
            errors=errors,
        )
        clean.update(status="TODO", goal="", success_criteria=[], schedule=None, optional=False)
        clean.update(start_date=None, due_date=None)
        clean["spec_labels"] = []
        entries.append(_FilePhase(path=path, num=num, backlog=True, title=fb.title, clean=clean))

    stored = dict((await db.execute(select(Phase.id, Phase.num))).all())
    known = seen | set(stored.values())
    for entry, fp in zip(entries, parsed.phases, strict=False):
        for j, raw in enumerate(fp.depends_on):
            dpath = f"{entry.path}.depends_on[{j}]"
            dep = _check_num(raw, dpath, errors)
            if dep is None:
                continue
            if dep not in known:
                errors.append(
                    {"path": dpath, "message": f"No phase {dep} in the file or the tracker."}
                )
                continue
            if dep not in entry.deps:
                entry.deps.append(dep)
        for j, raw in enumerate(fp.blocks):
            block = _check_num(raw, f"{entry.path}.blocks[{j}]", errors)
            if block is not None:
                entry.blocks.add(block)

    # Loops among the file's own edges (D-04, D-16); each loop is listed once.
    edges: dict[str, set[str]] = {}
    for entry in entries:
        if entry.num is not None and entry.deps:
            edges.setdefault(entry.num, set()).update(entry.deps)
    adjacency = {n: sorted(targets, key=num_key) for n, targets in edges.items()}
    loops: set[frozenset[str]] = set()
    for entry in entries:
        if entry.num is None or not entry.deps:
            continue
        loop = find_cycle(adjacency, entry.num)
        if loop is not None and frozenset(loop) not in loops:
            loops.add(frozenset(loop))
            errors.append(
                {
                    "path": f"{entry.path}.depends_on",
                    "message": f"Phases wait on each other in a loop: {' → '.join(loop)}.",
                }
            )
    return entries, errors


def _blocks_warnings(entries: list[_FilePhase]) -> list[str]:
    """One line per phase whose `blocks` is not the inverse of the file's `depends_on` (D-04,
    D-16). `blocks` is never stored, so this only tells the lead the file disagrees with itself."""
    dependants: dict[str, set[str]] = {}
    for entry in entries:
        for dep in entry.deps:
            dependants.setdefault(dep, set()).add(entry.num or "")
    warnings = []
    for entry in entries:
        if entry.backlog or entry.num is None:
            continue
        expected = dependants.get(entry.num, set())
        if entry.blocks == expected:
            continue
        parts = []
        extra = sorted(entry.blocks - expected, key=num_key)
        missing = sorted(expected - entry.blocks, key=num_key)
        if extra:
            parts.append(f"blocks lists {', '.join(extra)}, which do not depend on it")
        if missing:
            parts.append(f"{', '.join(missing)} depend on it but are not in blocks")
        warnings.append(
            f"Phase {entry.num}: {'; '.join(parts)}. blocks is worked out from depends_on and "
            "is not stored."
        )
    return warnings


def _reporter_of(actor: Actor, reporter: User | None) -> User:
    user = reporter if reporter is not None else (actor if isinstance(actor, User) else None)
    if user is None or user.is_system or not is_lead(user):
        raise ForbiddenError("forbidden", "Only an active lead can import a roadmap.")
    return user


# Order: role (403), the reporter (403: an active lead, never the system user), size (413
# `payload_too_large`), the strict file model, then the semantic checks (422
# `invalid_roadmap_file` with `errors` [{path, message}], at most 50, never echoing document
# text), classification, and only with `apply` the writes: phases and their `phase_imports`
# rows, then the new links, then each ticket through `ticket_service.create_ticket` with no
# assignees (D-18a) and its `ticket_imports` row. Create-only (D-17 as amended in the CONTEXT
# gate log, review WR-01): the lead's edits win. A phase matches by its `phase_imports` row
# first, so one the lead renumbered is found under its new number (`differs`, with `num`) and
# one the lead deleted is `deleted_skipped`, never recreated; a file phase with no row matches
# by number. An existing phase's fields are never changed (`differs` is informational); an
# existing phase can gain a dependency on a phase this import creates, which bumps its
# `revision`. An edge is added only when this import creates at least one of its phases, so an
# edge the lead removed is never put back (`links_skipped`); an edge that would close a loop
# through the stored edges is left out (`would_loop`) instead of refusing the file, and no edge
# is ever removed. A ticket the import made before is `exists`, or `deleted_skipped` when the
# lead deleted it, and is never recreated; tickets match by (`IMPORT_SOURCE`, `source_key`). A
# preview writes nothing at all.
async def import_roadmap(
    db: AsyncSession,
    *,
    actor: Actor,
    document: Any,
    apply: bool = False,
    reporter: User | None = None,
    document_bytes: int | None = None,
) -> ImportReport:
    """A lead previews or applies the roadmap file (RMAP-05). Only flushes."""
    require_lead(actor)
    reporter = _reporter_of(actor, reporter)
    size = document_bytes
    measured = "The roadmap file"  # the caller measured it (the CLI: the file on disk)
    if size is None:
        dumped = json.dumps(document, ensure_ascii=False, separators=(",", ":"), default=str)
        size = len(dumped.encode())
        measured = "The roadmap document, as compact JSON,"
    if size > MAX_DOCUMENT_BYTES:
        raise PayloadTooLargeError("payload_too_large", f"{measured} is over {DOCUMENT_CAP_TEXT}.")
    try:
        parsed = RoadmapFile.model_validate(document)
    except PydanticValidationError as e:
        raise _invalid_file(
            [{"path": _error_path(err["loc"]), "message": str(err["msg"])} for err in e.errors()]
        ) from None
    entries, errors = await _check_file(db, parsed)
    if errors:
        raise _invalid_file(errors)

    phases = list((await db.execute(select(Phase))).scalars())
    by_num = {p.num: p for p in phases}
    by_id = {p.id: p for p in phases}
    # The file's phase number → the phase the import created or matched (None: deleted since).
    claims: dict[str, int | None] = dict(
        (
            await db.execute(
                select(PhaseImport.source_key, PhaseImport.phase_id).where(
                    PhaseImport.source == IMPORT_SOURCE
                )
            )
        ).all()
    )
    claimed = {phase_id for phase_id in claims.values() if phase_id is not None}

    phase_rows: list[ImportPhaseRow] = []
    targets: dict[str, Phase] = {}  # file number → the tracker phase it matched
    to_claim: list[str] = []  # file numbers matched by number, recorded on apply
    for entry in entries:
        assert entry.num is not None  # no errors, so every number is valid
        existing: Phase | None
        if entry.num in claims:
            claim = claims[entry.num]
            existing = by_id.get(claim) if claim is not None else None
            action = "deleted_skipped" if existing is None else ""
        else:
            existing = by_num.get(entry.num)
            if existing is None:
                action = "create"
            elif existing.id in claimed:  # the lead gave this number to another imported phase
                existing, action = None, "num_taken"
            else:
                action = ""
                to_claim.append(entry.num)
        fields: list[str] = []
        tracker_num = None
        if existing is not None:
            targets[entry.num] = existing
            # The dates compare only when the file carries a window: a file without one says
            # nothing about the dates the lead set in the app.
            compare = _PHASE_COMPARE + (_DATE_FIELDS if entry.clean["due_date"] else ())
            fields = [f for f in compare if getattr(existing, f) != entry.clean[f]]
            if existing.num != entry.num:
                tracker_num = existing.num
                fields.insert(0, "num")
            action = "differs" if fields else "unchanged"
        phase_rows.append(
            ImportPhaseRow(
                num=entry.num,
                title=entry.title,
                is_backlog=entry.backlog,
                action=action,
                fields=fields,
                tracker_num=tracker_num,
            )
        )
    action_of = {row.num: row.action for row in phase_rows}
    skipped_phase = {num for num, a in action_of.items() if a in ("deleted_skipped", "num_taken")}

    # Every file edge resolved to phase ids (D-17 as amended twice in the CONTEXT gate log,
    # review round 2 CR-01 and WR-01). A phase this apply creates has no id yet, so it stands
    # for itself by its file number (a `str`); every other end is a stored id (an `int`).
    def node(num: str) -> int | str | None:
        """The phase an edge end names: a created file phase (its number), a matched one (its
        id), a phase only the tracker has (its id; `_check_file` resolved every dependency),
        or None for a skipped one."""
        if num in action_of:
            if action_of[num] == "create":
                return num
            target = targets.get(num)
            return target.id if target is not None else None
        stored = by_num.get(num)
        return stored.id if stored is not None else None

    def tracker_num(n: int | str) -> str:
        return n if isinstance(n, str) else by_id[n].num

    # The graph the apply would produce: the stored edges (acyclic) plus each edge accepted so
    # far. An edge with an end this apply creates is added, since the lead cannot have removed
    # an edge to a phase that did not exist, unless it would close a loop through the stored
    # edges (`would_loop`, with the loop in the tracker's numbers; the import goes on without
    # it). An edge whose ends both existed is never added (`existing_phase`: the lead may have
    # removed it), and an edge with a skipped end has nothing to join (`skipped_phase`).
    stored_edges = set(
        (await db.execute(select(PhaseLink.phase_id, PhaseLink.depends_on_id))).tuples().all()
    )
    graph: dict[int | str, list[int | str]] = {}
    for phase_id, depends_on_id in sorted(stored_edges):
        graph.setdefault(phase_id, []).append(depends_on_id)
    links: list[ImportLinkRow] = []
    link_ends: list[tuple[int | str, int | str]] = []
    links_skipped: list[ImportLinkSkip] = []
    for entry in entries:
        assert entry.num is not None
        for dep in entry.deps:
            a, b = node(entry.num), node(dep)
            if a is None or b is None:
                links_skipped.append(
                    ImportLinkSkip(phase=entry.num, depends_on=dep, reason="skipped_phase")
                )
                continue
            if (a, b) in stored_edges or (a, b) in link_ends:
                continue
            if isinstance(a, int) and isinstance(b, int):
                links_skipped.append(
                    ImportLinkSkip(phase=entry.num, depends_on=dep, reason="existing_phase")
                )
                continue
            targets_of_a = graph.setdefault(a, [])
            targets_of_a.append(b)
            loop = find_cycle(
                {n: sorted(ts, key=lambda t: num_key(tracker_num(t))) for n, ts in graph.items()},
                a,
            )
            if loop is not None:
                targets_of_a.pop()
                links_skipped.append(
                    ImportLinkSkip(
                        phase=entry.num,
                        depends_on=dep,
                        reason="would_loop",
                        path=[tracker_num(n) for n in loop],
                    )
                )
                continue
            links.append(ImportLinkRow(phase=entry.num, depends_on=dep))
            link_ends.append((a, b))

    imported = dict(
        (
            await db.execute(
                select(TicketImport.source_key, TicketImport.ticket_id).where(
                    TicketImport.source == IMPORT_SOURCE
                )
            )
        ).all()
    )
    ticket_plan: list[tuple[_FilePhase, _FileTicket, dict[str, Any]]] = []
    for entry in entries:
        for ticket in entry.tickets:
            row: dict[str, Any] = {"phase": entry.num, "title": ticket.title}
            if ticket.source_key not in imported:
                if entry.num in skipped_phase:  # no phase to put it in
                    row.update(action="phase_skipped", status=None, key=None)
                else:
                    row.update(action="create", status=ticket.status, key=None)
            elif imported[ticket.source_key] is None:
                row.update(action="deleted_skipped", status=None, key=None)
            else:
                key = format_ticket_key(imported[ticket.source_key])
                row.update(action="exists", status=None, key=key)
            ticket_plan.append((entry, ticket, row))

    created_ids: list[int] = []
    if apply:
        now = _now()
        ids = {num: phase.id for num, phase in targets.items()}
        for entry, prow in zip(entries, phase_rows, strict=True):
            if prow.action != "create":
                continue
            phase = Phase(
                num=entry.num,
                **entry.clean,
                closed_at=now if entry.clean["status"] == "DONE" else None,
                revision=1,
                created_at=now,
                updated_at=now,
                created_by=reporter.id,
                updated_by=reporter.id,
            )
            db.add(phase)
            await db.flush()
            assert entry.num is not None
            ids[entry.num] = phase.id
            to_claim.append(entry.num)
        for num in to_claim:
            db.add(
                PhaseImport(
                    phase_id=ids[num],
                    source=IMPORT_SOURCE,
                    source_key=num,
                    imported_at=now,
                    imported_by=reporter.id,
                )
            )
        bumped: set[int] = set()
        for a, b in link_ends:
            db.add(
                PhaseLink(
                    phase_id=a if isinstance(a, int) else ids[a],
                    depends_on_id=b if isinstance(b, int) else ids[b],
                )
            )
            if isinstance(a, int) and a not in bumped:
                # An existing phase gained a dependency: bump its revision so an editor opened
                # before the import gets 409 stale_phase instead of saving the old list over it.
                existing = await db.get(Phase, a)
                if existing is not None:
                    existing.revision += 1
                    existing.updated_at = now
                    existing.updated_by = reporter.id
                    bumped.add(a)
        await db.flush()
        for entry, ticket, row in ticket_plan:
            if row["action"] != "create":
                continue
            assert entry.num is not None
            created = await ticket_service.create_ticket(
                db,
                actor=reporter,
                title=ticket.title,
                body_md=ticket.body_md,
                area=ticket.area,
                status=ticket.status,
                priority=ticket.priority,
                type=ticket.type,
                assignees=[],
                labels=ticket.labels,
                due_date=None,
                phase_id=ids[entry.num],
            )
            db.add(
                TicketImport(
                    ticket_id=created.id,
                    source=IMPORT_SOURCE,
                    source_key=ticket.source_key,
                    tz_refs=ticket.tz_refs,
                    extra=ticket.extra,
                    imported_at=now,
                    imported_by=reporter.id,
                )
            )
            row["key"] = format_ticket_key(created.id)
            created_ids.append(created.id)
        await db.flush()

    def counts(backlog: bool) -> ImportPhaseCounts:
        rows = [r for r in phase_rows if r.is_backlog == backlog]
        return ImportPhaseCounts(
            create=sum(r.action == "create" for r in rows),
            unchanged=sum(r.action == "unchanged" for r in rows),
            differs=sum(r.action == "differs" for r in rows),
            deleted_skipped=sum(r.action == "deleted_skipped" for r in rows),
            num_taken=sum(r.action == "num_taken" for r in rows),
        )

    ticket_rows = [ImportTicketRow(**row) for _, _, row in ticket_plan]
    to_create = [r for r in ticket_rows if r.action == "create"]
    return ImportReport(
        applied=apply,
        phases=counts(False),
        backlog=counts(True),
        links_add=len(links),
        link_rows=links,
        links_skipped=links_skipped,
        tickets=ImportTicketCounts(
            create=len(to_create),
            create_todo=sum(r.status == "TODO" for r in to_create),
            create_backlog=sum(r.status == "BACKLOG" for r in to_create),
            exists=sum(r.action == "exists" for r in ticket_rows),
            deleted_skipped=sum(r.action == "deleted_skipped" for r in ticket_rows),
            phase_skipped=sum(r.action == "phase_skipped" for r in ticket_rows),
        ),
        phase_rows=phase_rows,
        ticket_rows=ticket_rows,
        warnings=_blocks_warnings(entries),
        created_keys=KeyRange(
            first=format_ticket_key(min(created_ids)), last=format_ticket_key(max(created_ids))
        )
        if created_ids
        else None,
    )
