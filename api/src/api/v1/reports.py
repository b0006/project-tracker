"""/api/v1/reports — the member's Friday report (D-01..D-12, REP-01, REP-02).

Every handler commits, GETs included: `report_service` runs `cycle_service.ensure_current`,
which may close a due cycle, and opening a report creates the draft row (ADR 0014, D-05).
Ownership and every rule live in `report_service`, so MCP gets the same checks; another user's
report id is 404 `not_found`.

The handler names drive the generated hook names (`useGetMyReportQuery`, …); keep them distinct
from the hand-written RTK endpoints. The service module is imported whole so a handler name never
shadows a service function. `report_id` is an int path parameter, so a static path such as
`/reports/team` can never be captured by it.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.cycle_calendar import first_last_day
from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.ticket_keys import format_ticket_key
from ...models import User
from ...schemas import (
    ReportCycleInfo,
    ReportResponse,
    ReportSaveRequest,
    ReportSubmission,
    ReportSubmitRequest,
    ReportSubmitResponse,
    TicketRef,
)
from ...services import report_service

router = APIRouter()


def report_to_response(view: report_service.ReportView) -> ReportResponse:
    c = view.cycle
    first_day, last_day = first_last_day(c.iso_year, c.iso_week)
    latest = view.latest_submission
    report = view.report
    return ReportResponse(
        id=view.id,
        cycle=ReportCycleInfo(key=c.key, first_day=first_day, last_day=last_day),
        week=view.week,
        editable=view.editable,
        status=view.status,
        done=view.done,
        planned=view.planned,
        problems=view.problems,
        revision=view.revision,
        problems_hint=view.problems_hint,
        blocked_hints=[
            TicketRef(key=format_ticket_key(tid), title=title) for tid, title in view.blocked_hints
        ],
        generated_at=report.generated_at if report is not None else None,
        updated_at=report.updated_at if report is not None else None,
        submitted_at=report.submitted_at if report is not None else None,
        latest_submission=(
            ReportSubmission(
                version=latest.version,
                submitted_at=latest.submitted_at,
                done=latest.done_text,
                planned=latest.planned_text,
                problems=latest.problems_text,
                rendered_text=latest.rendered_text,
            )
            if latest is not None
            else None
        ),
    )


def submit_to_response(result: report_service.SubmitResult) -> ReportSubmitResponse:
    return ReportSubmitResponse(
        applied=result.applied,
        rendered_text=result.rendered_text,
        ticket_refs=[TicketRef(key=key, title=title) for key, title in result.ticket_refs],
        version=result.version,
        revision=result.revision,
        submitted_at=result.submitted_at,
    )


@router.get("/reports/me", response_model=ReportResponse)
async def get_my_report(
    cycle: str = Query("current", max_length=16, description="current | previous | 2026-W45"),
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """My report for a week (`current`, `previous` or a key such as `2026-W45`). The draft is
    created from my activity on first open; weeks before the previous one are read-only."""
    view = await report_service.open_report(db, actor=me, cycle_ref=cycle)
    await db.commit()  # the new draft row and any lazy close (ADR 0014)
    return report_to_response(view)


@router.put("/reports/{report_id}", response_model=ReportResponse)
async def save_report(
    report_id: int,
    data: ReportSaveRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Autosave my draft. A stale `revision` is 409 `stale_draft`; the response carries the new
    one."""
    view = await report_service.save_report(
        db,
        actor=me,
        report_id=report_id,
        done=data.done,
        planned=data.planned,
        problems=data.problems,
        revision=data.revision,
    )
    await db.commit()
    return report_to_response(view)


@router.post("/reports/{report_id}/regenerate", response_model=ReportResponse)
async def regenerate_report(
    report_id: int,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Rebuild «Что сделано» and «Что планируем» from my activity and clear «Сложности»."""
    view = await report_service.regenerate_report(db, actor=me, report_id=report_id)
    await db.commit()
    return report_to_response(view)


@router.post("/reports/{report_id}/submit", response_model=ReportSubmitResponse)
async def submit_report(
    report_id: int,
    data: ReportSubmitRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportSubmitResponse:
    """Preview (`confirm=false`, nothing written) or submit an unchangeable snapshot."""
    result = await report_service.submit_report(
        db,
        actor=me,
        report_id=report_id,
        done=data.done,
        planned=data.planned,
        problems=data.problems,
        revision=data.revision,
        confirm=data.confirm,
    )
    await db.commit()
    return submit_to_response(result)
