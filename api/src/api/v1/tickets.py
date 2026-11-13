"""/api/v1/tickets — list, create, get, patch, delete, bulk, watch, dependencies."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import ColumnElement, and_, delete, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.enums import VIEWS
from ...core.phase_nums import normalise_num
from ...models import ActivityEvent, Attachment, Ticket, TicketAssignee, User, Watcher
from ...schemas import (
    AttachmentResponse,
    BulkPatchRequest,
    DependencyTree,
    DependencyTreeNode,
    EventResponse,
    TicketCreate,
    TicketDependencies,
    TicketListResponse,
    TicketPatch,
    TicketResponse,
    TicketWriteResponse,
)
from ...schemas.wip import wip_warnings_out
from ...services import cycle_service, dependency_service, roadmap_service, wip_service
from ...services.attachment_service import attachment_to_response
from ...services.ticket_service import (
    add_dependency,
    create_ticket,
    get_ticket_by_ref,
    remove_dependency,
    update_ticket,
)
from .ticket_responses import (
    dependencies_out,
    dependency_ref_out,
    ticket_response,
    tickets_to_responses,
)

router = APIRouter()


def _parse_csv(v: str | None) -> list[str] | None:
    if not v:
        return None
    return [s.strip() for s in v.split(",") if s.strip()]


# Ticket columns `?order=` may sort by (the UI sorts by the first seven).
_ORDERABLE = frozenset(
    {
        "id",
        "title",
        "area",
        "type",
        "status",
        "priority",
        "updated_at",
        "created_at",
        "due_date",
        "closed_at",
    }
)


async def _phase_filter(db: AsyncSession, value: str | None) -> ColumnElement[bool] | None:
    """`5.2 | none` → a condition on `Ticket`, or None for no filter (Phase 5.2 D-05).

    None or blank changes nothing; `none` is the tickets in no phase; a number is that phase's
    tickets, and a well-formed number no phase has matches nothing (an empty list, not an error).
    Anything else is 422 `invalid_phase_num`.
    """
    if value is None or not value.strip():
        return None
    if value.strip().lower() == "none":
        return Ticket.phase_id.is_(None)
    phase = await roadmap_service.find_by_num(db, normalise_num(value))
    return Ticket.phase_id == phase.id if phase is not None else false()


@router.get("", response_model=TicketListResponse)
async def list_tickets(
    area: str | None = None,
    status: str | None = None,
    assignee_id: int | None = None,
    assignee: str | None = None,  # "me"
    reporter: str | None = None,  # "me"
    watcher: str | None = None,  # "me"
    label: str | None = None,
    type: str | None = None,
    priority: str | None = None,
    q: str | None = None,
    view: str | None = None,
    cycle: str | None = Query(None, description="current | next | none | 2026-W46"),
    phase: str | None = Query(None, description="5.2 | none"),
    order: str = "-updated_at",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketListResponse:
    # The badges must never be a week stale on Monday morning (D-12, RESEARCH A2): run the lazy
    # lifecycle first and commit it below.
    await cycle_service.ensure_current(db)
    stmt = select(Ticket)

    # D-23: 422 invalid_cycle_key for a bad value; no param (or a blank one) changes nothing.
    in_cycle = await cycle_service.cycle_filter(db, cycle)
    if in_cycle is not None:
        stmt = stmt.where(in_cycle)
    in_phase = await _phase_filter(db, phase)
    if in_phase is not None:
        stmt = stmt.where(in_phase)
    if area:
        areas = _parse_csv(area) or []
        if areas:
            stmt = stmt.where(Ticket.area.in_(areas))
    if status:
        statuses = _parse_csv(status) or []
        if statuses:
            stmt = stmt.where(Ticket.status.in_(statuses))
    if view and view in VIEWS:
        stmt = stmt.where(Ticket.status.in_(VIEWS[view]))
    # Assignee filters hit the M2M table
    if assignee_id is not None:
        sub = select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == assignee_id)
        stmt = stmt.where(Ticket.id.in_(sub))
    if assignee == "me":
        sub = select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == current_user.id)
        stmt = stmt.where(Ticket.id.in_(sub))
    if reporter == "me":
        stmt = stmt.where(Ticket.reporter_id == current_user.id)
    if watcher == "me":
        sub = select(Watcher.ticket_id).where(Watcher.user_id == current_user.id)
        stmt = stmt.where(Ticket.id.in_(sub))
    if type:
        stmt = stmt.where(Ticket.type == type)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if label:
        # SQLite stores JSON as text; simplest reliable check is substring match on the serialized
        # array. At 3-person scale, the cardinality is tiny and this is plenty fast.
        stmt = stmt.where(func.instr(func.json(Ticket.labels), f'"{label}"') > 0)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Ticket.title.ilike(like), Ticket.body_md.ilike(like)))

    # Count total (before limit/offset)
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # Order
    desc = order.startswith("-")
    col_name = order.lstrip("-") or "updated_at"
    # WR-08: an allowlist, never getattr on any name: `metadata`, `assignees` or `__table__` are
    # not columns and crashed with a 500. Unknown names keep the old fallback to updated_at.
    col = getattr(Ticket, col_name) if col_name in _ORDERABLE else Ticket.updated_at
    stmt = stmt.order_by(col.desc() if desc else col.asc()).limit(limit).offset(offset)

    items = list((await db.execute(stmt)).scalars().all())
    responses = await tickets_to_responses(db, items)
    await db.commit()  # persist any lazy close (ADR 0014)
    return TicketListResponse(items=responses, total=total, limit=limit, offset=offset)


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ticket_endpoint(
    data: TicketCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketResponse:
    # `ticket_service.create_ticket` checks the assignment rule first, then the dependency rule
    # (Phase 9 D-01), then the assignees (IN-01).
    ticket = await create_ticket(
        db,
        actor=current_user,
        title=data.title,
        body_md=data.body_md,
        area=data.area,
        status=data.status,
        priority=data.priority,
        type=data.type,
        assignees=data.assignees,
        labels=data.labels,
        due_date=data.due_date,
        phase_id=data.phase_id,
        tz_refs=data.tz_refs,
        depends_on=data.depends_on,
    )
    await db.commit()
    await db.refresh(ticket, attribute_names=["assignees"])
    return await ticket_response(db, ticket)


# NB: /bulk must come before /{ticket_ref} or FastAPI will route "bulk" as a ticket ref.
@router.patch("/bulk")
async def bulk_patch(
    data: BulkPatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated = 0
    not_found: list[int] = []
    for item in data.items:
        ticket = await db.get(Ticket, item.id)
        if not ticket:
            not_found.append(item.id)
            continue
        patch = item.model_dump(exclude_unset=True, exclude={"id"})
        if not patch:
            continue
        # The service checks the assignment rule and the added ids (WR-01).
        await update_ticket(db, actor=current_user, ticket=ticket, patch=patch)
        updated += 1
    await db.commit()
    return {"updated": updated, "not_found": not_found}


# `ticket_ref` is `UL-42`, `ul-42`, `42` or `#42` (D-05). A malformed ref is 422
# `invalid_ticket_key`, a missing ticket 404 `not_found`. Ids inside request bodies stay ints.
# No length limit (WR-API-01): `parse_ticket_ref` rejects a long ref with its own code.
TicketRef = Path(description="Ticket key like UL-42, or the bare number")


@router.get("/{ticket_ref}", response_model=TicketResponse)
async def get_ticket(
    ticket_ref: str = TicketRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketResponse:
    await cycle_service.ensure_current(db)  # badges never a week stale (D-12)
    ticket = await get_ticket_by_ref(db, ticket_ref)
    response = await ticket_response(db, ticket, actor=current_user)
    await db.commit()  # persist any lazy close (ADR 0014)
    return response


@router.patch("/{ticket_ref}", response_model=TicketWriteResponse)
async def patch_ticket(
    data: TicketPatch,
    ticket_ref: str = TicketRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketWriteResponse:
    """Change a ticket; only the fields sent change. `wip_warnings` says when the change put an
    assignee over their WIP limit or the review queue over its limit (D-06). Soft: the change is
    saved either way. `PATCH /tickets/bulk` never warns."""
    ticket = await get_ticket_by_ref(db, ticket_ref)

    # `ticket_service.update_ticket` checks the assignment rule, then only the added ids (WR-01).
    patch = data.model_dump(exclude_unset=True)

    before = await wip_service.ticket_state(db, ticket.id)
    assert before is not None  # the ticket was just loaded in this same transaction
    before_status, before_ids = before
    await update_ticket(db, actor=current_user, ticket=ticket, patch=patch)
    warnings = await wip_service.warnings_after(
        db,
        actor=current_user,
        ticket_id=ticket.id,
        before_status=before_status,
        before_assignee_ids=before_ids,
    )
    await db.commit()
    await db.refresh(ticket, attribute_names=["assignees"])
    response = await ticket_response(db, ticket, actor=current_user)
    return TicketWriteResponse(**response.model_dump(), wip_warnings=wip_warnings_out(warnings))


@router.delete("/{ticket_ref}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket(
    ticket_ref: str = TicketRef,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    ticket = await get_ticket_by_ref(db, ticket_ref)
    # The ticket's ТЗ links go with it through the FK cascade (foreign_keys=ON, Phase 5.3 D-03).
    await db.delete(ticket)
    await db.commit()


@router.get("/{ticket_ref}/events", response_model=list[EventResponse])
async def list_events(
    ticket_ref: str = TicketRef,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EventResponse]:
    ticket = await get_ticket_by_ref(db, ticket_ref)
    rows = (
        (
            await db.execute(
                select(ActivityEvent)
                .where(ActivityEvent.ticket_id == ticket.id)
                .order_by(ActivityEvent.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [EventResponse.model_validate(e) for e in rows]


@router.get("/{ticket_ref}/watchers", response_model=list[int])
async def list_watchers(
    ticket_ref: str = TicketRef,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[int]:
    ticket = await get_ticket_by_ref(db, ticket_ref)  # a missing ticket is 404 (WR-API-04)
    rows = (
        (await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == ticket.id)))
        .scalars()
        .all()
    )
    return list(rows)


@router.get("/{ticket_ref}/attachments", response_model=list[AttachmentResponse])
async def list_ticket_attachments(
    ticket_ref: str = TicketRef,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AttachmentResponse]:
    ticket = await get_ticket_by_ref(db, ticket_ref)  # a missing ticket is 404 (WR-API-04)
    rows = (
        (
            await db.execute(
                select(Attachment)
                .where(Attachment.ticket_id == ticket.id)
                .order_by(Attachment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [attachment_to_response(a) for a in rows]


@router.post("/{ticket_ref}/watch", status_code=status.HTTP_204_NO_CONTENT)
async def watch_ticket(
    ticket_ref: str = TicketRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    ticket = await get_ticket_by_ref(db, ticket_ref)
    exists = await db.execute(
        select(Watcher).where(Watcher.user_id == current_user.id, Watcher.ticket_id == ticket.id)
    )
    if exists.scalar_one_or_none() is None:
        db.add(Watcher(user_id=current_user.id, ticket_id=ticket.id))
        await db.commit()


@router.delete("/{ticket_ref}/watch", status_code=status.HTTP_204_NO_CONTENT)
async def unwatch_ticket(
    ticket_ref: str = TicketRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    ticket = await get_ticket_by_ref(db, ticket_ref)  # a missing ticket is 404 (WR-API-04)
    await db.execute(
        delete(Watcher).where(
            and_(Watcher.user_id == current_user.id, Watcher.ticket_id == ticket.id)
        )
    )
    await db.commit()


# ── Dependencies (Phase 9) ───────────────────────────────────────────────────
# One link at a time (D-19): the UI's one-click add and remove, so it never sends a whole list for
# one pick. Both go through `ticket_service.add_dependency` / `remove_dependency`, so the rule and
# the event are those of the whole `depends_on` list: a real change by a plain member is 403
# `forbidden`, an existing add or a missing remove writes nothing and is never refused. Adding
# from the blocks side ("UL-9 needs this one") is a write on the other ticket: the client calls
# `PUT /tickets/UL-9/dependencies/UL-12`, and the event sits on UL-9. `dep_ref` is parsed by the
# service (422 `invalid_ticket_key`), so `PUT …/dependencies/tree` simply fails to parse.
DepRef = Path(description="The needed ticket's key like UL-7, or the bare number")


@router.put("/{ticket_ref}/dependencies/{dep_ref}", response_model=TicketDependencies)
async def add_ticket_dependency(
    ticket_ref: str = TicketRef,
    dep_ref: str = DepRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketDependencies:
    """Make `ticket_ref` need `dep_ref`; idempotent. Answers `ticket_ref`'s dependencies block.
    422 `unknown_ticket_keys`, `dependency_self`, `dependency_cycle` (`path`) or
    `too_many_dependencies` refuse it with nothing written."""
    ticket = await get_ticket_by_ref(db, ticket_ref)
    await add_dependency(db, actor=current_user, ticket=ticket, depends_on_ref=dep_ref)
    await db.commit()
    return dependencies_out(await dependency_service.ticket_block(db, ticket.id))


@router.delete("/{ticket_ref}/dependencies/{dep_ref}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_ticket_dependency(
    ticket_ref: str = TicketRef,
    dep_ref: str = DepRef,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Stop `ticket_ref` needing `dep_ref`; idempotent (a missing link is 204 with nothing
    written)."""
    ticket = await get_ticket_by_ref(db, ticket_ref)
    await remove_dependency(db, actor=current_user, ticket=ticket, depends_on_ref=dep_ref)
    await db.commit()


