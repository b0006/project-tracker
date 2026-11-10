"""The calendar subscription (Phase 7, CAL-06; D-26, D-27, A11, A12, Pitfall 9).

Each user may hold one secret feed URL, `<PUBLIC_API_URL>/api/v1/calendar/ulcal_<43>.ics`, that a
calendar app (Google, Apple, Outlook) fetches with no session. The token is a read credential:
it is shown once (`create_feed` answers it, nothing else ever does), only its sha256
(`core.security.hash_secret`) is stored in `calendar_feeds.token_sha256`, and it is never logged
or used as a rate-limit key in raw form. A regenerate replaces the stored hash in the same flush,
so the old URL dies atomically; a revoke deletes the row.

The feed carries exactly the meetings the owner attends (a `team` meeting, or a `selected` one
that lists them; the same rule for a lead, who sees more meetings than they attend), from
`WINDOW_BACK` before now to `WINDOW_AHEAD` after it, one event per occurrence. It carries no
attendee, organizer, username, email, RSVP or reason: only the meeting's own fields.

`load_feed` reads everything into plain frozen data (no ORM object leaves it) and touches
`last_fetched_at` at most once per `TOUCH_INTERVAL`; the route then commits, so the BEGIN
IMMEDIATE transaction ends before `render_feed` (pure) builds the calendar (Pitfall 9).
Services flush, adapters commit.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import delete, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import ics, recurrence
from ..core.config import settings
from ..core.security import hash_secret
from ..models import User
from ..models.meeting import CalendarFeed, Meeting, MeetingAttendee, MeetingChange
from . import meeting_service

TOKEN_PREFIX = "ulcal_"
# `secrets.token_urlsafe(32)` is 43 characters of the URL-safe base64 alphabet (256 bits).
TOKEN_RE = re.compile(r"ulcal_[A-Za-z0-9_-]{43}", re.ASCII)
TOUCH_INTERVAL = timedelta(hours=1)
WINDOW_BACK = timedelta(days=30)
WINDOW_AHEAD = timedelta(days=180)
FEED_PATH = "/api/v1/calendar/{token}.ics"

# The change kinds that touch an occurrence (D-27 SEQUENCE / DTSTAMP): a series edit or cancel
# touches every occurrence, a skip, move or restore only its own date. `notes` and `rsvp` rows
# change nothing a calendar shows.
SERIES_KINDS = ("edit", "cancel")
OCCURRENCE_KINDS = ("skip", "move", "restore")
_LOADED_KINDS = ("create", *SERIES_KINDS, *OCCURRENCE_KINDS)


def _at(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


# ── The token ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class FeedStatus:
    active: bool
    created_at: datetime | None
    last_fetched_at: datetime | None


async def _row(db: AsyncSession, user_id: int) -> CalendarFeed | None:
    return await db.get(CalendarFeed, user_id)


async def create_feed(
    db: AsyncSession, *, actor: User, now: datetime | None = None
) -> tuple[str, CalendarFeed]:
    """Create the caller's feed, or regenerate it: a new 256-bit token whose sha256 replaces the
    old one in the same flush, so the old URL answers 404 at once. Answers the raw token (the
    only time it exists outside the caller's calendar app) and the row."""
    at = _at(now)
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = await _row(db, actor.id)
    if row is None:
        row = CalendarFeed(user_id=actor.id, token_sha256=hash_secret(raw), created_at=at)
        db.add(row)
    else:
        row.token_sha256 = hash_secret(raw)
        row.created_at = at
        row.last_fetched_at = None
    await db.flush()
    return raw, row


def feed_urls(raw: str) -> tuple[str, str]:
    """The `https://` feed URL of a raw token and its `webcal://` twin (same host and path)."""
    base = settings.PUBLIC_API_URL.rstrip("/")
    url = base + FEED_PATH.format(token=raw)
    parts = urlsplit(url)
    webcal = f"webcal://{parts.netloc}{parts.path}"
    return url, webcal


async def feed_status(db: AsyncSession, *, actor: User) -> FeedStatus:
    """Whether the caller has a feed, since when, and when a calendar app last fetched it
    (to the hour). Never the token: only its hash exists."""
    row = await _row(db, actor.id)
    if row is None:
        return FeedStatus(active=False, created_at=None, last_fetched_at=None)
    return FeedStatus(active=True, created_at=row.created_at, last_fetched_at=row.last_fetched_at)


async def revoke_feed(db: AsyncSession, *, actor: User) -> bool:
    """Revoke the caller's feed. True when there was one."""
    result = await db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == actor.id))
    await db.flush()
    return bool(result.rowcount)


