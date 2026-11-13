"""Ticket dependencies: the read model (Phase 9, D-02, D-03, D-08, D-17, D-18; DEP-03).

Everything here is computed on read and never stored (D-04, D-05): what a ticket needs, whether
it is ready, what it blocks, the capped tree and the phase graph. A link `ticket_id →
depends_on_id` means the ticket needs that one; "blocks" is the inverse. A need is closed when its
status is in `CLOSED_STATUSES` (DONE or WONTFIX), and a ticket is ready when every need is closed
(or it has none).

Read-only: this module writes nothing, and `ticket_service` (the only writer of `ticket_links`)
never imports it. Every function runs a fixed number of statements, however many tickets it
covers, and none for an empty input (no N+1).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.dep_graph import TREE_MAX_DEPTH, TREE_MAX_NODES, TreeNode, capped_tree
from ..core.enums import CLOSED_STATUSES
from ..core.ticket_keys import format_ticket_key
from ..models import Ticket, TicketLink


@dataclass(frozen=True)
class RowDeps:
    """A row's dependency summary: the needs' keys (by id), readiness, and how many need it."""

    depends_on: list[str] = field(default_factory=list)
    ready: bool = True
    blocked_by: list[str] = field(default_factory=list)
    blocks_count: int = 0


@dataclass(frozen=True)
class DepRefView:
    id: int
    key: str
    title: str
    status: str
    closed: bool


@dataclass(frozen=True)
class TicketDepsView:
    """A single ticket's block: needs and blocks (open first, then closed, each by id)."""

    needs: list[DepRefView]
    blocks: list[DepRefView]
    ready: bool
    blocked_by: list[str]


def _ref(ticket_id: int, title: str, status: str) -> DepRefView:
    return DepRefView(
        id=ticket_id,
        key=format_ticket_key(ticket_id),
        title=title,
        status=status,
        closed=status in CLOSED_STATUSES,
    )


def _open_first(refs: list[DepRefView]) -> list[DepRefView]:
    return sorted(refs, key=lambda r: (r.closed, r.id))


async def row_summaries(db: AsyncSession, ticket_ids: Sequence[int]) -> dict[int, RowDeps]:
    """`depends_on` and readiness for each ticket, keyed by id; a ticket with no links gets the
    default (ready, nothing needed, blocks nothing). Two statements for the whole response (D-08),
    none for an empty list."""
    ids = list(dict.fromkeys(ticket_ids))
    if not ids:
        return {}
    needs: dict[int, list[tuple[int, str]]] = {}
    for ticket_id, dep_id, status in (
        await db.execute(
            select(TicketLink.ticket_id, TicketLink.depends_on_id, Ticket.status)
            .join(Ticket, Ticket.id == TicketLink.depends_on_id)
            .where(TicketLink.ticket_id.in_(ids))
        )
    ).all():
        needs.setdefault(ticket_id, []).append((dep_id, status))
    blocks: dict[int, int] = {
        dep_id: count
        for dep_id, count in (
            await db.execute(
                select(TicketLink.depends_on_id, func.count())
                .where(TicketLink.depends_on_id.in_(ids))
                .group_by(TicketLink.depends_on_id)
            )
        ).all()
    }
    out: dict[int, RowDeps] = {}
    for ticket_id in ids:
        rows = sorted(needs.get(ticket_id, []))
        open_keys = [format_ticket_key(d) for d, s in rows if s not in CLOSED_STATUSES]
        out[ticket_id] = RowDeps(
            depends_on=[format_ticket_key(d) for d, _ in rows],
            ready=not open_keys,
            blocked_by=open_keys,
            blocks_count=blocks.get(ticket_id, 0),
        )
    return out


async def ticket_block(db: AsyncSession, ticket_id: int) -> TicketDepsView:
    """One ticket's needs and the tickets that need it, with their title and status (D-02, D-08).
    Two statements."""
    needs = [
        _ref(i, title, status)
        for i, title, status in (
            await db.execute(
                select(Ticket.id, Ticket.title, Ticket.status)
                .join(TicketLink, TicketLink.depends_on_id == Ticket.id)
                .where(TicketLink.ticket_id == ticket_id)
            )
        ).all()
    ]
    blocks = [
        _ref(i, title, status)
        for i, title, status in (
            await db.execute(
                select(Ticket.id, Ticket.title, Ticket.status)
                .join(TicketLink, TicketLink.ticket_id == Ticket.id)
                .where(TicketLink.depends_on_id == ticket_id)
            )
        ).all()
    ]
    blocked_by = [r.key for r in sorted(needs, key=lambda r: r.id) if not r.closed]
    return TicketDepsView(
        needs=_open_first(needs),
        blocks=_open_first(blocks),
        ready=not blocked_by,
        blocked_by=blocked_by,
    )


# ── The tree (D-03, D-18) ────────────────────────────────────────────────────

Direction = Literal["needs", "blocks"]


@dataclass(frozen=True)
class TreeNodeView:
    id: int
    key: str
    title: str
    status: str
    closed: bool
    repeat: bool
    children: list[TreeNodeView]


@dataclass(frozen=True)
class TreeView:
    root: DepRefView
    direction: Direction
    nodes: list[TreeNodeView]
    truncated: bool
    max_depth: int = TREE_MAX_DEPTH
    max_nodes: int = TREE_MAX_NODES


async def tree(db: AsyncSession, ticket: Ticket, direction: Direction) -> TreeView:
    """The tickets `ticket` needs transitively (`needs`) or that need it (`blocks`), as a capped,
    expand-once tree (`core/dep_graph.capped_tree`, `TREE_MAX_DEPTH` levels, `TREE_MAX_NODES`
    nodes). Two statements: every link (the graph is a few hundred rows), then the id, title and
    status of every ticket in the result."""
    edges: dict[int, list[int]] = {}
    for ticket_id, dep_id in (
        await db.execute(select(TicketLink.ticket_id, TicketLink.depends_on_id))
    ).all():
        if direction == "needs":
            edges.setdefault(ticket_id, []).append(dep_id)
        else:
            edges.setdefault(dep_id, []).append(ticket_id)
    for children in edges.values():
        children.sort()
    nodes, truncated = capped_tree(
        ticket.id, edges, max_depth=TREE_MAX_DEPTH, max_nodes=TREE_MAX_NODES
    )

    ids: set[int] = set()
    stack = list(nodes)
    while stack:
        n = stack.pop()
        ids.add(n.node)
        stack.extend(n.children)
    info: dict[int, tuple[str, str]] = {}
    if ids:
        info = {
            i: (title, status)
            for i, title, status in (
                await db.execute(
                    select(Ticket.id, Ticket.title, Ticket.status).where(Ticket.id.in_(ids))
                )
            ).all()
        }

    def view(n: TreeNode[int]) -> TreeNodeView:
        title, status = info[n.node]
        ref = _ref(n.node, title, status)
        return TreeNodeView(
            id=ref.id,
            key=ref.key,
            title=ref.title,
            status=ref.status,
            closed=ref.closed,
            repeat=n.repeat,
            children=[],
        )

    # Map iteratively (no recursion, T-09-09): each view's children list is filled in place.
    out = [view(n) for n in nodes]
    pending = list(zip(nodes, out, strict=True))
    while pending:
        n, v = pending.pop()
        for child in n.children:
            cv = view(child)
            v.children.append(cv)
            pending.append((child, cv))
    return TreeView(
        root=_ref(ticket.id, ticket.title, ticket.status),
        direction=direction,
        nodes=out,
        truncated=truncated,
    )
