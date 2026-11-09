"""ТЗ coverage shapes (Phase 5.3, D-05..D-08): the status body, the item row, the item list, the
coverage overview, and the converters from `tz_service` views.

REST returns these models and MCP returns their JSON dump (MCP never imports `api/v1`), so both
surfaces carry the same fields and values. The status body is loose on purpose: `status` takes
any JSON value, so a member is refused with 403 before any value check, and the service answers
422 `invalid_input` for a status that is not one of the four (ADR 0010). A body with no `status`
at all is refused for a member too: the route checks the role in a dependency, which FastAPI
runs before it validates the body (but after it parses the JSON: bytes that are not JSON are
422 for anyone, as on every route).

Coverage measures the spec, never the people: no shape here carries per-person counts.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import BaseModel, WithJsonSchema

from ..core.tz_codes import TZ_STATUSES

if TYPE_CHECKING:
    from ..services.tz_service import CountsView, ItemView, OverviewView, SectionView

# A ТЗ item status exactly as the client sent it; `tz_service.set_status` checks it after its
# role check.
TzStatusInput = Annotated[Any, WithJsonSchema({"type": "string", "enum": list(TZ_STATUSES)})]


class TzItemPatch(BaseModel):
    """A lead sets one item's status: NOT_STARTED, IN_PROGRESS, DONE or DROPPED."""

    status: TzStatusInput


class TzTicketRef(BaseModel):
    """A ticket linked to the item."""

    id: int
    key: str
    title: str
    status: str


class TzItemRow(BaseModel):
    code: str
    section: str
    # The spec heading of the section, or the section code when the section is not known.
    section_title: str
    # The original Russian text, never rewritten.
    text: str
    optional: bool
    # Always `not optional`.
    required: bool
    spec_line: int | None
    # Lead-set: NOT_STARTED, IN_PROGRESS, DONE or DROPPED.
    status: str
    # Computed from the linked tickets on every read (WONTFIX ignored); never DROPPED.
    suggested_status: str
    # status ≠ suggested_status and status ≠ DROPPED.
    suggestion_differs: bool
    status_set_at: datetime | None
    # Every linked ticket in ticket id order, WONTFIX included.
    tickets: list[TzTicketRef]


class TzItemList(BaseModel):
    items: list[TzItemRow]


class TzStatusCounts(BaseModel):
    NOT_STARTED: int
    IN_PROGRESS: int
    DONE: int
    DROPPED: int


class TzCounts(BaseModel):
    """Coverage of a set of items in scope (D-07). `total` leaves DROPPED items out; `by_status`
    counts all four; `linked` counts non-dropped items with a linked ticket that is not WONTFIX;
    `done_pct` and `linked_pct` are floor(100 * DONE / total) and floor(100 * linked / total),
    0 when total is 0."""

    total: int
    by_status: TzStatusCounts
    dropped: int
    linked: int
    done_pct: int
    linked_pct: int


class TzSectionRow(TzCounts):
    """One section with its counts in scope; `item_count` and `optional_count` cover every item
    of the section whatever the scope."""

    code: str
    title: str
    item_count: int
    optional_count: int


class TzUncoveredRow(BaseModel):
    """A non-dropped item in scope with no linked ticket that is not WONTFIX."""

    code: str
    section: str
    text: str
    optional: bool
    status: str


class TzOverview(BaseModel):
    scope: str
    overall: TzCounts
    # Every section that has items, in spec order.
    sections: list[TzSectionRow]
    # In spec order.
    uncovered: list[TzUncoveredRow]
    # In-scope items whose status differs from the suggestion.
    differs_count: int


# ── Converters (the service returns dataclasses; REST and MCP share these) ───


def _counts_fields(c: CountsView) -> dict[str, Any]:
    return {
        "total": c.total,
        "by_status": TzStatusCounts(**c.by_status),
        "dropped": c.dropped,
        "linked": c.linked,
        "done_pct": c.done_pct,
        "linked_pct": c.linked_pct,
    }


def _section_row(s: SectionView) -> TzSectionRow:
    return TzSectionRow(
        **_counts_fields(s.counts),
        code=s.code,
        title=s.title,
        item_count=s.item_count,
        optional_count=s.optional_count,
    )


def tz_item_row(view: ItemView) -> TzItemRow:
    return TzItemRow(
        code=view.code,
        section=view.section,
        section_title=view.section_title,
        text=view.text,
        optional=view.optional,
        required=view.required,
        spec_line=view.spec_line,
        status=view.status,
        suggested_status=view.suggested_status,
        suggestion_differs=view.suggestion_differs,
        status_set_at=view.status_set_at,
        tickets=[
            TzTicketRef(id=t.id, key=t.key, title=t.title, status=t.status) for t in view.tickets
        ],
    )


def tz_overview_response(view: OverviewView) -> TzOverview:
    return TzOverview(
        scope=view.scope,
        overall=TzCounts(**_counts_fields(view.overall)),
        sections=[_section_row(s) for s in view.sections],
        uncovered=[
            TzUncoveredRow(
                code=v.code, section=v.section, text=v.text, optional=v.optional, status=v.status
            )
            for v in view.uncovered
        ],
        differs_count=view.differs_count,
    )
