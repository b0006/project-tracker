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
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ...core.ticket_keys import branch_name, format_ticket_key
from ...models import Ticket
from ...schemas import DocLink, PhaseRef, PrSummary, TicketResponse
from ...services import cycle_service, docs_service, github_service, roadmap_service
from ...services.authz import Actor


def ticket_to_response(
    t: Ticket,
    info: cycle_service.TicketCycleInfo | None = None,
    pr: PrSummary | None = None,
    phase: roadmap_service.PhaseRefView | None = None,
) -> TicketResponse:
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
    )


async def tickets_to_responses(db: AsyncSession, tickets: list[Ticket]) -> list[TicketResponse]:
    info = await cycle_service.ticket_cycle_info(db, list(tickets))
    prs = await github_service.pr_summaries(db, [t.id for t in tickets])
    # One phase index query per response, skipped when no ticket is in a phase.
    in_phase = any(t.phase_id is not None for t in tickets)
    phases = await roadmap_service.phase_index(db) if in_phase else {}
    return [
        ticket_to_response(
            t,
            info.get(t.id),
            prs.get(t.id),
            phases.get(t.phase_id) if t.phase_id is not None else None,
        )
        for t in tickets
    ]


async def ticket_response(
    db: AsyncSession, t: Ticket, *, actor: Actor | None = None
) -> TicketResponse:
    response = (await tickets_to_responses(db, [t]))[0]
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
