"""/api/v1/roadmap and /api/v1/phases — the product roadmap (Phase 5.2, RMAP-01, RMAP-03).

A thin adapter over `roadmap_service`, which owns every rule and the read model MCP shares.
Reads are for any active user; writes are lead-only, checked in the service before any parse
(ADR 0010), so MCP and the CLI get the same answer. Only writes commit (adapters commit, services
flush); the reads write nothing.

The handler names drive the generated hooks (`getRoadmap`, `listPhases`, `getPhase`,
`createPhase`, `updatePhase`, `deletePhase`, `importRoadmap`), which collide with no hand-written endpoint. The service module is imported whole
so a handler name never shadows a service function. `{num}` is a plain `str` segment, so dotted
numbers (`/phases/5.2`, `/phases/999.10`) route as they are.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (
    ImportReport,
    PhaseCreate,
    PhaseDetail,
    PhaseListResponse,
    PhasePatch,
    RoadmapImportRequest,
    RoadmapResponse,
    phase_detail,
    phase_row,
    roadmap_response,
)
from ...services import roadmap_service
from .ticket_responses import tickets_to_responses

router = APIRouter()

# No pattern on the path: the service parses the number, so a malformed one is 422
# `invalid_phase_num` and an unknown one 404 `not_found`, for members and leads alike.
_PHASE_NUM = Path(description="Phase number like 5, 5.2 or 999.4")


async def _detail_response(db: AsyncSession, num: str) -> PhaseDetail:
    view = await roadmap_service.detail(db, num)
    return phase_detail(view, await tickets_to_responses(db, view.tickets))


@router.get("/roadmap", response_model=RoadmapResponse)
async def get_roadmap(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoadmapResponse:
    """Counts of numbered phases by status and of backlog phases, the open phases (TODO and
    IN_PROGRESS, in number order, with dependencies, readiness and progress), the recently
    closed ones and the 999.x backlog."""
    return roadmap_response(await roadmap_service.overview(db))


@router.get("/phases", response_model=PhaseListResponse)
async def list_phases(
    view: Literal["open", "done", "backlog", "all"] = "all",
    area: str | None = Query(None, description="One ticket area, e.g. FULLSTACK"),
    q: str | None = Query(None, description="Matches the number or the title, any case"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseListResponse:
    """Phases in number order: open (numbered TODO and IN_PROGRESS), done, backlog (999.x) or
    all."""
    views = await roadmap_service.list_phases(db, view=view, area=area, q=q)
    return PhaseListResponse(phases=[phase_row(v) for v in views])


@router.get("/phases/{num}", response_model=PhaseDetail)
async def get_phase(
    num: str = _PHASE_NUM,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """One phase with its goal, success criteria, notes and tickets."""
    return await _detail_response(db, num)


@router.post("/phases", response_model=PhaseDetail, status_code=201)
async def create_phase(
    data: PhaseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """A lead adds a phase. A member is 403 `forbidden` before any check; a malformed number is
    422 `invalid_phase_num`, a taken one 409 `phase_num_taken`; `depends_on` naming a phase that
    does not exist is 422 `unknown_phases` (body field `nums`)."""
    phase = await roadmap_service.create_phase(db, actor=current_user, data=data.model_dump())
    await db.commit()
    return await _detail_response(db, phase.num)


@router.patch("/phases/{num}", response_model=PhaseDetail)
async def update_phase(
    data: PhasePatch,
    num: str = _PHASE_NUM,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PhaseDetail:
    """A lead edits a phase with the `revision` they loaded: only the fields sent change. A member
    is 403 `forbidden` before any check; no `revision` is 422 `revision_required`, an old one 409
    `stale_phase` (body adds the current `revision`). A patch that changes nothing keeps the
    revision. The answer is the phase under its current number."""
    phase = await roadmap_service.update_phase(
        db, actor=current_user, num=num, patch=data.model_dump(exclude_unset=True)
    )
    await db.commit()
    return await _detail_response(db, phase.num)


@router.delete("/phases/{num}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_phase(
    num: str = _PHASE_NUM,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A lead deletes a phase that no ticket references; its dependency links go with it. A member
    is 403 `forbidden` before any check; a phase with tickets is 409 `phase_has_tickets` (body
    adds `count`), an unknown number 404 `not_found`."""
    await roadmap_service.delete_phase(db, actor=current_user, num=num)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/roadmap/import", response_model=ImportReport)
async def import_roadmap(
    data: RoadmapImportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ImportReport:
    """A lead loads the roadmap file (RMAP-05): `apply: false` previews and writes nothing,
    `apply: true` creates the missing phases, links and tickets in one transaction and answers
    the same report with the created key range. Create-only and idempotent: what the tracker
    already has is never changed. A member is 403 `forbidden` before any check; a body over 2 MB
    is 413 `payload_too_large`; a document that does not match the format is 422
    `invalid_roadmap_file` (body adds `errors`: [{path, message}], at most 50)."""
    # Starlette has cached the body FastAPI parsed, so its exact length costs nothing here.
    report = await roadmap_service.import_roadmap(
        db,
        actor=current_user,
        document=data.document,
        apply=data.apply,
        document_bytes=len(await request.body()),
    )
    await db.commit()  # a preview wrote nothing, so this only ends its read
    return report
