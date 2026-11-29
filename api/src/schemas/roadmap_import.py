"""The roadmap importer's shapes (Phase 5.2, RMAP-05, D-15, D-16, D-17).

`RoadmapFile` is the strict model of `slack-analog-roadmap.json`: unknown top-level keys are
ignored (`tz_requirements` is Phase 5.3's), every nested object forbids unknown keys (format
drift is an error, not silent data loss), numbers are strings only (gate log d: `5.10` must never
arrive as the float 5.1) and every list and string has a cap. It is not the request body:
`RoadmapImportRequest.document` is loose on purpose (WR-API-01), and `roadmap_service.import_roadmap`
validates it against `RoadmapFile` after `require_lead`, so a member gets 403 even for a malformed
or oversize document (the REST handler checks the role before it reads the body at all).

`ImportReport` is the same for the preview and the apply (as `plan_cycle`'s answer is), so the
preview is exactly what applies.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, WithJsonSchema

_Text = Annotated[StrictStr, Field(max_length=64)]

# WR-05: the apply is one BEGIN IMMEDIATE transaction that every other request waits on, so the
# file is capped well inside the 5 s `busy_timeout` (the real file: 15 phases, 13 backlog items,
# 118 tickets). `roadmap_service.MAX_IMPORT_TICKETS` caps the tickets of the whole file.
MAX_IMPORT_PHASES = 100
MAX_IMPORT_BACKLOG = 100
MAX_PHASE_TICKETS = 300


class RoadmapFileTicket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[StrictStr, Field(min_length=1, max_length=500)]
    type: StrictStr
    area: StrictStr
    priority: StrictStr
    size: Literal["S", "M", "L"]
    # A suggestion only (D-18a): stored as ticket_imports.extra.suggested_owner, never mapped to
    # a user, never an assignment.
    owner: Annotated[StrictStr, Field(max_length=100)] | None = None
    dod: Annotated[StrictStr, Field(min_length=1, max_length=2000)]
    labels: Annotated[list[Annotated[StrictStr, Field(max_length=50)]], Field(max_length=20)] = []
    tz_refs: Annotated[list[_Text], Field(max_length=50)] = []


class RoadmapFilePhase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    num: StrictStr
    title: Annotated[StrictStr, Field(max_length=200)]
    status: StrictStr
    area: StrictStr
    spec_labels: Annotated[list[StrictStr], Field(max_length=20)] = []
    depends_on: Annotated[list[StrictStr], Field(max_length=100)] = []
    # Checked against the inverse of depends_on (a mismatch is a warning), never stored (D-04).
    blocks: Annotated[list[StrictStr], Field(max_length=100)] = []
    weeks: Annotated[StrictStr, Field(max_length=100)] | None = None
    # The planned window (ADR 0031), `YYYY-MM-DD`, both or neither; checked by the service.
    start_date: Annotated[StrictStr, Field(max_length=10)] | None = None
    due_date: Annotated[StrictStr, Field(max_length=10)] | None = None
    goal: Annotated[StrictStr, Field(max_length=4000)] = ""
    success_criteria: Annotated[
        list[Annotated[StrictStr, Field(max_length=500)]], Field(max_length=20)
    ] = []
    optional: StrictBool = False
    tickets: Annotated[list[RoadmapFileTicket], Field(max_length=MAX_PHASE_TICKETS)] = []


class RoadmapFileBacklogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    num: StrictStr
    title: Annotated[StrictStr, Field(max_length=200)]
    area: StrictStr
    why_deferred: Annotated[StrictStr, Field(max_length=4000)] = ""


class RoadmapFile(BaseModel):
    # Top level only: `tz_requirements` (Phase 5.3) and any other key are dropped.
    model_config = ConfigDict(extra="ignore")

    phases: Annotated[list[RoadmapFilePhase], Field(max_length=MAX_IMPORT_PHASES)] = []
    backlog: Annotated[list[RoadmapFileBacklogItem], Field(max_length=MAX_IMPORT_BACKLOG)] = []


class RoadmapImportRequest(BaseModel):
    """D-15: the same body previews (`apply: false`, writes nothing) and applies.

    WR-API-01: `document` takes any JSON value here. The REST handler reads the body itself after
    `require_lead`, refuses a body over 2 MB (plus a small envelope) before parsing it (413
    `payload_too_large`) and a body that is not JSON (422 `invalid_roadmap_file`); the strict
    `RoadmapFile` validation (422 `invalid_roadmap_file`) and the 2 MB cap on the document itself
    run in the service, so a member gets 403 first, whatever the body."""

    document: Annotated[Any, WithJsonSchema({"type": "object"})]
    # Strict: the one flag that turns a preview into a write takes only a JSON boolean, so
    # `"yes"`, `1` or `"true"` is 422 `invalid_input`, never an apply.
    apply: StrictBool = False


class ImportPhaseCounts(BaseModel):
    create: int
    unchanged: int
    differs: int
    # Imported before and deleted in the tracker since: never recreated (D-17 as amended).
    deleted_skipped: int = 0
    # A new file phase whose number the tracker gives to another imported phase: skipped.
    num_taken: int = 0


class ImportTicketCounts(BaseModel):
    create: int
    create_todo: int  # of `create`: the tickets of phases 1-5 (D-18)
    create_backlog: int  # of `create`: every other ticket
    exists: int
    deleted_skipped: int  # imported before, deleted in the tracker since: never recreated
    phase_skipped: int = 0  # new tickets of a phase the import skips: nowhere to put them


class ImportPhaseRow(BaseModel):
    num: str  # the phase number in the file
    title: str
    is_backlog: bool
    # Phases match by the import's own record first, so a phase the lead renumbered is found
    # under its new number and one the lead deleted is `deleted_skipped`, never recreated;
    # `num_taken`: a new file phase whose number the tracker gives to another imported phase.
    action: Literal["create", "unchanged", "differs", "deleted_skipped", "num_taken"]
    # For `differs`: the fields where the tracker's phase and the file disagree (`num` when the
    # lead renumbered it). Informational: the lead's version is kept (D-17).
    fields: list[str]
    # The tracker's number for this phase when the lead renumbered it, else null.
    tracker_num: str | None = None


class ImportTicketRow(BaseModel):
    phase: str  # the phase number in the file
    title: str
    # `phase_skipped`: a new ticket of a phase the import skips (`deleted_skipped`, `num_taken`).
    action: Literal["create", "exists", "deleted_skipped", "phase_skipped"]
    status: str | None  # TODO or BACKLOG for a ticket to create, else null
    key: str | None  # UL-n of the existing ticket, or of the created one after an apply


class ImportLinkRow(BaseModel):
    """A dependency edge of the file, as phase numbers in the file: `phase` depends on
    `depends_on`."""

    phase: str
    depends_on: str


class ImportLinkSkip(ImportLinkRow):
    """A file edge the tracker lacks that the import does not add (D-17 as amended): an edge is
    added only when the import creates at least one of its phases. `existing_phase`: both ends
    were already in the tracker, so the lead may have removed the edge on purpose;
    `skipped_phase`: an end is a phase the import skips; `would_loop`: the edge would close a
    loop through the tracker's dependencies, given in `path`."""

    reason: Literal["existing_phase", "skipped_phase", "would_loop"]
    # For `would_loop`: the loop the edge would close, as the tracker's phase numbers in
    # dependency order (the first number repeated at the end), like `phase_cycle`. Else null.
    path: list[str] | None = None


class KeyRange(BaseModel):
    first: str
    last: str


class ImportReport(BaseModel):
    applied: bool
    phases: ImportPhaseCounts  # numbered phases
    backlog: ImportPhaseCounts  # 999.x phases
    links_add: int  # dependency edges the import adds: at least one end created by it
    link_rows: list[ImportLinkRow] = []  # those edges
    links_skipped: list[ImportLinkSkip] = []  # file edges the tracker lacks, not added
    tickets: ImportTicketCounts
    phase_rows: list[ImportPhaseRow]
    ticket_rows: list[ImportTicketRow]
    warnings: list[str]
    created_keys: KeyRange | None  # the UL-n range created by an apply, null otherwise
