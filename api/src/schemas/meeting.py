"""Meeting calendar shapes (Phase 7, D-10, D-16).

A meeting is a series stored in the organizer's zone: `start_local` is the first occurrence's
wall time (`YYYY-MM-DDTHH:MM`) in `tz`, never a UTC instant. An occurrence is keyed by its
original local date (`occurrence_date`, stable across a move) and carries its UTC `start` /
`end`, the organizer's wall time (`start_local`) and zone (`tz`), so every client formats the
time in the viewer's zone and shows the organizer's alongside (D-07). Meeting text (title,
agenda) is people-written and returned as stored, never rendered by the API.

The lead-only bodies (`MeetingCreate`, `MeetingPatch`, `ExceptionPut`) are loose on purpose (R1
WR-04, WR-07, IN-01; the Phase 5.4 `TeamSettingsPatch` pattern): every value is `Any` and any
key and any JSON value get through, so `meeting_service` checks `require_lead` before anything
in the body and a member gets 403 for any well-formed JSON body (a missing or non-JSON body is
the framework's 422 for everyone, before the handler). The published schema stays a closed object of the
documented types. The service then refuses an unknown key (422 `invalid_input`) and checks each
value strictly with its own code (422 `invalid_meeting_title`, `invalid_meeting_kind`,
`invalid_timezone` with `field: "tz"`, `invalid_input` with `field` for a malformed
`start_local`, a non-text agenda or a non-integer `revision`, `invalid_meeting_duration`,
`invalid_recurrence`, `invalid_attendees` with `ids`, `invalid_call_url`, `meeting_too_long`
with `field`, `unknown_doc`, `invalid_occurrence_move` with `reason`): a bool or a float is
never an integer, and no length cap here pre-empts those codes.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, WithJsonSchema, model_validator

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


# The key a JSON body that is not an object is put under: never a field, so the service refuses
# it after the role check (a member's `[1]` is 403, a lead's 422 `invalid_input`).
NOT_AN_OBJECT_KEY = "<not an object>"


def _closed_object(schema: dict[str, Any]) -> None:
    """The models keep unknown keys only so the service can refuse them after the role check;
    the published contract is a closed object."""
    schema["additionalProperties"] = False


def _nullable(schema: dict[str, Any], description: str | None = None) -> WithJsonSchema:
    out: dict[str, Any] = {"anyOf": [schema, {"type": "null"}]}
    if description:
        out["description"] = description
    return WithJsonSchema(out)


_STR = _nullable({"type": "string"})
_INT = _nullable({"type": "integer"})
_LOCAL = _nullable({"type": "string"}, "YYYY-MM-DDTHH:MM in `tz`")


class _LeadBody(BaseModel):
    """A lead-only meeting body, checked by `meeting_service` after `require_lead` (R1 WR-04)."""

    model_config = ConfigDict(extra="allow", json_schema_extra=_closed_object)

    @model_validator(mode="before")
    @classmethod
    def _any_json_body(cls, data: Any) -> Any:
        """A JSON body that is not an object (`[1]`, `"x"`, `null`) becomes one unknown key, so
        it reaches the service and a member still gets 403 before the lead's 422. An empty body
        or malformed JSON never gets here: FastAPI answers 422 first."""
        return data if isinstance(data, dict) else {NOT_AN_OBJECT_KEY: True}


class MeetingCreate(_LeadBody):
    """`POST /meetings` (lead only). `tz` left out is the lead's own zone; `recurrence` left out
    is `once` and `audience` `team`. `attendee_ids` lists the people of a `selected` meeting
    (1 to 50 active users; none for `team`). Any other key is 422 `invalid_input`."""

    title: Annotated[Any, _STR] = None
    kind: Annotated[Any, _STR] = None
    tz: Annotated[Any, _STR] = None
    start_local: Annotated[Any, _LOCAL] = None
    duration_min: Annotated[Any, _INT] = None
    recurrence: Annotated[Any, _STR] = None
    until_date: Annotated[Any, _nullable({"type": "string"}, "YYYY-MM-DD, inclusive")] = None
    audience: Annotated[Any, _STR] = None
    attendee_ids: Annotated[Any, _nullable({"type": "array", "items": {"type": "integer"}})] = None
    call_url: Annotated[Any, _STR] = None
    agenda_md: Annotated[Any, _STR] = None
    doc_path: Annotated[Any, _STR] = None


class MeetingPatch(MeetingCreate):
    """`PATCH /meetings/{id}` (lead only): the `revision` you loaded (422 `revision_required`
    without it, 409 `stale_meeting` with the current `revision` when it is old) and any of the
    create fields. A left-out field is kept; an explicit null clears `until_date`, `call_url`
    and `doc_path`, and `agenda_md: ""` clears the agenda. The edit applies to every occurrence
    of the series; a skip or a move of one occurrence is the exception route."""

    revision: Annotated[Any, _INT] = None


class Orphaned(BaseModel):
    """How many stored answers and one-off changes (skips, moves) of occurrences not over yet
    this edit hides: their dates were series dates before the edit and are not after it. They
    are kept, inactive; those of calls already over are history and not counted."""

    rsvps: int
    exceptions: int


class ExceptionPut(_LeadBody):
    """`PUT /meetings/{id}/occurrences/{date}/exception` (lead only): `action` `skip` or `move`.
    A move takes `start_local` (`YYYY-MM-DDTHH:MM` in the meeting's zone; it may fall on another
    date) and optionally `duration_min` (5 to 480; left out keeps the series' duration). Any
    other key is 422 `invalid_input`; the rules and their codes live in `meeting_service`."""

    action: Annotated[Any, _nullable({"type": "string"}, "skip | move")] = None
    start_local: Annotated[Any, _LOCAL] = None
    duration_min: Annotated[Any, _INT] = None


class RsvpPut(BaseModel):
    """`PUT /meetings/{id}/occurrences/{date}/rsvp`: your own answer for one occurrence,
    `going`, `maybe` or `cant`, with an optional `reason` (at most 300 characters). A `reason`
    left out keeps the stored one; null or blank clears it.
    Anything else is 422 `invalid_rsvp`; any other key, a user field included, is 422
    `invalid_input` (you only ever answer for yourself)."""

    model_config = ConfigDict(extra="forbid")

    # No length caps here (R1 IN-01): an over-long reason is the service's 422 `invalid_rsvp`.
    response: str | None = Field(None, description="going | maybe | cant")
    reason: str | None = None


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
    # True once the series is cancelled, on every row of it: an occurrence held before the
    # cancel keeps its own `status`, but it can no longer be answered (409 `meeting_cancelled`).
    series_cancelled: bool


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
        "series_cancelled": view.series_cancelled,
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
