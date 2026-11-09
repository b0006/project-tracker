"""ТЗ coverage (Phase 5.3, TZ-01, TZ-02, TZ-04): the product spec's items, their lead-set status,
the suggestion from linked tickets and the coverage read model every surface shows.

This module owns every ТЗ read and the status write; REST, MCP and the importer call it, so they
share one read model (as `roadmap_service` does for the roadmap) and one set of checks. Code,
section and suggestion rules come from the pure `core/tz_codes.py`, section titles from
`core/tz_sections.py`.

Rules:
- reads are for any active user; `set_status` is lead-only, with `require_lead(actor)` as the
  first statement, before the code is parsed or looked up (ADR 0010), so a member never learns
  more than "forbidden";
- functions only `flush()`; the REST handler, MCP tool or CLI command owns `commit()`;
- the suggestion and the `linked` flag are computed on every read, never stored, and nothing here
  writes the suggestion into `status`: status moves only by a lead's write (D-05, D-06);
- coverage measures the spec, never the people: no answer carries per-person counts.

Every read runs two statements: all items (or the one code) and all their links joined to the
tickets. The table is small (191 items in the real ТЗ), so sections, spec order, counts, filters
and the case-insensitive `q` (Python `casefold()`, which folds Cyrillic; SQLite's LIKE folds
ASCII only) all run in Python.

`items_for_tickets` is the ticket side (D-10, D-17): one statement gives every REST ticket answer
its `tz_refs` / `tz_items` and every MCP ticket answer its `tz_items`. The link writes are
`ticket_service`'s (one TZ_CHANGE per change): every link change goes through it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import NotFoundError, UnprocessableError
from ..core.ticket_keys import format_ticket_key
from ..core.tz_codes import (
    TZ_STATUSES,
    normalise_code,
    normalise_section,
    spec_key,
    suggest_status,
    suggestion_differs,
)
from ..core.tz_sections import section_title
from ..models import Ticket, TicketTzLink, TzItem, User
from .authz import Actor, require_lead

SCOPES = ("required", "all")

_SCOPE_DETAIL = "scope is required or all."
_STATUS_DETAIL = "status is NOT_STARTED, IN_PROGRESS, DONE or DROPPED."


# ── Views (REST and MCP convert these with the `schemas/tz.py` converters) ───


@dataclass(frozen=True)
class TicketRefView:
    id: int
    key: str
    title: str
    status: str


@dataclass(frozen=True)
class ItemView:
    code: str
    section: str
    section_title: str
    text: str
    optional: bool
    required: bool
    spec_line: int | None
    status: str
    suggested_status: str
    suggestion_differs: bool
    status_set_at: datetime | None
    # Every linked ticket in id order, WONTFIX included.
    tickets: tuple[TicketRefView, ...]
    # At least one linked ticket is not WONTFIX.
    has_live_ticket: bool


@dataclass(frozen=True)
class TicketTzView:
    """A ТЗ item one ticket implements, as the ticket answers show it (D-10)."""

    code: str
    section: str
    text: str
    status: str


@dataclass(frozen=True)
class CountsView:
    total: int
    by_status: dict[str, int]
    dropped: int
    linked: int
    done_pct: int
    linked_pct: int


@dataclass(frozen=True)
class SectionView:
    code: str
    title: str
    item_count: int
    optional_count: int
    counts: CountsView


@dataclass(frozen=True)
class OverviewView:
    scope: str
    overall: CountsView
    sections: tuple[SectionView, ...]
    uncovered: tuple[ItemView, ...]
    differs_count: int


# ── Loading ──────────────────────────────────────────────────────────────────


def _view(item: TzItem, tickets: list[TicketRefView]) -> ItemView:
    tickets = sorted(tickets, key=lambda t: t.id)
    suggested = suggest_status(t.status for t in tickets)
    return ItemView(
        code=item.code,
        section=item.section,
        section_title=section_title(item.section),
        text=item.text,
        optional=bool(item.optional),
        required=not item.optional,
        spec_line=item.spec_line,
        status=item.status,
        suggested_status=suggested,
        suggestion_differs=suggestion_differs(item.status, suggested),
        status_set_at=item.status_set_at,
        tickets=tuple(tickets),
        has_live_ticket=any(t.status != "WONTFIX" for t in tickets),
    )


async def _load(db: AsyncSession, *, code: str | None = None) -> list[ItemView]:
    """Every item (or the one normalised `code`) as a view, in spec order. Two statements: the
    items, then their links joined to the tickets."""
    items_stmt = select(TzItem)
    links_stmt = select(TicketTzLink.tz_item_id, Ticket.id, Ticket.title, Ticket.status).join(
        Ticket, Ticket.id == TicketTzLink.ticket_id
    )
    if code is not None:
        items_stmt = items_stmt.where(TzItem.code == code)
        links_stmt = links_stmt.join(TzItem, TzItem.id == TicketTzLink.tz_item_id).where(
            TzItem.code == code
        )
    items = list((await db.execute(items_stmt)).scalars())
    if not items:
        return []
    by_item: dict[int, list[TicketRefView]] = {}
    for item_id, ticket_id, title, status in (await db.execute(links_stmt)).all():
        by_item.setdefault(item_id, []).append(
            TicketRefView(
                id=ticket_id, key=format_ticket_key(ticket_id), title=title, status=status
            )
        )
    first_lines: dict[str, int] = {}
    for item in items:
        if item.spec_line is not None:
            prev = first_lines.get(item.section)
            if prev is None or item.spec_line < prev:
                first_lines[item.section] = item.spec_line
    items.sort(key=lambda i: spec_key(first_lines.get(i.section), i.code))
    return [_view(i, by_item.get(i.id, [])) for i in items]


def _check_scope(scope: object) -> str:
    if scope not in SCOPES:
        raise UnprocessableError("invalid_input", _SCOPE_DETAIL)
    return str(scope)


def _in_scope(views: Iterable[ItemView], scope: str) -> list[ItemView]:
    if scope == "all":
        return list(views)
    return [v for v in views if v.required]


def _pct(n: int, total: int) -> int:
    """floor(100 * n / total) in integer arithmetic; 0 when total is 0."""
    return (100 * n) // total if total else 0


def _counts(views: Sequence[ItemView]) -> CountsView:
    """D-07 over items already filtered to the scope: DROPPED items are out of `total` but in
    `by_status` and `dropped`; `linked` counts non-dropped items with a ticket not WONTFIX."""
    by_status = dict.fromkeys(TZ_STATUSES, 0)
    for v in views:
        by_status[v.status] += 1
    live = [v for v in views if v.status != "DROPPED"]
    total = len(live)
    linked = sum(1 for v in live if v.has_live_ticket)
    return CountsView(
        total=total,
        by_status=by_status,
        dropped=by_status["DROPPED"],
        linked=linked,
        done_pct=_pct(by_status["DONE"], total),
        linked_pct=_pct(linked, total),
    )


def _uncovered(view: ItemView) -> bool:
    return view.status != "DROPPED" and not view.has_live_ticket


# ── Reads ────────────────────────────────────────────────────────────────────


async def overview(db: AsyncSession, *, scope: str = "required") -> OverviewView:
    """Coverage overall and per section (D-07): every section that has items, in spec order,
    whatever the scope (with `item_count` and `optional_count`), the uncovered in-scope items and
    how many in-scope items' status differs from the suggestion. `scope` is required (the
    default, optional items left out) or all; anything else is 422 `invalid_input`."""
    scope = _check_scope(scope)
    views = await _load(db)
    in_scope = _in_scope(views, scope)
    grouped: dict[str, list[ItemView]] = {}
    for v in views:
        grouped.setdefault(v.section, []).append(v)
    sections = tuple(
        SectionView(
            code=code,
            title=section_title(code),
            item_count=len(rows),
            optional_count=sum(1 for r in rows if r.optional),
            counts=_counts(_in_scope(rows, scope)),
        )
        for code, rows in grouped.items()
    )
    return OverviewView(
        scope=scope,
        overall=_counts(in_scope),
        sections=sections,
        uncovered=tuple(v for v in in_scope if _uncovered(v)),
        differs_count=sum(1 for v in in_scope if v.suggestion_differs),
    )


async def list_items(
    db: AsyncSession,
    *,
    scope: str = "required",
    section: str | None = None,
    status: str | None = None,
    uncovered: bool = False,
    differs: bool = False,
    q: str | None = None,
) -> list[ItemView]:
    """Items in spec order (D-08), filtered by scope, section (any case; malformed is 422
    `invalid_input`, an unknown one matches nothing), status (one of the four, else 422
    `invalid_input`), uncovered only, suggestion differs only and `q`, a case-insensitive
    substring of the code or the text."""
    scope = _check_scope(scope)
    section_code = normalise_section(section) if section is not None else None
    if status is not None and status not in TZ_STATUSES:
        raise UnprocessableError("invalid_input", _STATUS_DETAIL)
    views = _in_scope(await _load(db), scope)
    if section_code is not None:
        views = [v for v in views if v.section == section_code]
    if status is not None:
        views = [v for v in views if v.status == status]
    if uncovered:
        views = [v for v in views if _uncovered(v)]
    if differs:
        views = [v for v in views if v.suggestion_differs]
    needle = (q or "").strip().casefold()
    if needle:
        views = [v for v in views if needle in v.code.casefold() or needle in v.text.casefold()]
    return views


async def get_item(db: AsyncSession, code: object) -> ItemView:
    """One item. 422 `invalid_tz_code` for a malformed code, 404 `not_found` for a well-formed
    one that does not exist."""
    key = normalise_code(code)
    views = await _load(db, code=key)
    if not views:
        raise NotFoundError("not_found", "No ТЗ item has that code.")
    return views[0]


async def items_for_tickets(
    db: AsyncSession, ticket_ids: Sequence[int]
) -> dict[int, list[TicketTzView]]:
    """The ТЗ items each ticket implements, in spec order (sections by their smallest
    `spec_line` over all items, then the number, then the code), keyed by ticket id; a ticket with
    no links is absent. One statement for the whole response (D-17), none for an empty list."""
    ids = list(dict.fromkeys(ticket_ids))
    if not ids:
        return {}
    first_line = (
        select(TzItem.section.label("section"), func.min(TzItem.spec_line).label("first_line"))
        .group_by(TzItem.section)
        .subquery()
    )
    stmt = (
        select(
            TicketTzLink.ticket_id,
            TzItem.code,
            TzItem.section,
            TzItem.text,
            TzItem.status,
            first_line.c.first_line,
        )
        .join(TzItem, TzItem.id == TicketTzLink.tz_item_id)
        .join(first_line, first_line.c.section == TzItem.section)
        .where(TicketTzLink.ticket_id.in_(ids))
    )
    rows = (await db.execute(stmt)).all()
    rows.sort(key=lambda r: spec_key(r.first_line, r.code))
    out: dict[int, list[TicketTzView]] = {}
    for r in rows:
        out.setdefault(r.ticket_id, []).append(
            TicketTzView(code=r.code, section=r.section, text=r.text, status=r.status)
        )
    return out


# ── Write ────────────────────────────────────────────────────────────────────


async def set_status(db: AsyncSession, *, actor: Actor, code: object, status: object) -> ItemView:
    """A lead sets one item's status (D-05). In this order: a member is 403 `forbidden`; a
    malformed code is 422 `invalid_tz_code`; an unknown one 404 `not_found`; a status other than
    NOT_STARTED, IN_PROGRESS, DONE or DROPPED 422 `invalid_input`. A change records who and when;
    the status the item already has writes nothing (last write wins, no revision)."""
    require_lead(actor)
    key = normalise_code(code)
    item = (await db.execute(select(TzItem).where(TzItem.code == key))).scalar_one_or_none()
    if item is None:
        raise NotFoundError("not_found", "No ТЗ item has that code.")
    if not isinstance(status, str) or status not in TZ_STATUSES:
        raise UnprocessableError("invalid_input", _STATUS_DETAIL)
    if item.status != status:
        now = datetime.now(UTC)
        item.status = status
        item.status_set_by = actor.id if isinstance(actor, User) else None
        item.status_set_at = now
        item.updated_at = now
        await db.flush()
    return await get_item(db, key)
