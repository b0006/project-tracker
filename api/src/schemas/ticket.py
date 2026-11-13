from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, WithJsonSchema, field_validator

from ..core.enums import AREAS, PRIORITIES, STATUSES, TYPES
from .doc import DocLink
from .github import PrSummary

# WR-API-05: a ticket ref exactly as the client sent it (REST plan lists, every MCP `ticket`
# argument). A lax `str | int` turned JSON `true` into 1 and `3.0` into 3 before
# `parse_ticket_ref`, which rejects both, ever saw them. The value is passed through untouched, so
# the parser alone decides (422 `invalid_ticket_key`); the JSON schema still says string or integer.
TicketRefInput = Annotated[
    Any, WithJsonSchema({"anyOf": [{"type": "string"}, {"type": "integer"}]})
]

# Labels are people-written text that reaches every teammate's AI client in every list row
# (WR-API-02). The schema only normalises them and applies a loose hard cap against oversized
# requests; the real policy (at most 20 labels of 1-50 characters, with labels a ticket already
# had kept, WR-R2-01) lives in `ticket_service.check_labels`, which knows the current labels.
LABELS_HARD_MAX = 200
LABEL_HARD_MAX_LEN = 200
_LABELS_DESCRIPTION = (
    "At most 20 labels, each 1-50 characters after trimming (422 `invalid_labels`). Blank labels "
    "are dropped and duplicates merged. A patch may keep labels the ticket already has even if "
    "they break these limits, as long as the list gets no longer than 20 or than it already is."
)

# A ТЗ item code exactly as the client sent it (Phase 5.3 D-10), like `TicketRefInput`: the raw
# value reaches `core/tz_codes.normalise_code` in `ticket_service`, so 42 or true is
# `invalid_tz_code`, never coerced to a string. The JSON schema still says string.
TzCodeInput = Annotated[Any, WithJsonSchema({"type": "string"})]
# A loose hard cap against oversized requests (422 `invalid_tz_refs`, see `main.py`); the real
# limit, 30 distinct codes after normalising, is `ticket_service._resolve_tz_refs`.
TZ_REFS_HARD_MAX = 200
_TZ_REFS_DESCRIPTION = (
    "ТЗ item codes like TZ-CHAT-03 (any case; duplicates merged), at most 30. The whole list "
    "replaces the ticket's links. 422 `invalid_tz_code` for a value that is not a code, "
    "`unknown_tz_items` (with `codes`) for codes no item has, `invalid_tz_refs` for too many."
)

# The tickets a ticket needs (Phase 9 D-06), each a `TicketRefInput` passed raw to
# `parse_ticket_ref` in `ticket_service`. A loose hard cap against oversized requests (422
# `too_many_dependencies`, see `main.py`); the real limit, 30 distinct tickets, is in
# `ticket_service` (`core/dep_graph.MAX_DEPENDENCIES`).
DEPENDS_ON_HARD_MAX = 200
_DEPENDS_ON_DESCRIPTION = (
    "The tickets this one needs, as UL-n keys or ids (duplicates merged), at most 30. The whole "
    "list replaces the ticket's dependencies; [] clears them. 422 `invalid_ticket_key` for a value "
    "that is not a ticket key, `unknown_ticket_keys` (with `keys`) for tickets that do not exist, "
    "`dependency_self` for the ticket itself, `dependency_cycle` (with `path`) for a link that "
    "closes a loop, `too_many_dependencies` for more than 30. Only a lead or a sub-lead may change "
    "it (403 `forbidden`); sending the stored set back is never refused."
)


def _clean_labels(v: list[str]) -> list[str]:
    """Trim, drop blanks, dedupe (keeping order), then enforce the hard cap."""
    out = list(dict.fromkeys(s for s in (str(x).strip() for x in v) if s))
    if len(out) > LABELS_HARD_MAX:
        raise ValueError(f"at most {LABELS_HARD_MAX} labels")
    if any(len(s) > LABEL_HARD_MAX_LEN for s in out):
        raise ValueError(f"a label is at most {LABEL_HARD_MAX_LEN} characters")
    return out


class TicketBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    body_md: str = Field(default="", max_length=100_000)
    area: str
    status: str = "TODO"
    priority: str = "MEDIUM"
    type: str = "TASK"
    assignees: list[int] = Field(default_factory=list)
    labels: list[str] = Field(
        default_factory=list, max_length=LABELS_HARD_MAX, description=_LABELS_DESCRIPTION
    )
    due_date: date | None = None

    @field_validator("area")
    @classmethod
    def _area(cls, v: str) -> str:
        if v not in AREAS:
            raise ValueError(f"area must be one of {AREAS}")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in TYPES:
            raise ValueError(f"type must be one of {TYPES}")
        return v

    @field_validator("labels")
    @classmethod
    def _labels(cls, v: list[str]) -> list[str]:
        return _clean_labels(v)

    @field_validator("assignees")
    @classmethod
    def _assignees(cls, v: list[int]) -> list[int]:
        # Dedupe, preserve order.
        seen: set[int] = set()
        out: list[int] = []
        for i in v:
            if i not in seen:
                out.append(i)
                seen.add(i)
        return out


class TicketCreate(TicketBase):
    # The roadmap phase the ticket starts in (Phase 5.2 D-05); 422 `unknown_phases` if none has
    # this id.
    phase_id: int | None = None
    # The ТЗ items the ticket implements (Phase 5.3 D-10); one TZ_CHANGE after the CREATE.
    tz_refs: list[TzCodeInput] = Field(
        default_factory=list, max_length=TZ_REFS_HARD_MAX, description=_TZ_REFS_DESCRIPTION
    )
    # The tickets it needs (Phase 9 D-06); one DEPENDENCY_CHANGE after the CREATE. A non-empty
    # list from a plain member is 403 before an id is taken (D-01).
    depends_on: list[TicketRefInput] = Field(
        default_factory=list, max_length=DEPENDS_ON_HARD_MAX, description=_DEPENDS_ON_DESCRIPTION
    )


class TicketPatch(BaseModel):
    """Only the fields sent change. CR-API-01: every field except `due_date` and `phase_id` is
    optional but not nullable, so an explicit `null` is a 422 here, at the schema boundary that
    REST, bulk and MCP share. (A stored `labels: null` broke every later read of the ticket, and a null status or
    title was a NOT NULL 500.) The annotations are the non-null type with a `None` default that
    Pydantic never validates: an unset field reads as None and `exclude_unset` drops it."""

    title: str = Field(default=None, min_length=1, max_length=500)
    body_md: str = Field(default=None, max_length=100_000)
    area: str = Field(default=None)
    status: str = Field(default=None)
    priority: str = Field(default=None)
    type: str = Field(default=None)
    assignees: list[int] = Field(default=None)
    labels: list[str] = Field(
        default=None, max_length=LABELS_HARD_MAX, description=_LABELS_DESCRIPTION
    )
    due_date: date | None = None  # null clears the due date
    # The roadmap phase (Phase 5.2 D-05): null takes the ticket out of its phase; an id no phase
    # has is 422 `unknown_phases` with `ids`.
    phase_id: int | None = None
    # The ТЗ items (Phase 5.3 D-10): the whole list replaces the links, [] clears them, absent
    # leaves them; optional but not nullable, like the fields above. One TZ_CHANGE per change.
    tz_refs: list[TzCodeInput] = Field(
        default=None, max_length=TZ_REFS_HARD_MAX, description=_TZ_REFS_DESCRIPTION
    )
    # The tickets it needs (Phase 9 D-06): the whole list replaces the links, [] clears them,
    # absent leaves them; optional but not nullable, like `tz_refs`. One DEPENDENCY_CHANGE per
    # change, never notifying (D-04).
    depends_on: list[TicketRefInput] = Field(
        default=None, max_length=DEPENDS_ON_HARD_MAX, description=_DEPENDS_ON_DESCRIPTION
    )

    @field_validator("area")
    @classmethod
    def _area(cls, v: str) -> str:
        if v not in AREAS:
            raise ValueError(f"area must be one of {AREAS}")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in TYPES:
            raise ValueError(f"type must be one of {TYPES}")
        return v

    @field_validator("labels")
    @classmethod
    def _labels(cls, v: list[str]) -> list[str]:
        return _clean_labels(v)


class BulkPatchItem(TicketPatch):
    id: int


class BulkPatchRequest(BaseModel):
    items: list[BulkPatchItem] = Field(min_length=1, max_length=500)


class UserLite(BaseModel):
    id: int
    username: str
    name: str

    model_config = {"from_attributes": True}


class PhaseRef(BaseModel):
    """The roadmap phase a ticket is in (Phase 5.2 D-05). Defined here, not in `schemas/phase.py`,
    so that module keeps importing from this one and never the reverse."""

    id: int
    num: str
    title: str


