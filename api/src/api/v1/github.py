"""/api/v1 GitHub read and lead routes (D-25; the status, deliveries, jobs, resync and unmapped
routes join this router in later plans).

Thin adapters: `github_service` owns every rule and every authorization check (MCP calls the
same functions), and these handlers own the transaction. Everything is read from the stored
`ticket_git_links` snapshots; no handler here calls GitHub.

Handler names drive the generated hook names (`useGetTicketDevelopmentQuery`, …); keep them
distinct from the hand-written ticket endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import DevelopmentResponse
from ...services import github_service, ticket_service

router = APIRouter()

# `UL-42`, `ul-42`, `42` or `#42`: malformed is 422 `invalid_ticket_key`, missing 404 `not_found`.
_TICKET_REF = Path(description="Ticket key like UL-42, or the bare number")


@router.get("/tickets/{ticket_ref}/development", response_model=DevelopmentResponse)
async def get_ticket_development(
    ticket_ref: str = _TICKET_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DevelopmentResponse:
    """The ticket's pull requests and branches from stored GitHub snapshots, in a stable
    server-defined order (driving PRs first). Any signed-in teammate may read it."""
    ticket = await ticket_service.get_ticket_by_ref(db, ticket_ref)
    view = await github_service.development(db, ticket)
    await db.commit()
    return DevelopmentResponse(
        ticket_key=view.ticket_key, pull_requests=view.pull_requests, branches=view.branches
    )
