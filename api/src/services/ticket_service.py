"""Ticket CRUD + auto-watch + event fan-out.

`update_ticket` accepts the system actor (`SYSTEM`, recorded as `actor_id` NULL) for cycle
carry-over. A `cycle_id` key in the patch is the only way to move a ticket between cycles; it is
not an editable field (`TicketPatch` / `BulkPatchItem` never carry it), and only `cycle_service`
passes it, together with `cycle_reason`.

The one implicit cycle write besides carry-over (D-22): a status change into IN_PROGRESS, here or
at creation, adds the ticket to the active cycle through `cycle_service.auto_add`.
`cycle_service` imports this module, so it is imported inside the functions that need it.

Ticket ids (and so `UL-n` keys) are never reused: `create_ticket` assigns the id explicitly from
the `ticket_key_watermark` row (CR-GAP-01, migration 0010), so deleting the newest ticket does not
free its key for the next one.

A ticket's roadmap phase (`phase_id`, Phase 5.2 D-05) is an ordinary field any member who may edit
the ticket may set or clear, but it is not in the generic field loop: every real move writes one
`PHASE_CHANGE` event `{from, to}` with phase numbers (not ids), with the ordinary edit audience.
A ticket created in a phase writes one `PHASE_CHANGE {from: null, to: <num>}` right after its
`CREATE`, with no notification of its own (the CREATE already told the audience: one bell per new ticket).
A phase id that names no phase is 422 `unknown_phases` before anything is written.

A ticket's ТЗ items (`tz_refs`, Phase 5.3 D-10) are a whole list any member who may edit the
ticket may set; links live in `ticket_tz_links` and change only here. Every real change writes one
`TZ_CHANGE` event `{added, removed}` with codes sorted by `code_key`, with the ordinary edit
audience; an equal set (any order or case) writes nothing. A ticket created with `tz_refs` writes
one `TZ_CHANGE {added, removed: []}` after its CREATE (and PHASE_CHANGE), with no notification of
its own, as for the phase. The codes are checked before any write
(`invalid_tz_code`, `invalid_tz_refs`, `unknown_tz_items`). A link change never touches an item's
lead-set status, and a links-only change leaves the ticket's `updated_at` as it was (like an
assignee change). This module reads `TzItem` / `TicketTzLink` through the models and never imports
the ТЗ service, which imports this one (the ТЗ importer).

A ticket's dependencies (`depends_on`, Phase 9 D-01, D-04, D-06) are the whole list of tickets it
needs; links live in `ticket_links` and change only here (`test_layering.py` locks it). Unlike
every other field, only an actor who may assign others (SYSTEM, an active lead, a sub-lead) may
change them: `authz.ensure_dependency_change_allowed` runs after the adapter loaded the ticket and
before any write or `ensure_current`, comparing sets, so an equal list (any order or form) is never
refused. Parsing comes first because the sets must be compared, so a malformed key is 422
`invalid_ticket_key` even for a plain member. Every real change writes one `DEPENDENCY_CHANGE`
event `{added, removed}` (ticket keys sorted by id) on the needing ticket only, always with
`notify=False` (D-04: nothing notifies about links); an equal set writes nothing. A links-only
change leaves the ticket's `updated_at` as it was. This module never imports the dependency read
service.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.cycle_calendar import cycle_key
from ..core.dep_graph import MAX_DEPENDENCIES, find_cycle
from ..core.enums import CLOSED_STATUSES
from ..core.errors import BadRequestError, NotFoundError, UnprocessableError
from ..core.ticket_keys import format_ticket_key, parse_ticket_ref
from ..core.tz_codes import MAX_TZ_REFS, code_key, normalise_code
from ..models import (
    ActivityEvent,
    Cycle,
    Phase,
    Ticket,
    TicketAssignee,
    TicketLink,
    TicketTzLink,
    TzItem,
    User,
    Watcher,
)
from .authz import (
    Actor,
    SystemActor,
    ensure_assignment_allowed,
    ensure_dependency_change_allowed,
)
from .event_logger import log_event


async def get_ticket_by_ref(db: AsyncSession, ref: str | int) -> Ticket:
    """Resolve `UL-42`, `42`, `#42` or 42 to the ticket (D-02).

    A malformed ref raises 422 `invalid_ticket_key`; a valid key for a missing ticket raises 404
    `not_found`, never `invalid_ticket_key`.
    """
    ticket_id = parse_ticket_ref(ref)
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise NotFoundError("not_found", f"Ticket {format_ticket_key(ticket_id)} not found.")
    return ticket


async def _add_watcher(db: AsyncSession, *, user_id: int, ticket_id: int) -> None:
    exists = await db.execute(
        select(Watcher).where(Watcher.user_id == user_id, Watcher.ticket_id == ticket_id)
    )
    if exists.scalar_one_or_none() is None:
        db.add(Watcher(user_id=user_id, ticket_id=ticket_id))


async def _set_assignees(
    db: AsyncSession, *, ticket: Ticket, user_ids: list[int]
) -> tuple[set[int], set[int]]:
    """Replace the ticket's assignees with `user_ids`. Returns (added, removed) user-id sets."""
    result = await db.execute(
        select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == ticket.id)
    )
    current = set(result.scalars().all())
    desired = set(user_ids)
    added = desired - current
    removed = current - desired
    if removed:
        await db.execute(
            delete(TicketAssignee).where(
                TicketAssignee.ticket_id == ticket.id, TicketAssignee.user_id.in_(removed)
            )
        )
    now = datetime.now(UTC)
    for uid in added:
        db.add(TicketAssignee(ticket_id=ticket.id, user_id=uid, created_at=now))
    return added, removed


