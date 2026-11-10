"""/api/v1/notifications — inbox + mark-read + unread-count.

Ticket notifications carry their event; a notice without one (`report_reminder`, D-06;
`member_joined`, D-21; `daily_reminder`; the five meeting notices, Phase 7 D-21) carries
`event: null` and its `link`. A `member_joined` row also carries `subject_user` (who registered,
D-32), or null when that account is gone; a `meeting_rsvp` row names who answered the same way.
A meeting notice carries `meeting` (null when the meeting is gone or the reader may no longer
see it, D-09) and its `payload`; `meeting.occurrence` is the payload's occurrence as it stands
now (R1 WR-06), computed from the meetings' exceptions. Events, subjects, meetings and the
meetings' exceptions are each loaded in one IN query.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...core import recurrence
from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import ActivityEvent, Meeting, Notification, User
from ...schemas import (
    EventResponse,
    MarkReadRequest,
    NotificationMeeting,
    NotificationOccurrence,
    NotificationResponse,
    NotificationSubjectUser,
    UnreadCountResponse,
)
from ...services import meeting_service

router = APIRouter()


def _occurrence(
    meeting: Meeting,
    payload: object,
    exceptions: dict[int, list[recurrence.ExceptionRule]],
) -> NotificationOccurrence | None:
    """The occurrence a meeting notice's payload names, as it stands now (R1 WR-06)."""
    day = meeting_service.occurrence_key(
        payload.get("occurrence_date") if isinstance(payload, dict) else None
    )
    if day is None:
        return None
    try:
        occ = recurrence.occurrence_on(
            meeting_service.rule_of(meeting), exceptions.get(meeting.id, []), day
        )
    except Exception:  # a meeting that can no longer be expanded: no state to show
        return None
    if occ is None:
        return None
    return NotificationOccurrence(
        status=meeting_service.occurrence_status(meeting, occ), start=occ.start, end=occ.end
    )


def _meeting_out(
    meeting: Meeting, payload: object, exceptions: dict[int, list[recurrence.ExceptionRule]]
) -> NotificationMeeting:
    return NotificationMeeting(
        id=meeting.id,
        title=meeting.title,
        call_url=meeting.call_url,
        tz=meeting.tz,
        recurrence=meeting.recurrence,
        duration_min=meeting.duration_min,
        cancelled=meeting.cancelled_at is not None,
        occurrence=_occurrence(meeting, payload, exceptions),
    )


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    unread: bool | None = None,
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationResponse]:
    stmt = (
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    if unread is True:
        stmt = stmt.where(Notification.read_at.is_(None))
    if unread is False:
        stmt = stmt.where(Notification.read_at.is_not(None))

    rows = (await db.execute(stmt)).scalars().all()
    ids = [n.event_id for n in rows if n.event_id is not None]
    events_by_id: dict[int, ActivityEvent] = {}
    if ids:
        ev_rows = (
            (await db.execute(select(ActivityEvent).where(ActivityEvent.id.in_(ids))))
            .scalars()
            .all()
        )
        events_by_id = {e.id: e for e in ev_rows}

    # The accounts the event-less notices are about (`member_joined`), in one IN query.
    subject_ids = {n.subject_user_id for n in rows if n.subject_user_id is not None}
    subjects_by_id: dict[int, User] = {}
    if subject_ids:
        user_rows = (await db.execute(select(User).where(User.id.in_(subject_ids)))).scalars().all()
        subjects_by_id = {u.id: u for u in user_rows}

    # The meetings the meeting notices are about, in one IN query, through the one meeting
    # visibility filter (D-09): someone taken off a `selected` meeting no longer sees it here.
    meeting_ids = {n.meeting_id for n in rows if n.meeting_id is not None}
    meetings_by_id: dict[int, Meeting] = {}
    if meeting_ids:
        meeting_rows = (
            (
                await db.execute(
                    select(Meeting).where(
                        Meeting.id.in_(meeting_ids), meeting_service.visible_clause(current_user)
                    )
                )
            )
            .scalars()
            .all()
        )
        meetings_by_id = {m.id: m for m in meeting_rows}
    exceptions = (
        await meeting_service.exception_rules(db, sorted(meetings_by_id)) if meetings_by_id else {}
    )

    out: list[NotificationResponse] = []
    for n in rows:
        # A row with no event (the report reminder, D-06) is served with its link. A row whose
        # event is gone is skipped, as before (the FK cascade normally removes it first).
        ev = events_by_id.get(n.event_id) if n.event_id is not None else None
        if n.event_id is not None and ev is None:
            continue
        subject = subjects_by_id.get(n.subject_user_id) if n.subject_user_id is not None else None
        meeting = meetings_by_id.get(n.meeting_id) if n.meeting_id is not None else None
        out.append(
            NotificationResponse(
                id=n.id,
                user_id=n.user_id,
                event_id=n.event_id,
                reason=n.reason,
                read_at=n.read_at,
                created_at=n.created_at,
                event=EventResponse.model_validate(ev) if ev is not None else None,
                link=n.link,
                subject_user=(
                    NotificationSubjectUser(
                        id=subject.id,
                        username=subject.username,
                        name=subject.name,
                        github_login=subject.github_login,
                    )
                    if subject is not None
                    else None
                ),
                meeting=(
                    _meeting_out(meeting, n.payload_json, exceptions)
                    if meeting is not None
                    else None
                ),
                payload=n.payload_json,
            )
        )
    return out


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UnreadCountResponse:
    stmt = (
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
    )
    count = (await db.execute(stmt)).scalar_one()
    return UnreadCountResponse(count=count)


@router.post("/read", status_code=204)
async def mark_read(
    data: MarkReadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    if not data.ids:
        return
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.id.in_(data.ids),
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()


@router.post("/read-all", status_code=204)
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()