async def revoke_for_user(db: AsyncSession, *, user_id: int) -> None:
    """Revoke a user's feed (a lead password reset or a deactivation, D-26)."""
    await db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == user_id))
    await db.flush()


# ── The feed ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class FeedChange:
    kind: str
    occurrence_date: date | None
    created_at: datetime


@dataclass(frozen=True)
class FeedMeeting:
    id: int
    title: str
    agenda_md: str
    call_url: str | None
    rule: recurrence.SeriesRule
    exceptions: tuple[recurrence.ExceptionRule, ...]
    cancelled_at: datetime | None
    created_at: datetime
    changes: tuple[FeedChange, ...]


@dataclass(frozen=True)
class FeedData:
    """Everything `render_feed` needs, as plain values (no ORM object, no session)."""

    window_start: datetime
    window_end: datetime
    ui_url: str
    meetings: tuple[FeedMeeting, ...]
    # The fetch's instant: past the occurrence cap the feed keeps the calls nearest to it (R2
    # IN-06). None keeps the earliest (every occurrence counts as not over yet).
    now: datetime | None = None


def _well_formed(raw: object) -> bool:
    return isinstance(raw, str) and TOKEN_RE.fullmatch(raw) is not None


async def load_feed(
    db: AsyncSession, *, raw_token: str, now: datetime | None = None
) -> FeedData | None:
    """The feed of a raw token, or None for every failure alike: malformed, unknown, revoked or
    regenerated, and an owner who is deactivated, the system user or waiting on a forced
    password change. Touches `last_fetched_at` when it is unset or older than `TOUCH_INTERVAL`
    (flush only; the caller commits before rendering)."""
    if not _well_formed(raw_token):
        return None
    feed = (
        await db.execute(
            select(CalendarFeed).where(CalendarFeed.token_sha256 == hash_secret(raw_token))
        )
    ).scalar_one_or_none()
    if feed is None:
        return None
    owner = await db.get(User, feed.user_id)
    if owner is None or not owner.is_active or owner.is_system or owner.must_change_password:
        return None

    at = _at(now)
    if feed.last_fetched_at is None or at - feed.last_fetched_at >= TOUCH_INTERVAL:
        feed.last_fetched_at = at
        await db.flush()

    start, end = at - WINDOW_BACK, at + WINDOW_AHEAD
    listed = exists().where(
        MeetingAttendee.meeting_id == Meeting.id, MeetingAttendee.user_id == owner.id
    )
    meetings = list(
        (
            await db.execute(
                select(Meeting)
                .where(
                    or_(Meeting.audience == "team", listed),
                    or_(Meeting.cancelled_at.is_(None), Meeting.cancelled_at >= start),
                )
                .order_by(Meeting.id)
            )
        ).scalars()
    )
    ids = [m.id for m in meetings]
    exceptions = await meeting_service.exception_rules(db, ids)
    changes: dict[int, list[FeedChange]] = {i: [] for i in ids}
    if ids:
        rows = await db.execute(
            select(
                MeetingChange.meeting_id,
                MeetingChange.kind,
                MeetingChange.occurrence_date,
                MeetingChange.created_at,
            )
            .where(MeetingChange.meeting_id.in_(ids), MeetingChange.kind.in_(_LOADED_KINDS))
            .order_by(MeetingChange.id)
        )
        for meeting_id, kind, day, created_at in rows:
            changes[meeting_id].append(FeedChange(kind, day, created_at))
    return FeedData(
        window_start=start,
        window_end=end,
        now=at,
        ui_url=settings.PUBLIC_UI_URL.rstrip("/"),
        meetings=tuple(
            FeedMeeting(
                id=m.id,
                title=m.title,
                agenda_md=m.agenda_md or "",
                call_url=m.call_url,
                rule=meeting_service.rule_of(m),
                exceptions=tuple(exceptions[m.id]),
                cancelled_at=m.cancelled_at,
                created_at=m.created_at,
                changes=tuple(changes[m.id]),
            )
            for m in meetings
        ),
    )