async def _check_assignable(db: AsyncSession, user_ids: set[int]) -> None:
    """400 `invalid_assignees` unless every id names an active person (never the built-in GitHub
    account, D-18). Callers pass only the ids being added (WR-01): an id already on the ticket
    stays allowed after its user was deactivated, since deactivation keeps assignments and
    `assignees` replaces the whole list, so a member who changes only themselves sends it back.
    """
    if not user_ids:
        return
    found = set(
        (
            await db.execute(
                select(User.id).where(
                    User.id.in_(user_ids), User.is_active.is_(True), User.is_system.is_(False)
                )
            )
        )
        .scalars()
        .all()
    )
    missing = user_ids - found
    if missing:
        raise BadRequestError(
            "invalid_assignees", f"Invalid or inactive assignees: {sorted(missing)}"
        )


# CR-GAP-01: one statement raises the watermark past both its own value and the highest id in
# `tickets` (a restore or a hand-inserted row can never collide) and returns the new id. It seeds
# the row if it is missing (a `create_all` test DB). It runs inside the create transaction, which
# is BEGIN IMMEDIATE, so concurrent creates serialise and never get the same id.
_NEXT_TICKET_ID = text(
    "INSERT INTO ticket_key_watermark (id, high_water) "
    "VALUES (1, (SELECT COALESCE(MAX(id), 0) FROM tickets) + 1) "
    "ON CONFLICT (id) DO UPDATE SET "
    "high_water = MAX(high_water, (SELECT COALESCE(MAX(id), 0) FROM tickets)) + 1 "
    "RETURNING high_water"
)


async def _next_ticket_id(db: AsyncSession) -> int:
    """The id for a new ticket: never one that was ever handed out before, even if that ticket
    was deleted, so a `UL-n` key is never reused (D-01)."""
    return int((await db.execute(_NEXT_TICKET_ID)).scalar_one())


# Label policy (WR-API-02, WR-R2-01): labels reach every teammate's AI client in every list row,
# so a ticket takes at most LABELS_MAX labels of 1..LABEL_MAX_LEN characters (the schemas trim,
# drop blanks and dedupe first, and apply only a loose hard cap). Create enforces the policy on
# the whole list. A patch is judged against what the ticket already has, so a ticket stored over
# the limits before they existed can still be edited down: the new list may not be longer than
# max(LABELS_MAX, current count), and only labels the ticket did not already have must meet the
# length rule. REST, bulk and MCP all reach this through create_ticket / update_ticket.
LABELS_MAX = 20
LABEL_MAX_LEN = 50


def check_labels(new: list[str], current: Any = None) -> None:
    """Raise 422 `invalid_labels` if `new` breaks the label policy. `current` is the ticket's
    stored labels for a patch (None, or anything that is not a list, means "none")."""
    kept = {str(x).strip() for x in current} if isinstance(current, list) else set()
    limit = max(LABELS_MAX, len(kept))
    if len(new) > limit:
        raise UnprocessableError(
            code="invalid_labels",
            detail=f"A ticket can have at most {LABELS_MAX} labels; this change would leave "
            f"{len(new)}.",
        )
    if any(len(label) > LABEL_MAX_LEN for label in new if label not in kept):
        raise UnprocessableError(
            code="invalid_labels",
            detail=f"A label can be at most {LABEL_MAX_LEN} characters long.",
        )


