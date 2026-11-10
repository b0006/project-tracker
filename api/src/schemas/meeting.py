"""Meeting calendar shapes (Phase 7, D-10, D-16).

A meeting is a series stored in the organizer's zone: `start_local` is the first occurrence's
wall time (`YYYY-MM-DDTHH:MM`) in `tz`, never a UTC instant. An occurrence is keyed by its
original local date (`occurrence_date`, stable across a move) and carries its UTC `start` /
`end`, the organizer's wall time (`start_local`) and zone (`tz`), so every client formats the
time in the viewer's zone and shows the organizer's alongside (D-07). Meeting text (title,
agenda) is people-written and returned as stored, never rendered by the API.

The request body has loose caps only; the real rules and their codes live in `meeting_service`
(422 `invalid_meeting_title`, `invalid_meeting_kind`, `invalid_timezone`, `invalid_input` with
`field: "start_local"`, `invalid_meeting_duration`, `invalid_recurrence`, `invalid_attendees`
with `ids`, `invalid_call_url`, `meeting_too_long` with `field`, `unknown_doc`).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, StrictBool

if TYPE_CHECKING:
    from ..services.meeting_service import (
        AttendeeView,
        EditResult,
        MeetingPrefsView,
        NotesView,
        OccurrenceDetailView,
        OccurrenceView,
        PersonView,
        RsvpCountsView,
        SeriesView,
    )


class MeetingCreate(BaseModel):
    """`POST /meetings` (lead only). `tz` left out is the lead's own zone; `recurrence` left out
    is `once` and `audience` `team`. `attendee_ids` lists the people of a `selected` meeting
    (1 to 50 active users; none for `team`). Any other key is 422 `invalid_input`."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(None, max_length=500)
    kind: str | None = Field(None, max_length=50)
    tz: str | None = Field(None, max_length=200)
    start_local: str | None = Field(None, max_length=50, description="YYYY-MM-DDTHH:MM in `tz`")
    duration_min: int | None = None
    recurrence: str | None = Field(None, max_length=50)
    until_date: str | None = Field(None, max_length=50, description="YYYY-MM-DD, inclusive")
    audience: str | None = Field(None, max_length=50)
    attendee_ids: list[int] | None = Field(None, max_length=200)
    call_url: str | None = Field(None, max_length=2000)
    agenda_md: str | None = Field(None, max_length=20_000)
    doc_path: str | None = Field(None, max_length=400)


class MeetingPatch(MeetingCreate):
    """`PATCH /meetings/{id}` (lead only): the `revision` you loaded (422 `revision_required`
    without it, 409 `stale_meeting` with the current `revision` when it is old) and any of the
    create fields. A left-out field is kept; an explicit null clears `until_date`, `call_url`
    and `doc_path`, and `agenda_md: ""` clears the agenda. The edit applies to every occurrence
    of the series; a skip or a move of one occurrence is the exception route."""

    revision: int | None = None


class Orphaned(BaseModel):
    """How many stored answers and one-off changes (skips, moves) this edit hides: their dates
    were series dates before the edit and are not after it. They are kept, inactive."""

    rsvps: int
    exceptions: int


class ExceptionPut(BaseModel):
    """`PUT /meetings/{id}/occurrences/{date}/exception` (lead only): `action` `skip` or `move`.
    A move takes `start_local` (`YYYY-MM-DDTHH:MM` in the meeting's zone; it may fall on another
    date) and optionally `duration_min` (5 to 480; left out keeps the series' duration). Any
    other key is 422 `invalid_input`; the rules and their codes live in `meeting_service`."""

    model_config = ConfigDict(extra="forbid")

    action: str | None = Field(None, max_length=50, description="skip | move")
    start_local: str | None = Field(None, max_length=50, description="YYYY-MM-DDTHH:MM in `tz`")
    duration_min: int | None = None


class RsvpPut(BaseModel):
    """`PUT /meetings/{id}/occurrences/{date}/rsvp`: your own answer for one occurrence,
    `going`, `maybe` or `cant`, with an optional `reason` (at most 300 characters). A `reason`
    left out keeps the stored one; null or blank clears it.
    Anything else is 422 `invalid_rsvp`; any other key, a user field included, is 422
    `invalid_input` (you only ever answer for yourself)."""

    model_config = ConfigDict(extra="forbid")

    response: str | None = Field(None, max_length=50, description="going | maybe | cant")
    reason: str | None = Field(None, max_length=1000)


