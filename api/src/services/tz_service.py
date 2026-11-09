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

`import_tz` is the ТЗ importer (TZ-01, TZ-03, D-04, D-11, D-12): one function previews and
applies, create-only. It creates the file's missing items and turns the `tz_refs` the roadmap
importer stored on `ticket_imports` into links, through `ticket_service.update_ticket(...,
notify=False)` (one TZ_CHANGE per touched ticket, nobody notified), and records each link it
made or found in `tz_link_imports`, so a link someone removed is never put back.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import (
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
)
from ..core.ticket_keys import format_ticket_key
from ..core.tz_codes import (
    MAX_TZ_REFS,
    TZ_STATUSES,
    code_key,
    normalise_code,
    normalise_section,
    section_of,
    spec_key,
    suggest_status,
    suggestion_differs,
)
from ..core.tz_sections import section_title
from ..models import Ticket, TicketImport, TicketTzLink, TzItem, TzLinkImport, User
from ..schemas.tz_import import (
    TzFile,
    TzImportItemCounts,
    TzImportItemRow,
    TzImportLinkCounts,
    TzImportLinkSkip,
    TzImportReport,
)
from . import roadmap_service, ticket_service
from .authz import Actor, is_lead, require_lead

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


# ── The ТЗ importer (TZ-01, TZ-03, D-04, D-11, D-12) ──────────────────────────

# The 422 `invalid_tz_file` detail; the REST adapter uses it for a body that is not JSON.
INVALID_FILE_DETAIL = "This file doesn't match the ТЗ format."


def _invalid_file(errors: list[dict[str, str]]) -> UnprocessableError:
    return UnprocessableError(
        "invalid_tz_file",
        INVALID_FILE_DETAIL,
        extra={"errors": errors[: roadmap_service.MAX_IMPORT_ERRORS]},
    )


def _crediting_lead(actor: Actor, lead: User | None) -> User:
    """The user the import's links and events are credited to (the `_reporter_of` rule): the
    actor when it is a user (REST), else the CLI's `--as` user; an active non-system lead, by the
    `is_system` flag, never by name."""
    user = actor if isinstance(actor, User) else lead
    if user is None or user.is_system or not is_lead(user):
        raise ForbiddenError("forbidden", "Only an active lead can import the ТЗ.")
    return user


@dataclass(frozen=True)
class _FileItem:
    code: str
    section: str
    text: str
    optional: bool
    spec_line: int | None


def _check_items(parsed: TzFile) -> tuple[list[_FileItem], list[dict[str, str]]]:
    """The semantic checks the model cannot make: each id a ТЗ code, its section the code's middle
    segment, no code twice after normalising, no text that is only spaces. Error messages never
    carry document text (a code is echoed only once it is a valid code)."""
    items: list[_FileItem] = []
    errors: list[dict[str, str]] = []
    seen: dict[str, int] = {}
    for i, raw in enumerate(parsed.tz_requirements):
        path = f"tz_requirements[{i}]"
        ok = True
        try:
            code = normalise_code(raw.id)
        except UnprocessableError as e:
            errors.append({"path": f"{path}.id", "message": e.detail})
            code, ok = "", False
        if code:
            try:
                section = normalise_section(raw.section)
            except UnprocessableError:
                section = ""
            if section != section_of(code):
                errors.append(
                    {
                        "path": f"{path}.section",
                        "message": f"section must be {section_of(code)}, the middle of the id.",
                    }
                )
                ok = False
            if code in seen:
                errors.append(
                    {
                        "path": f"{path}.id",
                        "message": f"{code} is also tz_requirements[{seen[code]}].",
                    }
                )
                ok = False
            else:
                seen[code] = i
        if not raw.text.strip():
            errors.append({"path": f"{path}.text", "message": "text is empty."})
            ok = False
        if ok:
            items.append(
                _FileItem(
                    code=code,
                    section=section_of(code),
                    # Stored and served exactly as the file has it: never trimmed or rewritten.
                    text=raw.text,
                    optional=raw.optional,
                    spec_line=raw.spec_line,
                )
            )
    return items, errors


def _differs(stored: TzItem, item: _FileItem) -> list[str]:
    fields = []
    # No `section`: both sides are always `section_of(code)` for the matched code (the file's is
    # checked against it, and only the importer writes a stored one), so it can never differ.
    if stored.text != item.text:
        fields.append("text")
    if bool(stored.optional) != item.optional:
        fields.append("optional")
    if stored.spec_line != item.spec_line:
        fields.append("spec_line")
    return fields


def _spec_ordered(items: list[_FileItem]) -> list[_FileItem]:
    first_lines: dict[str, int] = {}
    for item in items:
        if item.spec_line is not None:
            prev = first_lines.get(item.section)
            if prev is None or item.spec_line < prev:
                first_lines[item.section] = item.spec_line
    return sorted(items, key=lambda i: spec_key(first_lines.get(i.section), i.code))