def _tree_node_out(node: dependency_service.TreeNodeView) -> DependencyTreeNode:
    # Iterative (T-09-09): each output node's children are filled in place.
    out = DependencyTreeNode(
        id=node.id,
        key=node.key,
        title=node.title,
        status=node.status,
        closed=node.closed,
        repeat=node.repeat,
    )
    pending = [(node, out)]
    while pending:
        src, dst = pending.pop()
        for child in src.children:
            c = DependencyTreeNode(
                id=child.id,
                key=child.key,
                title=child.title,
                status=child.status,
                closed=child.closed,
                repeat=child.repeat,
            )
            dst.children.append(c)
            pending.append((child, c))
    return out


@router.get("/{ticket_ref}/dependencies/tree", response_model=DependencyTree)
async def get_dependency_tree(
    ticket_ref: str = TicketRef,
    direction: Literal["needs", "blocks"] = Query("needs"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DependencyTree:
    """What the ticket needs transitively (`needs`) or what needs it (`blocks`) (D-03, D-18):
    breadth-first, each ticket expanded once (later occurrences are leaves with `repeat`), at most
    `max_depth` levels and `max_nodes` nodes, `truncated` when anything was cut."""
    ticket = await get_ticket_by_ref(db, ticket_ref)
    view = await dependency_service.tree(db, ticket, direction)
    return DependencyTree(
        root=dependency_ref_out(view.root),
        direction=view.direction,
        nodes=[_tree_node_out(n) for n in view.nodes],
        truncated=view.truncated,
        max_depth=view.max_depth,
        max_nodes=view.max_nodes,
    )
