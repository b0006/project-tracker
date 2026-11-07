"""The one REST ticket mapper: `Ticket` → `TicketResponse`.

Every REST surface that returns a ticket (list, single, create, patch, dashboard) goes through
`ticket_to_response`, so derived fields are added in one place: `key` (D-01, D-03) and
`branch_name` (D-06) here, and the cycle fields in plan 02-03.
"""

from __future__ import annotations

from ...core.ticket_keys import branch_name, format_ticket_key
from ...models import Ticket
from ...schemas import TicketResponse


def ticket_to_response(t: Ticket) -> TicketResponse:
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
        labels=t.labels,
        due_date=t.due_date,
        created_at=t.created_at,
        updated_at=t.updated_at,
        closed_at=t.closed_at,
        branch_name=branch_name(t.id, t.title, t.type),
    )