# Order: role (403), the crediting lead (403: an active lead, never the system user), size (413
# `payload_too_large`), the strict file model, then the semantic checks (422 `invalid_tz_file`
# with `errors` [{path, message}], at most 50, never echoing document text), classification, and
# only with `apply` the writes: the new items, then each touched ticket's links through
# `ticket_service.update_ticket(..., notify=False)`, then the `tz_link_imports` rows.
#
# Create-only (D-11): an existing item is never changed (`differs` is informational), whatever
# its status, who set it, or its text. Links (D-04, RESEARCH Q5): every ticket the roadmap
# importer made (`ticket_imports` with `source == IMPORT_SOURCE`, ticket not deleted) and each
# of its stored refs, normalised (a malformed ref is a warning naming the ticket only, never the
# ref) and resolved against the stored codes plus the codes this file creates (an unknown code is
# a warning naming the ticket and the code). Then, for each (ticket, item):
# - a `tz_link_imports` row and the link → `already`;
# - the row (of any import row on that ticket) and no link → `skipped_removed`, never re-added
#   (someone removed it);
# - no row and the link (someone linked it by hand) → `already`, and the row is recorded;
# - neither → `add`, and the row is recorded.
# A ticket the adds would take over `MAX_TZ_REFS` links gets only as many as fit, in the file's
# order, with a warning naming the rest; no row is recorded for those, so a later import can add
# them once there is room (RESEARCH Pattern 6, Pitfall 4). A preview writes nothing at all.
async def import_tz(
    db: AsyncSession,
    *,
    actor: Actor,
    document: Any,
    apply: bool = False,
    lead: User | None = None,
    document_bytes: int | None = None,
) -> TzImportReport:
    """A lead previews or applies the ТЗ part of the roadmap file (TZ-01, TZ-03). Only flushes."""
    require_lead(actor)
    lead = _crediting_lead(actor, lead)
    size = document_bytes
    measured = "The ТЗ file"  # the caller measured it (the CLI: the file on disk or stdin)
    if size is None:
        dumped = json.dumps(document, ensure_ascii=False, separators=(",", ":"), default=str)
        size = len(dumped.encode())
        measured = "The ТЗ document, as compact JSON,"
    if size > roadmap_service.MAX_DOCUMENT_BYTES:
        raise PayloadTooLargeError(
            "payload_too_large", f"{measured} is over {roadmap_service.DOCUMENT_CAP_TEXT}."
        )
    try:
        parsed = TzFile.model_validate(document)
    except PydanticValidationError as e:
        raise _invalid_file(
            [
                {"path": roadmap_service._error_path(err["loc"]), "message": str(err["msg"])}
                for err in e.errors(include_input=False)
            ]
        ) from None
    file_items, errors = _check_items(parsed)
    if errors:
        raise _invalid_file(errors)
    file_items = _spec_ordered(file_items)

    # ── Items: by code against the stored ones ──
    stored = {i.code: i for i in (await db.execute(select(TzItem))).scalars()}
    item_rows: list[TzImportItemRow] = []
    to_create: list[_FileItem] = []
    for item in file_items:
        existing = stored.get(item.code)
        if existing is None:
            to_create.append(item)
            item_rows.append(TzImportItemRow(code=item.code, action="create", fields=[]))
            continue
        fields = _differs(existing, item)
        action = "differs" if fields else "unchanged"
        item_rows.append(TzImportItemRow(code=item.code, action=action, fields=fields))
    known_codes = set(stored) | {i.code for i in to_create}

    # ── Links: three statements (the imported tickets, their links, the provenance rows) ──
    imports = (
        await db.execute(
            select(TicketImport.id, TicketImport.ticket_id, TicketImport.tz_refs)
            .where(
                TicketImport.source == roadmap_service.IMPORT_SOURCE,
                TicketImport.ticket_id.is_not(None),
            )
            .order_by(TicketImport.ticket_id, TicketImport.id)
        )
    ).all()
    current: dict[int, list[str]] = {}
    for ticket_id, code in (
        await db.execute(
            select(TicketTzLink.ticket_id, TzItem.code).join(
                TzItem, TzItem.id == TicketTzLink.tz_item_id
            )
        )
    ).all():
        current.setdefault(ticket_id, []).append(code)
    recorded: set[tuple[int, str]] = set(
        (
            await db.execute(
                select(TzLinkImport.ticket_import_id, TzItem.code).join(
                    TzItem, TzItem.id == TzLinkImport.tz_item_id
                )
            )
        )
        .tuples()
        .all()
    )

    # Per ticket, not per `ticket_imports` row: nothing makes `ticket_imports.ticket_id` unique,
    # so two rows may name one ticket. Their adds merge into one list (one `update_ticket`, one
    # `TZ_CHANGE`), an earlier row's adds count as linked and against the room of a later one,
    # and a link removed after any row recorded it is never put back by another row. Every
    # (import row, known code) pair counts once, under `add`, `already` or `skipped_removed`,
    # unless the 30-link cap leaves it out (a warning names it); `link_skips` and the warnings
    # name each ticket and code once, however many rows name it (R2 IN-03).
    ticket_of = {import_id: ticket_id for import_id, ticket_id, _ in imports}
    recorded_on_ticket = {
        (ticket_of[import_id], code) for import_id, code in recorded if import_id in ticket_of
    }
    add = already = skipped_removed = 0
    skipped_pairs: set[tuple[int, str]] = set()
    to_link: dict[int, list[str]] = {}  # ticket id → codes to add, in the file's order
    to_record: list[tuple[int, str]] = []  # (ticket_imports.id, code)
    # Per ticket, for the warnings: the distinct malformed refs, unknown and left-out codes.
    malformed: dict[int, set[str]] = {}
    unknown: dict[int, set[str]] = {}
    left_out: dict[int, set[str]] = {}
    for import_id, ticket_id, refs in imports:
        pending = to_link.setdefault(ticket_id, [])
        linked = set(current.get(ticket_id, [])) | set(pending)
        codes: list[str] = []
        for ref in refs if isinstance(refs, list) else [refs]:
            try:
                code = normalise_code(ref)
            except UnprocessableError:
                malformed.setdefault(ticket_id, set()).add(repr(ref))
                continue
            if code not in known_codes:
                unknown.setdefault(ticket_id, set()).add(code)
                continue
            if code not in codes:
                codes.append(code)
        adds: list[str] = []
        for code in codes:
            has_row = (import_id, code) in recorded
            if code in linked:
                already += 1
                if not has_row:
                    to_record.append((import_id, code))
            elif (ticket_id, code) in recorded_on_ticket:
                skipped_removed += 1
                skipped_pairs.add((ticket_id, code))
            else:
                adds.append(code)
        room = max(0, MAX_TZ_REFS - len(linked))
        if len(adds) > room:
            left_out.setdefault(ticket_id, set()).update(adds[room:])
            adds = adds[:room]
        if adds:
            add += len(adds)
            pending.extend(adds)
            to_record.extend((import_id, c) for c in adds)
    warnings: list[str] = []
    for ticket_id in to_link:  # every ticket, in ticket order
        key = format_ticket_key(ticket_id)
        if n := len(malformed.get(ticket_id, ())):
            what = "a ТЗ ref that is not" if n == 1 else f"{n} ТЗ refs that are not"
            warnings.append(f"{key}: {what} a ТЗ code; skipped.")
        if codes_ := unknown.get(ticket_id):
            warnings.append(
                f"{key}: no ТЗ item has the code {', '.join(sorted(codes_, key=code_key))}; "
                "not linked."
            )
        if rest := left_out.get(ticket_id):
            warnings.append(
                f"{key}: would go over {MAX_TZ_REFS} ТЗ links; "
                f"{', '.join(sorted(rest, key=code_key))} not linked."
            )
    link_skips = [
        TzImportLinkSkip(ticket_key=format_ticket_key(ticket_id), code=code)
        for ticket_id, code in sorted(skipped_pairs, key=lambda p: (p[0], code_key(p[1])))
    ]
    to_link = {ticket_id: adds for ticket_id, adds in to_link.items() if adds}

    if apply:
        now = datetime.now(UTC)
        for item in to_create:
            db.add(
                TzItem(
                    code=item.code,
                    section=item.section,
                    text=item.text,
                    optional=item.optional,
                    spec_line=item.spec_line,
                    status="NOT_STARTED",
                    created_at=now,
                    updated_at=now,
                )
            )
        await db.flush()
        if to_link:
            tickets = {
                t.id: t
                for t in (
                    await db.execute(select(Ticket).where(Ticket.id.in_(list(to_link))))
                ).scalars()
            }
            for ticket_id, adds in to_link.items():
                await ticket_service.update_ticket(
                    db,
                    actor=lead,
                    ticket=tickets[ticket_id],
                    patch={"tz_refs": [*current.get(ticket_id, []), *adds]},
                    notify=False,  # 110 tickets must not ring 110 bells (T-05.3-19)
                )
        if to_record:
            ids = dict((await db.execute(select(TzItem.code, TzItem.id))).tuples().all())
            for import_id, code in to_record:
                db.add(
                    TzLinkImport(ticket_import_id=import_id, tz_item_id=ids[code], imported_at=now)
                )
        await db.flush()

    return TzImportReport(
        applied=apply,
        items=TzImportItemCounts(
            create=len(to_create),
            unchanged=sum(1 for r in item_rows if r.action == "unchanged"),
            differs=sum(1 for r in item_rows if r.action == "differs"),
        ),
        item_rows=item_rows,
        links=TzImportLinkCounts(add=add, already=already, skipped_removed=skipped_removed),
        link_skips=link_skips,
        tickets_touched=len(to_link),
        warnings=warnings,
    )
