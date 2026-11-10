"""/api/v1 meeting calendar (Phase 7, CAL-01..CAL-03; D-08..D-16).

A thin adapter over `meeting_service` (the same functions MCP, the ICS feed and the notify job
use). Only a lead creates, edits, cancels, skips, moves or restores (07-07): the lead bodies are
loose models (any key, any JSON value), so the service checks `require_lead` before it reads
the body or looks the meeting up, and a member's invalid body, or a missing meeting, is still
403 `forbidden` (R1 WR-04; only an empty body or malformed JSON is the framework's 422 first). Every signed-in user reads the meetings
they may see (D-09): a meeting they may not see answers 404 `not_found`, like one that does not
exist. Any attendee answers an occurrence for themselves (RSVP, 07-08, D-18). A lead makes an
occurrence's notes page in Docs (07-09, D-19). Handlers commit;
the service only flushes.

The handler names drive the generated hook names (`useCreateMeetingMutation`,
`useListMeetingsQuery`, …). The service module is imported whole so a handler name never
shadows a service function. `/meetings/prefs` is declared before every `/meetings/{meeting_id}`
route, so `prefs` is never parsed as a meeting id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas.meeting import (
    ExceptionPut,
    MeetingCreate,
    MeetingEditResult,
    MeetingOccurrence,
    MeetingOccurrenceDetail,
    MeetingPatch,
    MeetingPrefs,
    MeetingPrefsPut,
    MeetingSeries,
    NotesResult,
    RsvpPut,
    edit_result_out,
    notes_out,
    occurrence_detail_out,
    occurrence_out,
    prefs_out,
    series_out,
)
from ...services import meeting_service

router = APIRouter()


@router.post("/meetings", status_code=201, response_model=MeetingSeries)
async def create_meeting(
    body: MeetingCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingSeries:
    """Create a meeting (lead only): once, weekly or every two weeks, for the team or selected
    people, stored as the organizer's wall time in `tz` (default: your own zone). Answers the
    series with `revision` 1 and its next occurrences."""
    meeting = await meeting_service.create_meeting(db, actor=current_user, data=body.model_dump())
    view = await meeting_service.series_view(db, actor=current_user, meeting=meeting)
    await db.commit()
    return series_out(view)


@router.get("/meetings", response_model=list[MeetingOccurrence])
async def list_meetings(
    from_: str | None = Query(
        None,
        alias="from",
        description="YYYY-MM-DD (midnight in your zone) or an instant with Z or an offset",
    ),
    to: str | None = Query(
        None, description="YYYY-MM-DD (that day included) or an instant with Z or an offset"
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MeetingOccurrence]:
    """The occurrences you may see in the window, sorted by start. Default: from yesterday to
    14 days from today in your zone; at most 92 days, else 422 `invalid_range`."""
    views = await meeting_service.list_occurrences(
        db, actor=current_user, from_raw=from_, to_raw=to
    )
    return [occurrence_out(v) for v in views]


# Declared before every `/meetings/{meeting_id}` route: `prefs` is never read as an id.
@router.get("/meetings/prefs", response_model=MeetingPrefs)
async def get_meeting_prefs(
    current_user: User = Depends(get_current_user),
) -> MeetingPrefs:
    """Your meeting reminder switches (the day-before and 15-minute reminders, and whether the
    15-minute one reaches you through the Telegram quiet hours) and the team's `quiet_hours`
    (null when quiet hours are off). Also in `/auth/me` as `meeting_prefs`."""
    return prefs_out(meeting_service.get_prefs(current_user))


@router.put("/meetings/prefs", response_model=MeetingPrefs)
async def put_meeting_prefs(
    body: MeetingPrefsPut,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingPrefs:
    """Change any of your own reminder switches; the others are kept. An empty body or a value
    that is not true or false is 422 `invalid_input`."""
    view = await meeting_service.set_prefs(
        db, actor=current_user, changes=body.model_dump(exclude_unset=True)
    )
    await db.commit()
    return prefs_out(view)


@router.get("/meetings/{meeting_id}", response_model=MeetingSeries)
async def get_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingSeries:
    """One series with its people, `revision` and the next 10 occurrences. A meeting you may
    not see is 404 `not_found`, like one that does not exist."""
    view = await meeting_service.get_series(db, actor=current_user, meeting_id=meeting_id)
    return series_out(view)


@router.patch("/meetings/{meeting_id}", response_model=MeetingEditResult)
async def update_meeting(
    meeting_id: int,
    body: MeetingPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingEditResult:
    """Edit the whole series (lead only) with the `revision` you loaded. Answers the series and
    `orphaned {rsvps, exceptions}`: the stored answers and skips or moves of occurrences not
    over yet whose dates the new start date, recurrence or end date no longer has (kept, not
    shown; a time or zone change alone keeps every date). 422
    `revision_required` and the create codes; 409 `stale_meeting` (body `revision`),
    `meeting_cancelled`."""
    result = await meeting_service.update_meeting(
        db,
        actor=current_user,
        meeting_id=meeting_id,
        changes=body.model_dump(exclude_unset=True),
    )
    await db.commit()
    return edit_result_out(result)


@router.post("/meetings/{meeting_id}/cancel", response_model=MeetingSeries)
async def cancel_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingSeries:
    """Cancel the whole series (lead only). Soft: the meeting and its history are kept and its
    occurrences stay listed as `cancelled` for 7 days. No revision needed. 409
    `meeting_cancelled` when it already is."""
    view = await meeting_service.cancel_meeting(db, actor=current_user, meeting_id=meeting_id)
    await db.commit()
    return series_out(view)


@router.get(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}",
    response_model=MeetingOccurrenceDetail,
)
async def get_meeting_occurrence(
    meeting_id: int,
    occurrence_date: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingOccurrenceDetail:
    """One occurrence by its original local date (`YYYY-MM-DD`, stable across a move) with the
    agenda, the organizer and every attendee's answer. A meeting you may not see, or a date the
    series does not have, is 404 `not_found`."""
    view = await meeting_service.get_occurrence(
        db, actor=current_user, meeting_id=meeting_id, date_raw=occurrence_date
    )
    return occurrence_detail_out(view)


@router.put(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}/exception",
    response_model=MeetingOccurrenceDetail,
)
async def put_meeting_exception(
    meeting_id: int,
    occurrence_date: str,
    body: ExceptionPut,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingOccurrenceDetail:
    """Skip one occurrence or move it to a new start in the meeting's zone (lead only),
    keyed by its original date. Answers the occurrence. 422 `unknown_occurrence` (not a date of
    the series), `invalid_occurrence_move` (`reason`: `malformed`, `past` or `collision`),
    `invalid_meeting_duration`; 409 `occurrence_past`, `meeting_cancelled`."""
    view = await meeting_service.set_exception(
        db,
        actor=current_user,
        meeting_id=meeting_id,
        date_raw=occurrence_date,
        action=body.action,
        start_local=body.start_local,
        duration_min=body.duration_min,
        extra_keys=tuple(body.model_extra or ()),
    )
    await db.commit()
    return occurrence_detail_out(view)


@router.delete(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}/exception",
    response_model=MeetingOccurrenceDetail,
)
async def delete_meeting_exception(
    meeting_id: int,
    occurrence_date: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingOccurrenceDetail:
    """Undo a skip or a move (lead only; also on a cancelled meeting). Answers the restored
    occurrence. 404 `not_found` when there is nothing to undo; 409 `occurrence_past`."""
    view = await meeting_service.clear_exception(
        db, actor=current_user, meeting_id=meeting_id, date_raw=occurrence_date
    )
    await db.commit()
    return occurrence_detail_out(view)


@router.put(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}/rsvp",
    response_model=MeetingOccurrenceDetail,
)
async def put_meeting_rsvp(
    meeting_id: int,
    occurrence_date: str,
    body: RsvpPut,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingOccurrenceDetail:
    """Answer one occurrence for yourself (any attendee): `going`, `maybe` or `cant`, with an
    optional reason. Leave `reason` out to keep the one you gave; send null or "" to clear it.
    Allowed until the occurrence ends. Answers the occurrence with `my_rsvp`, `my_reason` and
    the counts. 404 `not_found` (a meeting you may not see); 409 `not_an_attendee`,
    `meeting_cancelled`, `occurrence_past`; 422 `unknown_occurrence`, `invalid_rsvp`."""
    sent = "reason" in body.model_fields_set  # R1 WR-01: a missing key keeps the stored reason
    view = await meeting_service.set_rsvp(
        db,
        actor=current_user,
        meeting_id=meeting_id,
        date_raw=occurrence_date,
        response=body.response,
        reason=body.reason if sent else meeting_service.KEEP_REASON,
    )
    await db.commit()
    return occurrence_detail_out(view)


@router.delete(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}/rsvp",
    response_model=MeetingOccurrenceDetail,
)
async def delete_meeting_rsvp(
    meeting_id: int,
    occurrence_date: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeetingOccurrenceDetail:
    """Clear your own answer for one occurrence (the same rules as answering). Answers the
    occurrence."""
    view = await meeting_service.clear_rsvp(
        db, actor=current_user, meeting_id=meeting_id, date_raw=occurrence_date
    )
    await db.commit()
    return occurrence_detail_out(view)


@router.post(
    "/meetings/{meeting_id}/occurrences/{occurrence_date}/notes",
    response_model=NotesResult,
)
async def create_meeting_notes(
    meeting_id: int,
    occurrence_date: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotesResult:
    """Make the Docs notes page of one occurrence from `meetings/template` (lead only), linked
    both ways: the page's first line links to the occurrence, the occurrence gets `notes_path`.
    Safe to repeat: an occurrence with notes, or a page already at the path, is only linked
    (`created: false`) and never overwritten. A 1:1's notes are lead-only. 409
    `notes_template_missing`, `meeting_cancelled`; 422 `unknown_occurrence`; 404 `not_found`."""
    view = await meeting_service.create_notes(
        db, actor=current_user, meeting_id=meeting_id, date_raw=occurrence_date
    )
    await db.commit()
    return notes_out(view)
