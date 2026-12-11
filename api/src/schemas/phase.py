"""Roadmap shapes (Phase 5.2, D-01..D-10): the overview, the phase list, the phase detail, the
create body, and the converters from `roadmap_service` views.

REST returns these models and MCP returns their JSON dump, so both surfaces carry the same fields
and values. Phase numbers are strings everywhere. The request bodies are loose on purpose: the
number fields take any JSON value and no field has a length cap here, so a member is refused
with 403 before any domain 422 or existence check, and every limit comes back with its domain
code from the service. Only a body that is not the shape at all (no `title` or `area` on create,
a field of the wrong JSON type) is FastAPI's 422 `invalid_input` first, for anyone; that reveals
nothing about any phase (ADR 0010).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, Field, WithJsonSchema

from .ticket import TicketReadiness, TicketResponse

if TYPE_CHECKING:
    from ..services.roadmap_service import (
        LinkView,
        PhaseDetailView,
        PhaseView,
        ProgressView,
        RoadmapView,
    )

# A phase number exactly as the client sent it. `roadmap_service` parses it after its role check
# (`phase_nums.normalise_num`: strings only, so `5.10` can never arrive as the float 5.1).
PhaseNumInput = Annotated[Any, WithJsonSchema({"type": "string"})]

# A phase date exactly as the client sent it: `YYYY-MM-DD` or null. Loose for the same reason as
# the number: `roadmap_service` checks it after its role check (`phase_track.parse_date`), so a
# malformed date is 422 `invalid_phase` with `field`, never a framework 422 ahead of the 403.
PhaseDateInput = Annotated[
    Any, WithJsonSchema({"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]})
]


class PhaseLinkRef(BaseModel):
    """A dependency or a dependant: enough to draw the chip."""

    num: str
    title: str
    status: str


class PhaseProgress(BaseModel):
    """Tickets in the phase, computed on read (D-06): `done` is DONE, `total` every status but
    WONTFIX, `open_tickets` every status but DONE and WONTFIX. No tickets is 0 of 0."""

    done: int
    total: int
    open_tickets: int
    by_status: dict[str, int]


class PhaseTrack(BaseModel):
    """The on-track signal of one phase (ADR 0031), computed on read against today's team day.
    `state`: `done` (the phase is DONE), `no_dates` (no planned window), `upcoming` (today is
    before `start_date`), `overdue` (`due_date` has passed and the phase is not DONE), `behind`
    (inside the window, the done share of its tickets trails the expected share by more than 10
    points) or `on_track`. The expected share is linear over the window's Monday-to-Friday days
    that ended before today."""

    state: Literal["no_dates", "upcoming", "on_track", "behind", "overdue", "done"]
    # Floor of the expected share in percent, and that share of `progress.total` rounded down;
    # null without dates.
    expected_pct: int | None
    expected_done: int | None
    # Calendar days from today to `due_date` (0 on the day, negative after it); null without dates.
    days_left: int | None


class RoadmapTrack(BaseModel):
    """The whole roadmap's on-track line over its numbered phases (the 999.x backlog has no
    plan): `state` is `no_dates` (no phase has dates), `done` (every dated phase is DONE),
    `overdue` (some phase is), `behind` (the tickets done in the dated phases trail the plan by
    more than a tenth of them) or `on_track`. `done` of `total` tickets in the dated phases are
    done; the plan says `expected_done` by `today` (the team's day). `start_date` and `due_date`
    span the dated phases. `phases` counts the numbered phases by their own state."""

    state: Literal["no_dates", "on_track", "behind", "overdue", "done"]
    today: date
    start_date: date | None
    due_date: date | None
    done: int
    expected_done: int
    total: int
    phases: dict[str, int]


class PhaseRow(BaseModel):
    id: int
    num: str
    title: str
    # «Theme — a, b, c» split (D-02); null and [] for a backlog phase, whose title is free text.
    theme: str | None
    scope: list[str]
    is_backlog: bool
    area: str
    status: str
    optional: bool
    schedule: str | None
    # The planned window (ADR 0031): inclusive calendar days, both set or both null.
    start_date: date | None
    due_date: date | None
    track: PhaseTrack
    spec_labels: list[str]
    notes_md: str | None
    depends_on: list[PhaseLinkRef]
    blocks: list[PhaseLinkRef]
    # Every dependency is DONE (true with none).
    ready: bool
    progress: PhaseProgress
    closed_at: datetime | None
    revision: int


class RoadmapCounts(BaseModel):
    """Numbered phases by status, and the number of backlog (999.x) phases."""

    TODO: int
    IN_PROGRESS: int
    DONE: int
    backlog: int


class ProjectTickets(BaseModel):
    """Every ticket of the project, in any phase or none, for the project progress bar. `total`
    is every status but WONTFIX; `done` is DONE; `in_progress` is IN_PROGRESS and IN_REVIEW;
    `remaining` is the rest of `total` (IDEA, BACKLOG, TODO, BLOCKED), so
    `done + in_progress + remaining == total`. `wontfix` is apart from `total`; `by_status`
    counts every status present, WONTFIX included."""

    total: int
    done: int
    in_progress: int
    remaining: int
    wontfix: int
    by_status: dict[str, int]


class RoadmapResponse(BaseModel):
    counts: RoadmapCounts
    # Numbered TODO and IN_PROGRESS phases in number order.
    open: list[PhaseRow]
    # The last DONE phases, newest close first.
    recently_closed: list[PhaseRow]
    # Every 999.x phase in number order, unpaged.
    backlog: list[PhaseRow]
    track: RoadmapTrack
    tickets: ProjectTickets


class PhaseListResponse(BaseModel):
    phases: list[PhaseRow]


class PhaseDetail(PhaseRow):
    goal: str
    success_criteria: list[str]
    created_at: datetime
    updated_at: datetime
    tickets: list[TicketResponse]


class PhaseGraphTicket(BaseModel):
    """A phase ticket in the dependency graph (Phase 9 D-03): `depth` 0 when it needs nothing
    inside the phase, else 1 + the deepest in-phase need; `needs` its in-phase needs and
    `needs_outside` the others (keys by id); `readiness` as on its ticket row."""

    id: int
    key: str
    title: str
    status: str
    depth: int
    needs: list[str]
    needs_outside: list[str]
    readiness: TicketReadiness


class PhaseGraphOutside(BaseModel):
    """A ticket outside the phase linked to one inside: `needed_by` the phase tickets that need
    it ("waiting on"), `needs` the phase tickets it needs ("needed by" from the phase's side)."""

    id: int
    key: str
    title: str
    status: str
    closed: bool
    needed_by: list[str]
    needs: list[str]


class PhaseGraph(BaseModel):
    """`GET /phases/{num}/graph` (Phase 9 D-03, D-18): the phase's tickets by depth then id,
    `levels` (keys per depth, by id) and the outside references (by id). Computed on read."""

    num: str
    levels: list[list[str]]
    tickets: list[PhaseGraphTicket]
    outside: list[PhaseGraphOutside]


class PhaseCreate(BaseModel):
    """A new phase. `num` is a string like "5.2"; `depends_on` lists phase numbers that exist
    already. Limits (422 with a code, checked after the role check): title at most 200
    characters and «Theme — a, b, c» unless the number is 999.x (`invalid_phase_title`); goal and
    notes at most 4000, at most 20 success criteria of at most 500, schedule at most 100,
    `start_date` and `due_date` as `YYYY-MM-DD`, both or neither, the start not after the due
    date, area one
    of the ticket areas, status TODO, IN_PROGRESS or DONE, a 999.x phase always TODO
    (`invalid_phase`, `field` names the field); at most 10 spec labels like spec:login
    (`invalid_spec_labels`)."""

    num: PhaseNumInput
    title: str
    area: str
    status: str = "TODO"
    goal: str = ""
    success_criteria: list[str] = Field(default_factory=list)
    depends_on: list[PhaseNumInput] = Field(default_factory=list)
    spec_labels: list[str] = Field(default_factory=list)
    schedule: str | None = None
    start_date: PhaseDateInput = None
    due_date: PhaseDateInput = None
    optional: bool = False
    notes_md: str | None = None


class PhasePatch(BaseModel):
    """An edit of one phase (D-08): send only the fields that change, plus the `revision` you
    loaded (422 `revision_required` without it, 409 `stale_phase` when it is old; the body adds
    the current `revision`). A patch that changes nothing writes nothing and keeps the revision.
    `num` renumbers the phase (its tickets and links follow it; 409 `phase_num_taken`); a 999.x
    number needs status TODO. `depends_on` replaces the whole dependency list (422
    `unknown_phases`, or `phase_cycle` with `path` when it would make a loop). `start_date` and
    `due_date` are `YYYY-MM-DD` or null: the result must have both or neither (a date left out
    keeps its stored value), so the first window and a clear send both. Limits as on create."""

    num: PhaseNumInput | None = None
    title: str | None = None
    area: str | None = None
    status: str | None = None
    goal: str | None = None
    success_criteria: list[str] | None = None
    depends_on: list[PhaseNumInput] | None = None
    spec_labels: list[str] | None = None
    schedule: str | None = None
    start_date: PhaseDateInput = None
    due_date: PhaseDateInput = None
    optional: bool | None = None
    notes_md: str | None = None
    revision: int | None = None


# ── Converters (the service returns dataclasses; REST and MCP share these) ───


def _link(link: LinkView) -> PhaseLinkRef:
    return PhaseLinkRef(num=link.num, title=link.title, status=link.status)


def _progress(p: ProgressView) -> PhaseProgress:
    return PhaseProgress(
        done=p.done, total=p.total, open_tickets=p.open_tickets, by_status=dict(p.by_status)
    )


def _row_fields(view: PhaseView) -> dict[str, Any]:
    return {
        "id": view.id,
        "num": view.num,
        "title": view.title,
        "theme": view.theme,
        "scope": list(view.scope),
        "is_backlog": view.is_backlog,
        "area": view.area,
        "status": view.status,
        "optional": view.optional,
        "schedule": view.schedule,
        "start_date": view.start_date,
        "due_date": view.due_date,
        "track": PhaseTrack(
            state=view.track.state,
            expected_pct=view.track.expected_pct,
            expected_done=view.track.expected_done,
            days_left=view.track.days_left,
        ),
        "spec_labels": list(view.spec_labels),
        "notes_md": view.notes_md,
        "depends_on": [_link(x) for x in view.depends_on],
        "blocks": [_link(x) for x in view.blocks],
        "ready": view.ready,
        "progress": _progress(view.progress),
        "closed_at": view.closed_at,
        "revision": view.revision,
    }


def phase_row(view: PhaseView) -> PhaseRow:
    return PhaseRow(**_row_fields(view))


def roadmap_response(view: RoadmapView) -> RoadmapResponse:
    return RoadmapResponse(
        counts=RoadmapCounts(**view.counts),
        open=[phase_row(v) for v in view.open],
        recently_closed=[phase_row(v) for v in view.recently_closed],
        backlog=[phase_row(v) for v in view.backlog],
        track=RoadmapTrack(
            state=view.track.state,
            today=view.track.today,
            start_date=view.track.start_date,
            due_date=view.track.due_date,
            done=view.track.done,
            expected_done=view.track.expected_done,
            total=view.track.total,
            phases=dict(view.track.phases),
        ),
        tickets=ProjectTickets(
            total=view.tickets.total,
            done=view.tickets.done,
            in_progress=view.tickets.in_progress,
            remaining=view.tickets.remaining,
            wontfix=view.tickets.wontfix,
            by_status=dict(view.tickets.by_status),
        ),
    )


def phase_detail(view: PhaseDetailView, tickets: list[TicketResponse]) -> PhaseDetail:
    p = view.phase
    return PhaseDetail(
        **_row_fields(p),
        goal=p.goal,
        success_criteria=list(p.success_criteria),
        created_at=p.created_at,
        updated_at=p.updated_at,
        tickets=tickets,
    )