class MeetingPrefs(BaseModel):
    """Your meeting reminder switches (D-23): the reminder a day before and 15 minutes before
    (each off on every channel, the bell and Telegram), and whether the 15-minute one reaches
    you through the Telegram quiet hours. `quiet_hours` is the team's quiet window (`22-09` in
    the team zone), null when quiet hours are off. Change notices are not switchable."""

    remind_24h: bool
    remind_15m: bool
    quiet_bypass: bool
    quiet_hours: str | None


class MeetingPrefsPut(BaseModel):
    """`PUT /meetings/prefs`: any of the three switches as true or false; the others are kept.
    An empty body, a non-boolean or any other key is 422 `invalid_input`."""

    model_config = ConfigDict(extra="forbid")

    remind_24h: StrictBool | None = None
    remind_15m: StrictBool | None = None
    quiet_bypass: StrictBool | None = None


class NotesResult(BaseModel):
    """`POST /meetings/{id}/occurrences/{date}/notes` (lead only): the Docs path of the
    occurrence's notes, and whether this call made the page (`created: false` when the
    occurrence already had notes, or a page already sat at the path and was only linked)."""

    notes_path: str
    created: bool


class CalendarFeedCreated(BaseModel):
    """`POST /calendar/feed`: your calendar subscription URL, shown this once (only a hash of
    its secret is kept, so it can never be shown again; regenerate to get a new one, which
    stops the old URL at once). `webcal_url` is the same feed for apps that open `webcal://`."""

    url: str
    webcal_url: str
    created_at: datetime


class CalendarFeedStatus(BaseModel):
    """`GET /calendar/feed`: whether you have a calendar subscription, since when, and when a
    calendar app last fetched it (updated at most once an hour). Never the URL."""

    active: bool
    created_at: datetime | None
    last_fetched_at: datetime | None


class MeetingPerson(BaseModel):
    id: int
    username: str
    name: str
    avatar_color: str | None


class RsvpCounts(BaseModel):
    going: int
    maybe: int
    cant: int
    none: int  # attendees with no answer


class MeetingOccurrence(BaseModel):
    """One occurrence the caller may see. `status`: scheduled | moved | skipped (leads only) |
    cancelled (the series was cancelled before this occurrence started; shown for 7 days after.
    One that started before the cancel was held and keeps its status). `moved_from` is the original
    UTC start of a moved occurrence. `notes_path` / `doc_path` are null when the caller cannot
    see that Docs page."""

    meeting_id: int
    occurrence_date: date
    start: datetime
    end: datetime
    start_local: str
    tz: str
    title: str
    kind: str
    recurrence: str
    duration_min: int
    call_url: str | None
    status: str
    moved_from: datetime | None
    my_rsvp: str | None
    # The reason of your own answer (null when none or you have not answered), so a list row can
    # re-send or show it (R1 WR-01).
    my_reason: str | None
    rsvp_counts: RsvpCounts
    notes_path: str | None
    doc_path: str | None
    is_attendee: bool


class OccurrenceAttendee(BaseModel):
    user: MeetingPerson
    response: str | None  # going | maybe | cant, or null: no answer
    reason: str | None


class MeetingOccurrenceDetail(MeetingOccurrence):
    """`GET /meetings/{id}/occurrences/{date}`: the occurrence with the agenda, the organizer and
    every attendee with their answer (who is coming is visible to everyone who sees the
    meeting, D-18)."""

    agenda_md: str
    organizer: MeetingPerson
    audience: str
    until_date: date | None
    revision: int
    cancelled_at: datetime | None
    cancelled_by: MeetingPerson | None
    attendees: list[OccurrenceAttendee]


