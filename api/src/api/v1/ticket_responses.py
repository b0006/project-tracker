"""The one REST ticket mapper: `Ticket` → `TicketResponse`.

Every REST surface that returns a ticket (list, single, create, patch, dashboard, cycle detail,
unassigned, take) goes through these functions, so derived fields are added in one place: `key`
(D-01, D-03), `branch_name` (D-06) and the cycle badges `cycle_key`, `added_mid_cycle`,
`carry_count` (D-16), the PR summary `pr` (Phase 4 D-25) and the roadmap phase `phase`
`{id, num, title}` (Phase 5.2 D-05). Lists use `tickets_to_responses`, which makes one batched
`ticket_cycle_info` call, one `github_service.pr_summaries` query and one
`roadmap_service.phase_index` query per list; a single ticket goes through the same path with one
id. A single-ticket read with an
`actor` also resolves `doc_links` (D-09, D-19) through `docs_service.resolve_doc_links`; list rows
keep them empty.

The ТЗ links (Phase 5.3 D-10, D-17): one `tz_service.items_for_tickets` statement per response
(none for an empty list) gives every row its `tz_refs` (codes in spec order), and single-ticket
answers (GET, PATCH, create, take) also carry `tz_items` (code, section, text, status).

The dependencies (Phase 9 D-02, D-08, D-17): one `row_summaries` call per response (two
ticket_links statements, none for an empty list) gives every row its `depends_on` (keys by id) and
`readiness` {ready, blocked_by, blocks_count}; single-ticket answers also carry `dependencies`
{needs, blocks, ready, blocked_by} from `dependency_service.ticket_block` (two more statements).
List rows keep `dependencies` null.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...core.ticket_keys import branch_name, format_ticket_key
from ...models import Ticket
from ...schemas import (
    DependencyRef,
    DocLink,
    PhaseRef,
    PrSummary,
    TicketDependencies,
    TicketReadiness,
    TicketResponse,
    TicketTzItem,
)
from ...services import (
    cycle_service,
    dependency_service,
    docs_service,
    github_service,
    roadmap_service,
    tz_service,
)
from ...services.authz import Actor


def ticket_to_response(
    t: Ticket,
    info: cycle_service.TicketCycleInfo | None = None,
    pr: PrSummary | None = None,
    phase: roadmap_service.PhaseRefView | None = None,
    tz: list[tz_service.TicketTzView] | None = None,
    deps: dependency_service.RowDeps | None = None,
) -> TicketResponse:
    deps = deps if deps is not None else dependency_service.RowDeps()
    return TicketResponse(
        id=t.id,
        key=format_ticket_key(t.id),
        title=t.title,
        body_md=t.body_md,
        area=t.area,
        status=t.status,
        priority=t.priority,
        type=t.type,
        assignees=[u.id for u in (t.assignees or [])],
        reporter_id=t.reporter_id,
        labels=t.label_list,
        due_date=t.due_date,
        created_at=t.created_at,
        updated_at=t.updated_at,
        closed_at=t.closed_at,
        branch_name=branch_name(t.id, t.title, t.type),
        cycle_key=info.cycle_key if info is not None else None,
        added_mid_cycle=info.added_mid_cycle if info is not None else False,
        carry_count=info.carry_count if info is not None else 0,
        pr=pr,
        phase=PhaseRef(id=phase.id, num=phase.num, title=phase.title)
        if phase is not None
        else None,
        tz_refs=[item.code for item in tz or []],
        depends_on=list(deps.depends_on),
        readiness=TicketReadiness(
            ready=deps.ready, blocked_by=list(deps.blocked_by), blocks_count=deps.blocks_count
        ),
    )


async def _responses(
    db: AsyncSession, tickets: list[Ticket]
) -> tuple[list[TicketResponse], dict[int, list[tz_service.TicketTzView]]]:
    info = await cycle_service.ticket_cycle_info(db, list(tickets))
    prs = await github_service.pr_summaries(db, [t.id for t in tickets])
    # One phase index query per response, skipped when no ticket is in a phase.
    in_phase = any(t.phase_id is not None for t in tickets)
    phases = await roadmap_service.phase_index(db) if in_phase else {}
    # One ТЗ links query per response, skipped for an empty list.
    tz = await tz_service.items_for_tickets(db, [t.id for t in tickets])
    # Two ticket_links queries per response, skipped for an empty list (Phase 9 D-08).
    deps = await dependency_service.row_summaries(db, [t.id for t in tickets])
    responses = [
        ticket_to_response(
            t,
            info.get(t.id),
            prs.get(t.id),
            phases.get(t.phase_id) if t.phase_id is not None else None,
            tz.get(t.id),
            deps.get(t.id),
        )
        for t in tickets
    ]
    return responses, tz


async def tickets_to_responses(db: AsyncSession, tickets: list[Ticket]) -> list[TicketResponse]:
    return (await _responses(db, tickets))[0]


async def ticket_response(
    db: AsyncSession, t: Ticket, *, actor: Actor | None = None
) -> TicketResponse:
    responses, tz = await _responses(db, [t])
    response = responses[0]
    response.tz_items = [
        TicketTzItem(code=i.code, section=i.section, text=i.text, status=i.status)
        for i in tz.get(t.id, [])
    ]
    response.dependencies = dependencies_out(await dependency_service.ticket_block(db, t.id))
    if actor is not None:
        links = await docs_service.resolve_doc_links(db, actor=actor, ticket=t)
        response.doc_links = [
            DocLink(
                path=link.path,
                anchor=link.anchor,
                page_title=link.page_title,
                section_heading=link.section_heading,
                exists=link.exists,
            )
            for link in links
        ]
    return response


def dependency_ref_out(ref: dependency_service.DepRefView) -> DependencyRef:
    return DependencyRef(
        id=ref.id, key=ref.key, title=ref.title, status=ref.status, closed=ref.closed
    )


def dependencies_out(view: dependency_service.TicketDepsView) -> TicketDependencies:
    """The single-ticket block as the REST schema (GET, PATCH, create, take and the link pair)."""
    return TicketDependencies(
        needs=[dependency_ref_out(r) for r in view.needs],
        blocks=[dependency_ref_out(r) for r in view.blocks],
        ready=view.ready,
        blocked_by=list(view.blocked_by),
    )