async def create_ticket(
    db: AsyncSession,
    *,
    actor: User,
    title: str,
    body_md: str,
    area: str,
    status: str,
    priority: str,
    type: str,
    assignees: list[int],
    labels: list[str],
    due_date: Any,
    phase_id: int | None = None,
    tz_refs: list[Any] | None = None,
    depends_on: list[Any] | None = None,
) -> Ticket:
    # D-01/D-13: before any check that writes or takes an id, so a refused create consumes no
    # ticket id. A plain member may create a ticket only for themselves or for nobody. The rule
    # comes before the assignees are looked up (IN-01: 403 before 400 for a member naming anyone
    # else), then every id must name an active person (400 `invalid_assignees`).
    ensure_assignment_allowed(actor, (), assignees)
    # Phase 9 D-01: likewise before any id is taken; only a non-empty list needs the right.
    dependency_ids = _parse_dependency_refs(depends_on or [])
    ensure_dependency_change_allowed(actor, (), dependency_ids)
    await _check_assignable(db, set(assignees))
    check_labels(labels)
    await _check_phase_exists(db, phase_id)
    # Before the insert, so a refused list writes no ticket and takes no id (D-10).
    tz_items = await _resolve_tz_refs(db, tz_refs or [])
    # D-06: the cap and the targets before the insert too. A new ticket has no id and nothing
    # needs it yet, so it can neither need itself nor close a loop.
    await _check_dependencies(db, ticket_id=None, wanted=dependency_ids, added=dependency_ids)
    ticket = Ticket(
        id=await _next_ticket_id(db),
        title=title,
        body_md=body_md,
        area=area,
        status=status,
        priority=priority,
        type=type,
        reporter_id=actor.id,
        labels=labels,
        due_date=due_date,
        phase_id=phase_id,
        closed_at=datetime.now(UTC) if status in CLOSED_STATUSES else None,
    )
    db.add(ticket)
    await db.flush()

    # Assignees
    now = datetime.now(UTC)
    deduped = list(dict.fromkeys(assignees))
    for uid in deduped:
        db.add(TicketAssignee(ticket_id=ticket.id, user_id=uid, created_at=now))

    # Auto-watch: reporter + every assignee (minus duplicates)
    await _add_watcher(db, user_id=actor.id, ticket_id=ticket.id)
    for uid in deduped:
        if uid != actor.id:
            await _add_watcher(db, user_id=uid, ticket_id=ticket.id)
    await db.flush()
    await db.refresh(ticket, attribute_names=["assignees"])

    await log_event(
        db,
        ticket=ticket,
        actor_id=actor.id,
        kind="CREATE",
        payload={"title": title, "assignees": deduped},
    )
    if phase_id is not None:  # WR-03: the history names the phase the ticket started in
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind="PHASE_CHANGE",
            payload={"from": None, "to": await _phase_num_of(db, phase_id)},
            notify=False,  # CREATE already told the audience; one bell per new ticket
        )
    if tz_items:  # D-10: the history names the ТЗ items the ticket started with
        added, removed = await _set_tz_links(db, ticket=ticket, items=tz_items, actor_id=actor.id)
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind="TZ_CHANGE",
            payload={"added": added, "removed": removed},
            notify=False,  # CREATE already told the audience; one bell per new ticket
        )
    if dependency_ids:  # Phase 9 D-06: the history names the tickets it started needing
        added, removed = await _set_dependency_links(
            db, ticket=ticket, wanted=dependency_ids, actor_id=actor.id
        )
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor.id,
            kind="DEPENDENCY_CHANGE",
            payload={"added": added, "removed": removed},
            notify=False,  # D-04: nothing notifies about links
        )
    if status == "IN_PROGRESS":  # D-22: started work joins the active cycle
        from . import cycle_service

        active = await cycle_service.ensure_current(db)
        await cycle_service.auto_add(db, actor=actor, ticket=ticket, active=active)
    return ticket


_EDITABLE_FIELDS = {"title", "body_md", "area", "status", "priority", "type", "labels", "due_date"}

_KIND_FOR_FIELD = {
    "status": "STATUS_CHANGE",
    "area": "AREA_CHANGE",
    "priority": "PRIORITY_CHANGE",
    "type": "TYPE_CHANGE",
    "labels": "LABEL_CHANGE",
}


