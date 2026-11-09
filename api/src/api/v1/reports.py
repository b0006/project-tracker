"""/api/v1/reports — the member's Friday report and the lead's team report (D-01..D-12,
REP-01..REP-04).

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
from ...models import Cycle, User
from ...schemas import (
    CreateDraftsRequest,
    CreateDraftsResponse,
    DailyHintOut,
    GithubHint,
    MissingMember,
    PostedInfo,
    ReportCycleInfo,
    ReportRegenerateRequest,
    ReportResponse,
    ReportSaveRequest,
    ReportSubmission,
    ReportSubmitRequest,
    ReportSubmitResponse,
    TeamReportResponse,
    TeamTelegramPostRequest,
    TeamTelegramPostResponse,
    TelegramPartPreview,
    TicketRef,
)
from ...services import report_service, telegram_outbox_service

router = APIRouter()


def _cycle_info(c: Cycle) -> ReportCycleInfo:
    first_day, last_day = first_last_day(c.iso_year, c.iso_week)
    return ReportCycleInfo(key=c.key, first_day=first_day, last_day=last_day)


def report_to_response(view: report_service.ReportView) -> ReportResponse:
    latest = view.latest_submission
    report = view.report
    return ReportResponse(
        id=view.id,
        cycle=_cycle_info(view.cycle),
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
        github_hints=[GithubHint(text=h.text, url=h.url) for h in view.github_hints],
        daily_hints=[
            DailyHintOut(day=h.day, text=h.text, tickets=list(h.tickets)) for h in view.daily_hints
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


def team_to_response(team: report_service.TeamReport) -> TeamReportResponse:
    return TeamReportResponse(
        cycle=_cycle_info(team.cycle),
        week=team.week,
        editable=team.editable,
        submitted=team.submitted,
        expected=team.expected,
        missing=[
            MissingMember(
                id=row.user.id,
                username=row.user.username,
                name=row.user.name,
                avatar_color=row.user.avatar_color,
                has_draft=row.has_draft,
            )
            for row in team.missing
        ],
        team_text=team.team_text,
    )


@router.get("/reports/team", response_model=TeamReportResponse)
async def get_team_report(
    cycle: str = Query("current", max_length=16, description="current | previous | 2026-W45"),
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamReportResponse:
    """Lead only: who on the roster submitted for the week, who is missing (and whether they have
    a draft), and the channel text built from the stored submissions. The lead copies it into
    «Еженедельные отчёты», or posts it to the team chat with `POST /reports/team/telegram`."""
    team = await report_service.team_report(db, actor=me, cycle_ref=cycle)
    await db.commit()  # any lazy close (ADR 0014)
    return team_to_response(team)


@router.post("/reports/team/drafts", response_model=CreateDraftsResponse)
async def create_missing_drafts(
    data: CreateDraftsRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreateDraftsResponse:
    """Lead only: create a draft for every roster member who has none for this week or last week.
    Existing drafts are never overwritten; an older week is 409 `cycle_read_only`."""
    created = await report_service.create_missing_drafts(db, actor=me, cycle_ref=data.cycle)
    await db.commit()
    return CreateDraftsResponse(created=created)


def team_post_to_response(view: telegram_outbox_service.TeamPostView) -> TeamTelegramPostResponse:
    return TeamTelegramPostResponse(
        applied=view.applied,
        cycle_key=view.cycle_key,
        chat_title=view.chat_title,
        text_sha256=view.text_sha256,
        binding_gen=view.binding_gen,
        parts=[TelegramPartPreview(text=p.text, chars=p.chars) for p in view.parts],
        submitted=view.submitted,
        expected=view.expected,
        posted=(
            PostedInfo(
                posted_at=view.posted.posted_at,
                posted_by=view.posted.posted_by,
                chat_title=view.posted.chat_title,
            )
            if view.posted is not None
            else None
        ),
        queued=view.queued,
        unknown_parts=view.unknown_parts,
    )


@router.post("/reports/team/telegram", response_model=TeamTelegramPostResponse)
async def post_team_report_telegram(
    data: TeamTelegramPostRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamTelegramPostResponse:
    """Lead only: preview the team report as the exact messages the team chat will get
    (`confirm=false`, nothing written), or queue them (`confirm=true` with the preview's
    `text_sha256`, its `binding_gen` and its `cycle_key` as `cycle`); the worker posts them in
    order. The same text again for the week to the same chat is 409 `already_posted` (with
    `posted_at`, `posted_by` and `chat_title`); 409 `team_chat_changed` (with the current
    `binding_gen`) when the team chat was bound again since the preview, 409 `report_changed`
    (with the current `text_sha256`) when the report changed since the preview, 409
    `team_chat_broken` while the bot can't post to the chat, 409 `team_chat_not_bound`, 422
    `text_sha256_required`, 422 `binding_gen_required`, 422 `nothing_to_post`, 503
    `telegram_unavailable`."""
    view = await telegram_outbox_service.post_team_report(
        db,
        actor=me,
        cycle_ref=data.cycle,
        confirm=data.confirm,
        text_sha256=data.text_sha256,
        binding_gen=data.binding_gen,
    )
    await db.commit()  # the queued parts, and any lazy close (ADR 0014)
    return team_post_to_response(view)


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
    data: ReportRegenerateRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReportResponse:
    """Rebuild «Что сделано» and «Что планируем» from my activity and clear «Сложности».
    A stale `revision` is 409 `stale_draft`, so an edit saved elsewhere is never discarded."""
    view = await report_service.regenerate_report(
        db, actor=me, report_id=report_id, revision=data.revision
    )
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