class TicketTzItem(BaseModel):
    """A ТЗ item the ticket implements (Phase 5.3 D-10). Defined here, not in `schemas/tz.py`, so
    the import runs one way, as for `PhaseRef`. `status` is the item's lead-set status."""

    code: str
    section: str
    text: str
    status: str


class TicketReadiness(BaseModel):
    """Whether a ticket can start (Phase 9 D-02, D-17): `ready` when every ticket it needs is
    DONE or WONTFIX (or it needs none); `blocked_by` the open needs' keys by id; `blocks_count`
    how many open tickets (not DONE or WONTFIX) need it. Computed on read, never stored."""

    ready: bool = True
    blocked_by: list[str] = []
    blocks_count: int = 0


class DependencyRef(BaseModel):
    """A ticket on the other end of a link (Phase 9 D-08). `closed` is DONE or WONTFIX."""

    id: int
    key: str
    title: str
    status: str
    closed: bool


class TicketDependencies(BaseModel):
    """A single ticket's links (Phase 9 D-02, D-08): what it needs and what needs it, open first,
    then closed, each by id; `ready` and `blocked_by` as on `TicketReadiness`."""

    needs: list[DependencyRef] = []
    blocks: list[DependencyRef] = []
    ready: bool = True
    blocked_by: list[str] = []


class DependencyTreeNode(BaseModel):
    """A node of the dependency tree (Phase 9 D-03, D-18). `repeat` marks a ticket already shown
    elsewhere in the tree: a leaf, never expanded again."""

    id: int
    key: str
    title: str
    status: str
    closed: bool
    repeat: bool = False
    children: list[DependencyTreeNode] = []


DependencyTreeNode.model_rebuild()


class DependencyTree(BaseModel):
    """`GET /tickets/{ref}/dependencies/tree`: breadth-first from the root, each ticket expanded
    once, at most `max_depth` levels and `max_nodes` nodes; `truncated` when anything was cut."""

    root: DependencyRef
    direction: Literal["needs", "blocks"]
    nodes: list[DependencyTreeNode]
    truncated: bool
    max_depth: int
    max_nodes: int


class TicketResponse(BaseModel):
    id: int
    key: str  # `UL-{id}`, derived (D-01, D-03)
    title: str
    body_md: str
    area: str
    status: str
    priority: str
    type: str
    assignees: list[int]  # user IDs
    reporter_id: int
    labels: list[str]
    due_date: date | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None
    branch_name: str  # `feat/UL-42-<slug>` or `fix/…` for a BUG, computed server-side (D-06)
    # Cycle badges (D-16): the current cycle's key, "Mid-cycle" (only while that cycle is not
    # closed) and "Carried xN". Derived per response, never editable.
    cycle_key: str | None = None
    added_mid_cycle: bool = False
    carry_count: int = 0
    # The most advanced driving PR (D-25): merged > open ready > draft > closed, with its review
    # and CI state; null when no PR drives the ticket. One ticket_git_links query per page.
    pr: PrSummary | None = None
    # Doc links in the description and comments (D-09), resolved on single-ticket reads (GET and
    # PATCH) for the reader (D-19); list rows keep it empty.
    doc_links: list[DocLink] = []
    # The roadmap phase (Phase 5.2 D-05), or null. Its `num` is the current one, so a renumber
    # shows at once. One phase index query per response.
    phase: PhaseRef | None = None
    # The ТЗ codes the ticket implements, in spec order (Phase 5.3 D-10), on every row; [] when
    # none. One ticket_tz_links query per response.
    tz_refs: list[str] = []
    # The same items with their section, text and status, on single-ticket answers (GET, PATCH,
    # create); list rows keep it empty.
    tz_items: list[TicketTzItem] = []
    # The keys of the tickets this one needs, sorted by id (Phase 9 D-02, D-08), on every row;
    # [] when none. With `readiness`, two ticket_links queries per response.
    depends_on: list[str] = []
    # Ready to start, the open needs and how many tickets need this one (D-17), on every row.
    readiness: TicketReadiness = Field(default_factory=TicketReadiness)
    # The needs and blocks with title and status, on single-ticket answers (GET, PATCH, create,
    # take); null on list rows.
    dependencies: TicketDependencies | None = None


class TicketListResponse(BaseModel):
    items: list[TicketResponse]
    total: int
    limit: int
    offset: int