class MeetingSeries(BaseModel):
    """A series: its fields, the selected people (empty for `team`), the organizer, the
    `revision` an edit sends back and the next 10 occurrences from now."""

    id: int
    title: str
    kind: str
    tz: str
    start_local: str
    duration_min: int
    recurrence: str
    until_date: date | None
    audience: str
    attendees: list[MeetingPerson]
    call_url: str | None
    agenda_md: str
    doc_path: str | None
    organizer: MeetingPerson
    revision: int
    cancelled_at: datetime | None
    cancelled_by: MeetingPerson | None
    created_at: datetime
    updated_at: datetime
    next_occurrences: list[MeetingOccurrence]


class MeetingEditResult(BaseModel):
    """`PATCH /meetings/{id}`: the series after the edit and what the edit orphaned."""

    meeting: MeetingSeries
    orphaned: Orphaned


def _person(view: PersonView) -> MeetingPerson:
    return MeetingPerson(
        id=view.id, username=view.username, name=view.name, avatar_color=view.avatar_color
    )


def _counts(view: RsvpCountsView) -> RsvpCounts:
    return RsvpCounts(going=view.going, maybe=view.maybe, cant=view.cant, none=view.none)


def _occurrence_fields(view: OccurrenceView) -> dict:
    return {
        "meeting_id": view.meeting_id,
        "occurrence_date": view.occurrence_date,
        "start": view.start,
        "end": view.end,
        "start_local": view.start_local,
        "tz": view.tz,
        "title": view.title,
        "kind": view.kind,
        "recurrence": view.recurrence,
        "duration_min": view.duration_min,
        "call_url": view.call_url,
        "status": view.status,
        "moved_from": view.moved_from,
        "my_rsvp": view.my_rsvp,
        "my_reason": view.my_reason,
        "rsvp_counts": _counts(view.rsvp_counts),
        "notes_path": view.notes_path,
        "doc_path": view.doc_path,
        "is_attendee": view.is_attendee,
    }


def occurrence_out(view: OccurrenceView) -> MeetingOccurrence:
    return MeetingOccurrence(**_occurrence_fields(view))


def _attendee(view: AttendeeView) -> OccurrenceAttendee:
    return OccurrenceAttendee(user=_person(view.user), response=view.response, reason=view.reason)


def occurrence_detail_out(view: OccurrenceDetailView) -> MeetingOccurrenceDetail:
    return MeetingOccurrenceDetail(
        **_occurrence_fields(view.occurrence),
        agenda_md=view.agenda_md,
        organizer=_person(view.organizer),
        audience=view.audience,
        until_date=view.until_date,
        revision=view.revision,
        cancelled_at=view.cancelled_at,
        cancelled_by=_person(view.cancelled_by) if view.cancelled_by is not None else None,
        attendees=[_attendee(a) for a in view.attendees],
    )


def series_out(view: SeriesView) -> MeetingSeries:
    return MeetingSeries(
        id=view.id,
        title=view.title,
        kind=view.kind,
        tz=view.tz,
        start_local=view.start_local,
        duration_min=view.duration_min,
        recurrence=view.recurrence,
        until_date=view.until_date,
        audience=view.audience,
        attendees=[_person(p) for p in view.attendees],
        call_url=view.call_url,
        agenda_md=view.agenda_md,
        doc_path=view.doc_path,
        organizer=_person(view.organizer),
        revision=view.revision,
        cancelled_at=view.cancelled_at,
        cancelled_by=_person(view.cancelled_by) if view.cancelled_by is not None else None,
        created_at=view.created_at,
        updated_at=view.updated_at,
        next_occurrences=[occurrence_out(o) for o in view.next_occurrences],
    )


def edit_result_out(result: EditResult) -> MeetingEditResult:
    return MeetingEditResult(
        meeting=series_out(result.series),
        orphaned=Orphaned(rsvps=result.orphaned_rsvps, exceptions=result.orphaned_exceptions),
    )


def prefs_out(view: MeetingPrefsView) -> MeetingPrefs:
    return MeetingPrefs(
        remind_24h=view.remind_24h,
        remind_15m=view.remind_15m,
        quiet_bypass=view.quiet_bypass,
        quiet_hours=view.quiet_hours,
    )


def notes_out(view: NotesView) -> NotesResult:
    return NotesResult(notes_path=view.notes_path, created=view.created)