async def _cycle_key_of(db: AsyncSession, cycle_id: int | None) -> str | None:
    if cycle_id is None:
        return None
    cycle = await db.get(Cycle, cycle_id)
    return cycle_key(cycle.iso_year, cycle.iso_week) if cycle is not None else None


async def _check_phase_exists(db: AsyncSession, phase_id: int | None) -> None:
    """422 `unknown_phases` (with `ids`) for a phase id no phase has; None means no phase."""
    if phase_id is not None and await db.get(Phase, phase_id) is None:
        raise UnprocessableError(
            "unknown_phases", "That phase does not exist.", extra={"ids": [phase_id]}
        )


async def _phase_num_of(db: AsyncSession, phase_id: int | None) -> str | None:
    if phase_id is None:
        return None
    phase = await db.get(Phase, phase_id)
    return phase.num if phase is not None else None


async def _resolve_tz_refs(db: AsyncSession, raw: list[Any]) -> list[TzItem]:
    """The ТЗ items a `tz_refs` list names (D-10), checked before any write: every element must
    be a code (422 `invalid_tz_code`, see `normalise_code`), duplicates after normalising merge,
    more than `MAX_TZ_REFS` distinct codes is 422 `invalid_tz_refs`, and codes no item has are 422
    `unknown_tz_items` with `codes` sorted by `code_key`. A DROPPED item may be linked."""
    codes = list(dict.fromkeys(normalise_code(x) for x in raw))
    if len(codes) > MAX_TZ_REFS:
        raise UnprocessableError(
            "invalid_tz_refs", f"A ticket can link at most {MAX_TZ_REFS} ТЗ items."
        )
    if not codes:
        return []
    found = {
        item.code: item
        for item in (await db.execute(select(TzItem).where(TzItem.code.in_(codes)))).scalars()
    }
    missing = sorted((c for c in codes if c not in found), key=code_key)
    if missing:
        raise UnprocessableError(
            "unknown_tz_items",
            f"Some ТЗ items do not exist: {', '.join(missing)}.",
            extra={"codes": missing},
        )
    return [found[c] for c in codes]


async def _set_tz_links(
    db: AsyncSession, *, ticket: Ticket, items: list[TzItem], actor_id: int | None
) -> tuple[list[str], list[str]]:
    """Replace the ticket's ТЗ links with `items`. Returns the added and removed codes, each
    sorted by `code_key`; both empty when the set is unchanged (nothing written)."""
    rows = (
        await db.execute(
            select(TzItem.id, TzItem.code)
            .join(TicketTzLink, TicketTzLink.tz_item_id == TzItem.id)
            .where(TicketTzLink.ticket_id == ticket.id)
        )
    ).all()
    current = {item_id: code for item_id, code in rows}
    desired = {item.id: item.code for item in items}
    removed_ids = set(current) - set(desired)
    added_ids = set(desired) - set(current)
    if removed_ids:
        await db.execute(
            delete(TicketTzLink).where(
                TicketTzLink.ticket_id == ticket.id, TicketTzLink.tz_item_id.in_(removed_ids)
            )
        )
    now = datetime.now(UTC)
    for item_id in added_ids:
        db.add(
            TicketTzLink(
                ticket_id=ticket.id, tz_item_id=item_id, created_at=now, created_by=actor_id
            )
        )
    if added_ids:
        await db.flush()
    return (
        sorted((desired[i] for i in added_ids), key=code_key),
        sorted((current[i] for i in removed_ids), key=code_key),
    )


def _parse_dependency_refs(raw: list[Any]) -> list[int]:
    """The ticket ids a `depends_on` list names, deduplicated in order. Every element goes
    through `parse_ticket_ref`, the only parser (422 `invalid_ticket_key`)."""
    return list(dict.fromkeys(parse_ticket_ref(x) for x in raw))


async def _dependency_ids(db: AsyncSession, ticket_id: int) -> set[int]:
    """The ids of the tickets `ticket_id` needs, as stored."""
    rows = await db.execute(
        select(TicketLink.depends_on_id).where(TicketLink.ticket_id == ticket_id)
    )
    return set(rows.scalars())


