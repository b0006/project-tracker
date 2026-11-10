from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, computed_field

from ..core.ticket_keys import format_ticket_key


class EventResponse(BaseModel):
    id: int
    ticket_id: int
    actor_id: int | None
    kind: str
    payload_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}

    @computed_field
    @property
    def ticket_key(self) -> str:
        """`UL-{ticket_id}` (D-03); `NotificationResponse.event` carries it too."""
        return format_ticket_key(self.ticket_id)


class NotificationSubjectUser(BaseModel):
    """The account an event-less notice is about (`member_joined`: who registered, D-32)."""

    id: int
    username: str
    name: str
    github_login: str | None


class NotificationOccurrence(BaseModel):
    """The notice's occurrence as it stands now (R1 WR-06), computed on read: `status`
    scheduled | moved | skipped | cancelled (the series was cancelled before it started), and
    its current UTC `start` and `end` (a move may have changed both since the notice)."""

    status: str
    start: datetime
    end: datetime


class NotificationMeeting(BaseModel):
    """The meeting a meeting notice is about (D-21): enough for the bell to name it, offer the
    call link and word its time in the reader's zone (with `payload`). `duration_min` is the
    series' length, `cancelled` whether the series is cancelled, and `occurrence` the state now
    of the occurrence the payload names (null when the payload names none, or a date the series
    no longer has), so the bell offers Join only for a call that is still on, until its real
    end (R1 WR-06)."""

    id: int
    title: str
    call_url: str | None
    tz: str
    recurrence: str
    duration_min: int
    cancelled: bool
    occurrence: NotificationOccurrence | None = None


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    # NULL for a notice with no ticket event behind it (`report_reminder`, D-06; `member_joined`,
    # D-21; `daily_reminder`, Phase 5.4 D-16; the five meeting notices, Phase 7 D-21); such a row
    # carries `link` instead of `event`.
    event_id: int | None
    # Why this user got it (D-21): mention | review_requested | blocked_on_you | assigned |
    # watching | report_reminder | member_joined | daily_reminder | meeting_created |
    # meeting_changed | meeting_cancelled | meeting_reminder | meeting_rsvp.
    reason: str = "watching"
    read_at: datetime | None
    created_at: datetime
    event: EventResponse | None = None
    link: str | None = None
    # Set for `member_joined` (D-32: who registered) and `meeting_rsvp` (who answered); null for
    # every other reason, and when that account is gone.
    subject_user: NotificationSubjectUser | None = None
    # Set for the five meeting notices; null for every other reason, when the meeting is gone,
    # and when the reader may no longer see it (D-09: removed from a `selected` meeting).
    meeting: NotificationMeeting | None = None
    # The meeting notice's details (occurrence date, UTC start, old start, reminder lead, RSVP
    # answer), as the worker's `meeting_notify` job wrote them for this reader; null otherwise.
    payload: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


class UnreadCountResponse(BaseModel):
    count: int


class MarkReadRequest(BaseModel):
    ids: list[int]