def _touches(change: FeedChange, day: date) -> bool:
    if change.kind in SERIES_KINDS:
        return True
    return change.kind in OCCURRENCE_KINDS and change.occurrence_date == day


def _stamp(meeting: FeedMeeting, day: date) -> tuple[int, datetime]:
    """SEQUENCE and DTSTAMP of one occurrence (D-27): the number of changes that touched it, and
    the last one's instant (the `create` row's, or the series' creation, when none did)."""
    touched = [c for c in meeting.changes if _touches(c, day)]
    if touched:
        return len(touched), max(c.created_at for c in touched)
    created = [c.created_at for c in meeting.changes if c.kind == "create"]
    return 0, created[0] if created else meeting.created_at


def _description(agenda: str, meeting: FeedMeeting, day: date, ui_url: str) -> str:
    """One occurrence's DESCRIPTION: the meeting's plain-text agenda (made once per meeting by
    `render_feed`, R1 WR-01) and the occurrence's link."""
    link = f"{ui_url}/meetings?occ={meeting.id}:{day.isoformat()}"
    return f"{agenda}\n\n{link}" if agenda else link


def _cancelled(meeting: FeedMeeting, occ: recurrence.Occurrence) -> bool:
    """A skipped occurrence, or one of a cancelled series that had not started when the series
    was cancelled (an occurrence that already took place stays confirmed)."""
    if occ.status == "skipped":
        return True
    return meeting_service.cancelled_by_series(meeting.cancelled_at, occ)


def render_feed(data: FeedData) -> str:
    """The whole calendar of a loaded feed (pure): one event per occurrence overlapping the
    window, skipped ones included as cancelled, sorted by start, then meeting id, at most
    `meeting_service.OCCURRENCES_MAX` (the ones nearest to `data.now`, coming calls first)."""
    found: list[tuple[datetime, int, ics.IcsEvent]] = []
    for meeting in data.meetings:
        agenda = ics.plain_text(meeting.agenda_md, ics.DESCRIPTION_MAX)  # once, not per occurrence
        for occ in recurrence.expand(
            meeting.rule,
            meeting.exceptions,
            start=data.window_start,
            end=data.window_end,
            include_skipped=True,
        ):
            sequence, dtstamp = _stamp(meeting, occ.occurrence_date)
            event = ics.IcsEvent(
                uid=ics.event_uid(meeting.id, occ.occurrence_date),
                dtstamp=dtstamp,
                start=occ.start,
                end=occ.end,
                sequence=sequence,
                summary=meeting.title,
                description=_description(agenda, meeting, occ.occurrence_date, data.ui_url),
                url=meeting.call_url,
                status="CANCELLED" if _cancelled(meeting, occ) else "CONFIRMED",
            )
            found.append((occ.start, meeting.id, event))
    found.sort(key=lambda item: (item[0], item[1]))
    found = meeting_service.cap_occurrences(  # the nearest to now kept (R2 IN-06)
        found,
        "feed",
        now=data.now or data.window_start,
        end_of=lambda item: item[2].end,
    )
    return ics.render_calendar(event for _, _, event in found)