async def ensure_dependency_patch_allowed(
    db: AsyncSession, *, actor: User | SystemActor, ticket: Ticket, depends_on: list[Any]
) -> tuple[list[int] | None, set[int]]:
    """The rights part of a `depends_on` patch (Phase 9 D-01): parse the list (422
    `invalid_ticket_key`; the sets must be compared), compare it with the stored set and refuse a
    real change by anyone but SYSTEM, a lead or a sub-lead (403 `forbidden`). An equal set is
    never refused. Answers the wanted ids (None for an equal set) and the stored ones.

    `update_ticket` runs it right after the assignment rule, before any other field's check
    (WR-02). MCP `update_ticket` calls it before it resolves its `phase` argument, so a plain
    member's refusal never depends on another argument there either."""
    wanted = _parse_dependency_refs(depends_on)
    current = await _dependency_ids(db, ticket.id)
    if set(wanted) == current:
        return None, current
    ensure_dependency_change_allowed(actor, current, wanted)
    return wanted, current


async def dependency_edges(db: AsyncSession) -> dict[int, list[int]]:
    """Every stored link as adjacency `ticket_id → [depends_on_id, …]`, each list sorted by id,
    in one SELECT. The loop check uses it; readers outside this module (the backfill) get the
    stored links through it, so they never name the link model."""
    edges: dict[int, list[int]] = {}
    for ticket_id, depends_on_id in (
        await db.execute(
            select(TicketLink.ticket_id, TicketLink.depends_on_id).order_by(
                TicketLink.ticket_id, TicketLink.depends_on_id
            )
        )
    ).all():
        edges.setdefault(ticket_id, []).append(depends_on_id)
    return edges


async def dependency_removals(db: AsyncSession) -> dict[int, set[int]]:
    """Every link someone ever removed, as `ticket_id → {depends_on_id, …}`: each key a
    `DEPENDENCY_CHANGE` event on that ticket listed in `removed`. The backfill skips these pairs,
    so a re-run never brings back a link a lead took away (WR-03). One SELECT; a malformed key in
    an old payload is ignored."""
    removed: dict[int, set[int]] = {}
    for ticket_id, payload in (
        await db.execute(
            select(ActivityEvent.ticket_id, ActivityEvent.payload_json).where(
                ActivityEvent.kind == "DEPENDENCY_CHANGE"
            )
        )
    ).all():
        keys = (payload or {}).get("removed") if isinstance(payload, dict) else None
        for ref in keys if isinstance(keys, list) else ():
            try:
                dep = parse_ticket_ref(ref)
            except UnprocessableError:
                continue
            removed.setdefault(ticket_id, set()).add(dep)
    return removed


async def _check_dependencies(
    db: AsyncSession, *, ticket_id: int | None, wanted: list[int], added: list[int]
) -> None:
    """Refuse a dependency list before any write (D-06, D-15), in this order: the ticket itself
    is 422 `dependency_self`; more than `MAX_DEPENDENCIES` distinct tickets is 422
    `too_many_dependencies` (before any target is looked up); an added id no ticket has is 422
    `unknown_ticket_keys` with `keys` sorted by id; a link that closes a loop is 422
    `dependency_cycle` with `path`, the loop's keys in dependency order. `ticket_id` is None for a
    ticket being created (it has no id yet, and nothing needs it).

    The loop check is modelled on `roadmap_service._check_links`: every stored edge, with this
    ticket's own edges replaced by the new list, is searched from this ticket. The stored graph is
    acyclic, so a loop can only run through the edited ticket. It runs inside the request's
    BEGIN IMMEDIATE transaction, so concurrent writers serialise, and earlier items of a bulk
    patch are already flushed (T-09-02)."""
    if ticket_id is not None and ticket_id in wanted:
        raise UnprocessableError("dependency_self", "A ticket can't need itself.")
    if len(wanted) > MAX_DEPENDENCIES:
        raise UnprocessableError(
            "too_many_dependencies",
            f"A ticket can need at most {MAX_DEPENDENCIES} other tickets.",
        )
    if added:
        found = set(
            (await db.execute(select(Ticket.id).where(Ticket.id.in_(added)))).scalars().all()
        )
        missing = [format_ticket_key(i) for i in sorted(set(added) - found)]
        if missing:
            raise UnprocessableError(
                "unknown_ticket_keys",
                f"Some tickets do not exist: {', '.join(missing)}.",
                extra={"keys": missing},
            )
    if ticket_id is not None and added:
        edges = await dependency_edges(db)
        edges[ticket_id] = sorted(wanted)
        loop = find_cycle(edges, ticket_id)
        if loop is not None:
            path = [format_ticket_key(i) for i in loop]
            raise UnprocessableError(
                "dependency_cycle",
                f"That makes tickets wait on each other in a loop: {' → '.join(path)}.",
                extra={"path": path},
            )


async def _set_dependency_links(
    db: AsyncSession, *, ticket: Ticket, wanted: list[int], actor_id: int | None
) -> tuple[list[str], list[str]]:
    """Replace the tickets `ticket` needs with `wanted`. Returns the added and removed keys, each
    sorted by id; both empty when the set is unchanged (nothing written). The only code in the
    app that writes `ticket_links`."""
    current = await _dependency_ids(db, ticket.id)
    desired = set(wanted)
    removed_ids = current - desired
    added_ids = desired - current
    if removed_ids:
        await db.execute(
            delete(TicketLink).where(
                TicketLink.ticket_id == ticket.id, TicketLink.depends_on_id.in_(removed_ids)
            )
        )
    now = datetime.now(UTC)
    for dep_id in sorted(added_ids):
        db.add(
            TicketLink(
                ticket_id=ticket.id, depends_on_id=dep_id, created_at=now, created_by=actor_id
            )
        )
    if added_ids:
        await db.flush()
    return (
        [format_ticket_key(i) for i in sorted(added_ids)],
        [format_ticket_key(i) for i in sorted(removed_ids)],
    )


async def update_ticket(
    db: AsyncSession,
    *,
    actor: Actor,
    ticket: Ticket,
    patch: dict[str, Any],
    cycle_reason: str | None = None,
    event_extra: dict[str, Any] | None = None,
    notify: bool = True,
) -> Ticket:
    """Apply a patch dict, write one ActivityEvent per changed field, fan out notifications.

    Non-trivial behaviors:
    - Status transitions into CLOSED_STATUSES set closed_at; out of them clear it.
    - Assignee changes auto-watch the added assignees; emit a single ASSIGNEE_CHANGE event.
    - A `cycle_id` key moves the ticket between cycles and writes one CYCLE_CHANGE event
      `{from, to, reason: cycle_reason}` with cycle keys. Only `reason == "plan"` notifies;
      carry_over and auto_add never do (D-13, D-22). Called only by cycle_service.
    - A `phase_id` key moves the ticket between roadmap phases (None: out of any phase) and
      writes one PHASE_CHANGE event `{from, to}` with phase numbers, notifying like any edit.
      An unknown phase id is 422 `unknown_phases` before any write; the same phase writes nothing.
    - A `tz_refs` key replaces the ticket's ТЗ links with the codes it names (D-10) and writes
      one TZ_CHANGE event `{added, removed}` (codes sorted by `code_key`), notifying like any
      edit. Bad codes (`invalid_tz_code`, `invalid_tz_refs`, `unknown_tz_items`) are 422 before
      any write; the same set writes nothing. The ticket's `updated_at` is not touched by it.
    - A `depends_on` key replaces the tickets this one needs (Phase 9 D-06) and writes one
      DEPENDENCY_CHANGE event `{added, removed}` (keys sorted by id), never notifying (D-04, even
      when `notify` is true). A real change needs SYSTEM, a lead or a sub-lead (403 `forbidden`,
      D-01); bad lists (`invalid_ticket_key`, `dependency_self`, `too_many_dependencies`,
      `unknown_ticket_keys`, `dependency_cycle`) are 422 before any write; the same set writes
      nothing and is never refused. `updated_at` is kept.
    - A status change into IN_PROGRESS (from any other status) adds the ticket to the active
      cycle (`cycle_service.auto_add`, D-22). No other transition does.
    - Unknown fields are ignored (caller should have validated via Pydantic).
    - `actor` may be SYSTEM (cycle carry-over); its events record `actor_id` NULL.
    - `event_extra` (GitHub automation, D-17: `{source: "github", repo, pr, ref, delivery_id}`)
      is merged into the STATUS_CHANGE, CLOSE and REOPEN payloads only, and never overrides
      their own `field` / `from` / `to` keys.
    - `notify=False` writes every event of this call with no Notification rows (the CYCLE_CHANGE
      rule becomes `notify and cycle_reason == "plan"`). It exists for the ТЗ importer's
      `tz_refs`-only patch; every other caller keeps the default.
    - An `assignees` key is checked first (Phase 8, D-01): a plain member may change only their
      own assignment; anything else is 403 `forbidden` and nothing is written. A patch without
      `assignees` (GitHub moves, cycle moves, the ТЗ importer) never runs the check. After the
      rule, every id the patch adds must name an active, non-system user (400
      `invalid_assignees`); ids already on the ticket are kept even when deactivated (WR-01).
    """
    # D-01/D-13: after the adapter loaded the ticket, before any write or ensure_current, and in
    # create_ticket's order (WR-02): both rights checks first, so a refusal never depends on
    # another field of the patch. Then only the ids being added must name an active person
    # (WR-01), then the other fields' checks, and the dependency list's own checks last.
    current_assignees: set[int] = set()
    if "assignees" in patch:
        current_assignees = {a.id for a in (ticket.assignees or [])}
        ensure_assignment_allowed(actor, current_assignees, patch["assignees"] or [])
    dependency_ids: list[int] | None = None
    current_deps: set[int] = set()
    if "depends_on" in patch:
        if patch["depends_on"] is not None:
            dependency_ids, current_deps = await ensure_dependency_patch_allowed(
                db, actor=actor, ticket=ticket, depends_on=patch["depends_on"]
            )
        patch = {k: v for k, v in patch.items() if k != "depends_on"}
    if "assignees" in patch:
        await _check_assignable(db, set(patch["assignees"] or []) - current_assignees)
    if "labels" in patch:  # before any write, so a rejected patch leaves nothing behind
        check_labels(patch["labels"], ticket.labels)
    if "phase_id" in patch:  # likewise
        await _check_phase_exists(db, patch["phase_id"])
    tz_items: list[TzItem] | None = None
    if "tz_refs" in patch:  # likewise
        tz_items = await _resolve_tz_refs(db, patch["tz_refs"])
        patch = {k: v for k, v in patch.items() if k != "tz_refs"}
    if dependency_ids is not None:  # self, cap, targets, then the loop check last
        await _check_dependencies(
            db,
            ticket_id=ticket.id,
            wanted=dependency_ids,
            added=[i for i in dependency_ids if i not in current_deps],
        )
    actor_id = None if isinstance(actor, SystemActor) else actor.id
    changed: dict[str, tuple[Any, Any]] = {}

    # D-22: a transition into IN_PROGRESS adds the ticket to the active cycle. The lazy lifecycle
    # runs first, so a due close (which may carry this very ticket) happens before the patch.
    active = None
    if patch.get("status") == "IN_PROGRESS" and ticket.status != "IN_PROGRESS":
        from . import cycle_service

        active = await cycle_service.ensure_current(db)

    cycle_change: tuple[int | None, int | None] | None = None
    if "cycle_id" in patch:
        new_cycle_id = patch["cycle_id"]
        if new_cycle_id != ticket.cycle_id:
            cycle_change = (ticket.cycle_id, new_cycle_id)
            ticket.cycle_id = new_cycle_id
        patch = {k: v for k, v in patch.items() if k != "cycle_id"}

    # The roadmap phase: its own event with phase numbers, never the generic field loop (ids).
    phase_change: tuple[int | None, int | None] | None = None
    if "phase_id" in patch:
        new_phase_id = patch["phase_id"]
        if new_phase_id != ticket.phase_id:
            phase_change = (ticket.phase_id, new_phase_id)
            ticket.phase_id = new_phase_id
        patch = {k: v for k, v in patch.items() if k != "phase_id"}

    # Assignees are an M2M relationship, handled separately from scalar field diffs.
    assignee_change: tuple[list[int], list[int]] | None = None
    if "assignees" in patch:
        new_ids = list(dict.fromkeys(patch["assignees"] or []))
        current_ids = sorted(a.id for a in (ticket.assignees or []))
        if sorted(new_ids) != current_ids:
            added, _removed = await _set_assignees(db, ticket=ticket, user_ids=new_ids)
            for uid in added:
                if uid != actor_id:
                    await _add_watcher(db, user_id=uid, ticket_id=ticket.id)
            assignee_change = (current_ids, new_ids)
        patch = {k: v for k, v in patch.items() if k != "assignees"}

    for field, new in patch.items():
        if field not in _EDITABLE_FIELDS:
            continue
        old = getattr(ticket, field)
        if old == new:
            continue
        setattr(ticket, field, new)
        changed[field] = (old, new)

    # Status transition side effect
    if "status" in changed:
        new_status = changed["status"][1]
        if new_status in CLOSED_STATUSES and ticket.closed_at is None:
            ticket.closed_at = datetime.now(UTC)
        elif new_status not in CLOSED_STATUSES and ticket.closed_at is not None:
            ticket.closed_at = None

    await db.flush()
    await db.refresh(ticket, attribute_names=["assignees"])

    for field, (old, new) in changed.items():
        kind = _KIND_FOR_FIELD.get(field, "EDIT")
        extra = (event_extra or {}) if field == "status" else {}
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor_id,
            kind=kind,
            payload={**extra, "field": field, "from": _serialize(old), "to": _serialize(new)},
            notify=notify,
        )
        if field == "status" and new in CLOSED_STATUSES:
            await log_event(
                db,
                ticket=ticket,
                actor_id=actor_id,
                kind="CLOSE",
                payload={**extra, "to": new},
                notify=notify,
            )
        if field == "status" and old in CLOSED_STATUSES and new not in CLOSED_STATUSES:
            await log_event(
                db,
                ticket=ticket,
                actor_id=actor_id,
                kind="REOPEN",
                payload={**extra, "to": new},
                notify=notify,
            )

    if assignee_change is not None:
        before, after = assignee_change
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor_id,
            kind="ASSIGNEE_CHANGE",
            payload={"from": before, "to": after},
            notify=notify,
        )

    if phase_change is not None:
        old_phase, new_phase = phase_change
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor_id,
            kind="PHASE_CHANGE",
            payload={
                "from": await _phase_num_of(db, old_phase),
                "to": await _phase_num_of(db, new_phase),
            },
            notify=notify,
        )

    if tz_items is not None:
        added, removed = await _set_tz_links(db, ticket=ticket, items=tz_items, actor_id=actor_id)
        if added or removed:
            await log_event(
                db,
                ticket=ticket,
                actor_id=actor_id,
                kind="TZ_CHANGE",
                payload={"added": added, "removed": removed},
                notify=notify,
            )

    if dependency_ids is not None:
        added, removed = await _set_dependency_links(
            db, ticket=ticket, wanted=dependency_ids, actor_id=actor_id
        )
        if added or removed:
            await log_event(
                db,
                ticket=ticket,
                actor_id=actor_id,
                kind="DEPENDENCY_CHANGE",
                payload={"added": added, "removed": removed},
                notify=False,  # D-04: nothing notifies about links, whatever `notify` says
            )

    if cycle_change is not None:
        old_cycle, new_cycle = cycle_change
        await log_event(
            db,
            ticket=ticket,
            actor_id=actor_id,
            kind="CYCLE_CHANGE",
            payload={
                "from": await _cycle_key_of(db, old_cycle),
                "to": await _cycle_key_of(db, new_cycle),
                "reason": cycle_reason,
                # A GitHub-driven auto-add carries the same `source` marker as the status move
                # that caused it, so the history credits "GitHub", not the system user's id.
                **(
                    {"source": event_extra["source"]}
                    if event_extra and "source" in event_extra
                    else {}
                ),
            },
            notify=notify and cycle_reason == "plan",
        )

    if active is not None:
        from . import cycle_service

        await cycle_service.auto_add(
            db, actor=actor, ticket=ticket, active=active, event_extra=event_extra
        )

    return ticket


async def add_dependency(
    db: AsyncSession, *, actor: Actor, ticket: Ticket, depends_on_ref: Any
) -> None:
    """Make `ticket` need the ticket `depends_on_ref` names (Phase 9 D-07, D-19), through
    `update_ticket`, so the same rule, codes and event apply. A malformed ref is 422
    `invalid_ticket_key`. Adding a link that already exists is an equal set: nothing is written
    and nothing is refused (D-01). The adapter loads `ticket` first (404) and owns the commit."""
    dep_id = parse_ticket_ref(depends_on_ref)
    current = sorted(await _dependency_ids(db, ticket.id))
    wanted = current if dep_id in current else [*current, dep_id]
    await update_ticket(db, actor=actor, ticket=ticket, patch={"depends_on": wanted})


async def remove_dependency(
    db: AsyncSession, *, actor: Actor, ticket: Ticket, depends_on_ref: Any
) -> None:
    """Stop `ticket` needing the ticket `depends_on_ref` names (Phase 9 D-07, D-19), through
    `update_ticket`, like `add_dependency`. Removing a link that does not exist is an equal set:
    nothing is written and nothing is refused (D-01). The adapter loads `ticket` first (404) and
    owns the commit."""
    dep_id = parse_ticket_ref(depends_on_ref)
    current = sorted(await _dependency_ids(db, ticket.id))
    wanted = [i for i in current if i != dep_id]
    await update_ticket(db, actor=actor, ticket=ticket, patch={"depends_on": wanted})


def _serialize(v: Any) -> Any:
    """JSON-safe representation of a field value for the payload blob."""
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v
