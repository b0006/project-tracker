"""The Telegram DM outbox (Phase 6, TG-02, TG-04; D-04..D-10 as amended by A1 and A2).

The bell is the source (D-05): `log_event` and `notification_service.notify_user` stay the only
`Notification` writers, and nothing here writes a notice or an event. The request path is not
touched, so a Telegram bug can never fail or slow a tracker write.

`fanout` (the worker's fan-out sub-step) reads the notices above `telegram_state.notify_watermark`
in id order, at most `FANOUT_BATCH` a run, and turns each one that needs someone into one
`outbound_telegram` `dm` row (`dedupe_key` `n:<notification id>`, insert-or-ignore). A notice
becomes a DM when:

- its reason is in `TELEGRAM_REASONS` and `wants_dm` agrees (A1: `assigned` only for the event
  that made the user an assignee, a `CREATE` with them in `payload.assignees` or an
  `ASSIGNEE_CHANGE` with them in `to - from`; every other event tags all assignees `assigned`,
  and those stay bell-only, Pitfall 1);
- its user is active, not the system user, linked (`telegram_chat_id`) and has DMs on;
- it is younger than `TELEGRAM_DM_MAX_AGE` (against the notice's time, so an outage never floods
  anyone and a row held for the night still goes, Pitfall 18). The claim checks the age again:
  a row that has been due for longer than `TELEGRAM_DM_MAX_AGE` (Telegram was off or down) fails
  `expired`, and so does a team part due for more than `TEAM_PART_MAX_AGE` (24 h), so turning
  Telegram back on sends nothing old (deploy WR-03).

Meeting notices (Phase 7, D-22, D-24, A7): a meeting DM's row carries `expires_at`, the
occurrence's start. A notice whose start has passed is not queued, and the claim fails a pending
row `expired` once its start has come. The 15-minute reminder of a user with
`meeting_15m_quiet_bypass` on is queued with `quiet_bypass`: due as soon as the interval allows,
and the claim sends it during the quiet window while that user's other due rows stay held.

A new row is due at `dm_not_before`: now, or the user's last sent DM plus
`TELEGRAM_DM_MIN_INTERVAL_SECONDS` (D-10), moved to the end of the quiet hours
(`TELEGRAM_QUIET_HOURS` in `TEAM_TZ`, `quiet_end`) when it falls inside them (D-11). So notices
of a night wait for the morning and leave as one digest, and a chat gets at most one DM a
minute.

The watermark moves past every notice read, whatever the outcome; ids are never reused since
0017 (A2), so `id > watermark` is exact. Each notice is turned into its row in its own savepoint:
one that cannot be rendered (a malformed payload, a bug) is logged by its id and the exception
class and skipped, and never rolls back the batch or the watermark (outbox WR-03). Without a bot token the fan-out writes no rows and moves
the watermark to `MAX(notifications.id)`, so turning Telegram on never replays history (D-26).

`claim_next_dm` and `record_dm` are the two transactions of the sender (`worker/telegram_outbox`,
the `worker/outbox.py` pattern): the claim picks the user with the oldest due `pending` row,
re-checks that they may still get DMs (else their pending rows are `skipped`, Pitfall 19),
re-checks the interval and the quiet hours (else their due rows wait, and the search goes on)
and marks their due rows `sending` under a lease with `attempts + 1`; the chat id is read from the
user at that moment and never stored on a row. The record turns the outcome into `sent`,
`failed` or a retry with `BACKOFF`; bodies are nulled at every final outcome.

The team report (`post_team_report`, `claim_next_team_part`, `record_team_part`): the lead's
confirm, carrying the preview's `text_sha256` and `binding_gen` (so neither the text nor the
chat changes between the preview and the confirm), queues one row per part under the posting
key `r:<binding gen>:<cycle>:<sha256>`, each recording the binding generation and the chat
title it is for. A part is sent only to that binding: an unbind, a rebind or a broken chat fails the
waiting parts at once (`telegram_service.fail_pending_team_parts`), and the claim fails any
part of another generation `chat_changed`. One posting goes out at a time, in part order. A
team part keeps its body until it is sent, so a re-post re-sends exactly the stored split of
the parts that surely did not arrive; a part whose outcome is unknown is never sent again.

Publications (Phase 12, D-05 revised, D-12, D-17, ADR 0030) are a second DM source beside the
bell, scoped to topic subscriptions (`publication_service`): `queue_publication` is the only way
one enters the outbox. A publication to a `user_dm` destination is an ordinary `dm` row with its
`destination_id` and `topic` and no notification, so every DM rule above applies to it
(eligibility, the interval it shares with the bell DMs, quiet hours, expiry, retries, unlink on
403). The claim sends a topic row alone, never merged into the per-chat bell digest, whose
"…and N more" line would otherwise drop it while `record_dm` marks it `sent`. Any other
destination kind has no sender yet and is refused.

The DM text is built by the pure `integrations.telegram_format`. It names the reason, the ticket
key and title, the actor and, for a mention, up to 300 characters of the comment: never an email
address, a token or lead-only data (D-08).

Services only flush: the worker commits.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import meeting_time, recurrence, timezones
from ..core.config import settings
from ..core.errors import ConflictError, ServiceUnavailableError, UnprocessableError
from ..core.ticket_keys import format_ticket_key
from ..integrations import telegram_format
from ..integrations.telegram_format import DmInput, cut_words, dm_line, u16
from ..models import (
    ActivityEvent,
    Comment,
    Meeting,
    MeetingRsvp,
    Notification,
    OutboundTelegram,
    TelegramDestination,
    TelegramSubscription,
    Ticket,
    User,
)
from . import meeting_service, publication_service, report_service, telegram_service
from .authz import Actor, require_lead

log = logging.getLogger("tracker.telegram")

# The reasons a DM is sent for (D-06). `watching`, `member_joined` and `daily_reminder` stay
# bell-only. The five meeting reasons come from the worker's `meeting_notify` job (Phase 7,
# D-22): it already applied the reminder switches, so they are not checked again here. Spelled
# out, and equal to `notification_service.MEETING_REASONS` (test_telegram_fanout locks it).
MEETING_REASONS = frozenset(
    {
        "meeting_created",
        "meeting_changed",
        "meeting_cancelled",
        "meeting_reminder",
        "meeting_rsvp",
    }
)
TELEGRAM_REASONS = (
    frozenset({"assigned", "mention", "review_requested", "blocked_on_you", "report_reminder"})
    | MEETING_REASONS
)
# The meeting notices that carry the call link (a cancel, a removal or an RSVP alert does not).
_JOIN_REASONS = frozenset({"meeting_created", "meeting_changed", "meeting_reminder"})
# The detail line of the notice to someone taken off a meeting (payload `scope` `removed`).
REMOVED_DETAIL = "You're no longer invited"
# How someone who answered "can't" reads when their account is gone.
SOMEONE = "Someone"
# The GitHub reasons whose DM names the PR.
_PR_REASONS = frozenset({"review_requested", "blocked_on_you"})
# Notices read per fan-out run.
FANOUT_BATCH = 200

# The sender (D-09, D-12): a claimed row is `sending` for this long; a retry waits BACKOFF[n-1]
# after the n-th attempt, and the MAX_ATTEMPTS-th failure is final.
CLAIM_LEASE = timedelta(seconds=60)
BACKOFF = (
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=10),
    timedelta(minutes=30),
)
MAX_ATTEMPTS = 5
# A 429 that names no wait (the client already defaults `retry_after` to this).
THROTTLE_WAIT_SECONDS = 5
# The due rows of one chat claimed at most at once (one digest shows 10 and counts the rest).
CLAIM_MAX_ROWS = 200
# How the built-in GitHub account reads in a DM.
GITHUB_ACTOR_NAME = "GitHub"
# `last_error` holds a short code only.
_ERROR_MAX = 64
# Team report parts go out in order, at least this far apart (D-10: a group takes 20 a minute).
TEAM_PART_GAP = timedelta(seconds=3)
# A team part still waiting this long after it became due is never sent (deploy WR-03): turning
# Telegram back on, or a long outage, must not post an old report. DMs use TELEGRAM_DM_MAX_AGE.
TEAM_PART_MAX_AGE = timedelta(hours=24)
# `last_error` of a row that waited too long to be sent.
EXPIRED = "expired"
# A queued meeting DM whose notice no longer holds at claim (R1 WR-02): the series was cancelled,
# the occurrence skipped or moved since, the reader taken off it, or (a reminder) they answered
# can't. It fails with this error instead of sending stale text with a Join link.
MEETING_CHANGED = "meeting_changed"
# `last_error` of a team part (A7, A8): the parts after a failed one, and a part that may or may
# not have arrived (a read timeout after the send, or a worker that died mid-send).
PREVIOUS_PART_FAILED = "previous_part_failed"
UNKNOWN_OUTCOME = "unknown_outcome"
# A waiting publication whose subscription is gone or turned off (Phase 12, D-16).
UNSUBSCRIBED = "unsubscribed"
# `telegram_state.team_last_error` when Telegram refused a part with 403 (the binding is broken).
TEAM_FORBIDDEN = "http_403"
# The client's error code for a 400 "chat not found": the chat is gone, handled like a 403.
CHAT_NOT_FOUND = "chat_not_found"
# The client's and the sender's codes of an `ambiguous` outcome (the request may have arrived).
AMBIGUOUS_ERRORS = frozenset({"read", "timeout", "decode", "client"})


def wants_dm(note: Notification, event: ActivityEvent | None) -> bool:
    """True when this bell notice is one the Telegram set sends (D-06 as amended by A1)."""
    if note.reason not in TELEGRAM_REASONS:
        return False
    if note.reason != "assigned":
        # mention, review_requested and blocked_on_you (GIT_LINK), report_reminder (no event)
        return True
    if event is None:
        return False
    payload = event.payload_json or {}
    if event.kind == "CREATE":
        return note.user_id in (payload.get("assignees") or [])
    if event.kind == "ASSIGNEE_CHANGE":
        added = set(payload.get("to") or []) - set(payload.get("from") or [])
        return note.user_id in added
    return False  # a status change, comment or edit on a ticket you are assigned to: bell only


def may_get_dms(user: User | None) -> bool:
    """Active, not the system user, linked, DMs on."""
    return (
        user is not None
        and user.is_active
        and not user.is_system
        and user.telegram_chat_id is not None
        and user.telegram_notify
    )


def _aware(value: datetime) -> datetime:
    # `notifications.created_at` is a plain `DateTime(timezone=True)`, naive on SQLite.
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _actor_name(db: AsyncSession, event: ActivityEvent) -> str | None:
    if event.actor_id is None:
        payload = event.payload_json or {}
        return GITHUB_ACTOR_NAME if payload.get("source") == "github" else None
    actor = await db.get(User, event.actor_id)
    if actor is None:
        return None
    return GITHUB_ACTOR_NAME if actor.is_system else actor.name


async def _mention_excerpt(db: AsyncSession, payload: dict) -> str | None:
    """Up to 300 characters of the comment, cut on a word boundary (D-08); the 120-character
    payload excerpt once the comment is gone."""
    comment_id = payload.get("comment_id")
    if type(comment_id) is int:
        comment = await db.get(Comment, comment_id)
        if comment is not None:
            return cut_words(comment.body_md) or None
    excerpt = payload.get("excerpt")
    if isinstance(excerpt, str):
        return cut_words(excerpt) or None
    return None


def meeting_start(note: Notification) -> datetime | None:
    """The UTC start a meeting notice is about (payload `start`, `YYYY-MM-DDTHH:MM:SSZ`), or
    None when it is missing or malformed."""
    raw = (note.payload_json or {}).get("start") if isinstance(note.payload_json, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _meeting_dm_input(db: AsyncSession, note: Notification, *, now: datetime) -> DmInput:
    """The facts of a meeting DM (D-07, D-22, A21): the time in the recipient's zone with the
    organizer's hint (`core.meeting_time.describe_for`, the bell's rule), the title and call link
    of the live meeting through the one visibility filter (D-09, as the bell resolves it), the
    occurrence link, and for an RSVP alert who can't make it and why. A meeting the recipient no
    longer sees keeps the payload's title snapshot (the bell shows the same) and has no call link;
    a meeting that is gone gives a line with neither title nor link."""
    payload = note.payload_json if isinstance(note.payload_json, dict) else {}
    recipient = await db.get(User, note.user_id)
    zone = timezones.effective(recipient.timezone if recipient is not None else None)[0]
    meeting = await db.get(Meeting, note.meeting_id) if note.meeting_id is not None else None
    visible = False
    if meeting is not None and recipient is not None:
        visible = (
            await db.execute(
                select(Meeting.id).where(
                    Meeting.id == meeting.id, meeting_service.visible_clause(recipient)
                )
            )
        ).scalar_one_or_none() is not None
    start = meeting_start(note)
    when = None
    if start is not None:
        organizer_tz = meeting.tz if meeting is not None else zone
        when = meeting_time.describe_for(start, zone, organizer_tz, now=now)
    removed = payload.get("scope") == "removed"
    title: str | None = None
    if meeting is not None:
        snapshot = payload.get("title")
        title = meeting.title if visible else snapshot if isinstance(snapshot, str) else None
    detail: str | None = None
    if removed:
        detail = REMOVED_DETAIL
    elif note.reason == "meeting_rsvp":
        subject = (
            await db.get(User, note.subject_user_id) if note.subject_user_id is not None else None
        )
        name = subject.name if subject is not None and not subject.is_system else SOMEONE
        reason = payload.get("reason")
        detail = f"{name}: {reason}" if isinstance(reason, str) and reason.strip() else name
    lead = payload.get("lead")
    change = payload.get("change")
    if (
        note.reason == "meeting_changed"
        and not isinstance(change, str)
        and payload.get("scope") == "occurrence"
        and "old_start" in payload
        and payload["old_start"] is None
    ):
        change = "back_on"  # a notice written before R1 WR-05: a restore after a skip
    return DmInput(
        reason=note.reason,
        link=note.link if meeting is not None else None,
        meeting_title=title,
        when=when,
        call_url=(
            meeting.call_url
            if meeting is not None and visible and not removed and note.reason in _JOIN_REASONS
            else None
        ),
        detail=detail,
        lead=lead if isinstance(lead, str) else None,
        change=change if isinstance(change, str) else None,
    )


async def dm_input(
    db: AsyncSession,
    note: Notification,
    event: ActivityEvent | None,
    *,
    now: datetime | None = None,
) -> DmInput:
    """The plain facts of the DM for `note`. Only names, the ticket key and title and the comment
    text: never an email, a token or lead-only data (D-08). A meeting notice goes to
    `_meeting_dm_input` (`now` decides whether its date names the year)."""
    if note.reason in MEETING_REASONS:
        return await _meeting_dm_input(db, note, now=now or datetime.now(UTC))
    if event is None:
        return DmInput(reason=note.reason, link=note.link)
    payload = event.payload_json or {}
    ticket = await db.get(Ticket, event.ticket_id)
    pr = payload.get("pr")
    return DmInput(
        reason=note.reason,
        ticket_key=format_ticket_key(event.ticket_id),
        ticket_title=ticket.title if ticket is not None else None,
        actor_name=await _actor_name(db, event),
        excerpt=await _mention_excerpt(db, payload) if note.reason == "mention" else None,
        pr_number=pr if note.reason in _PR_REASONS and type(pr) is int else None,
    )


def quiet_end(now: datetime, spec: str, tz: ZoneInfo) -> datetime | None:
    """The UTC instant the quiet window around `now` ends, or None outside it (D-11, Pitfall 17).

    `spec` is `TELEGRAM_QUIET_HOURS` (`"22-09"`: start and end hours in `tz`); empty turns quiet
    hours off. A window whose start is after its end wraps midnight: `now` is inside when its
    local time is at or after the start or before the end, and the end is today's or tomorrow's
    end hour. The end is built in `tz` and converted, so it is right across a DST change."""
    if not spec:
        return None
    start_h, end_h = (int(x) for x in spec.split("-"))
    local = now.astimezone(tz)
    hour = local.hour  # the window's edges are whole hours
    if start_h > end_h:
        if not (hour >= start_h or hour < end_h):
            return None
        day = local.date() if hour < end_h else local.date() + timedelta(days=1)
    else:
        if not (start_h <= hour < end_h):
            return None
        day = local.date()
    return datetime.combine(day, time(end_h), tzinfo=tz).astimezone(UTC)


def _quiet_end(now: datetime) -> datetime | None:
    return quiet_end(now, settings.TELEGRAM_QUIET_HOURS, ZoneInfo(settings.TEAM_TZ))


async def _last_dm_sent(db: AsyncSession, user_id: int) -> datetime | None:
    value = (
        await db.execute(
            select(func.max(OutboundTelegram.sent_at)).where(
                (OutboundTelegram.kind == "dm")
                & (OutboundTelegram.user_id == user_id)
                & (OutboundTelegram.status == "sent")
            )
        )
    ).scalar_one_or_none()
    return _aware(value) if value is not None else None


async def dm_interval_due(db: AsyncSession, *, user_id: int, now: datetime) -> datetime:
    """`now`, or the user's last sent DM plus `TELEGRAM_DM_MIN_INTERVAL_SECONDS` (D-10): when a
    DM may go out by the interval alone. A `quiet_bypass` row (D-24) is due then."""
    due = now
    last = await _last_dm_sent(db, user_id)
    if last is not None:
        due = max(due, last + timedelta(seconds=settings.TELEGRAM_DM_MIN_INTERVAL_SECONDS))
    return due


async def dm_not_before(db: AsyncSession, *, user_id: int, now: datetime) -> datetime:
    """When a DM to `user_id` may go out at the earliest: `dm_interval_due`, and if that instant
    falls inside the quiet hours, the window's end (D-11). Rows that wait join the next
    digest."""
    due = await dm_interval_due(db, user_id=user_id, now=now)
    return _quiet_end(due) or due


def quiet_bypass(note: Notification, user: User) -> bool:
    """The 15-minute meeting reminder of a user who let it through the quiet hours (D-24,
    `users.meeting_15m_quiet_bypass`, D-23). Only that reminder: no other notice ever does."""
    payload = note.payload_json if isinstance(note.payload_json, dict) else {}
    return (
        note.reason == "meeting_reminder"
        and payload.get("lead") == "15m"
        and bool(user.meeting_15m_quiet_bypass)
    )


async def fanout(db: AsyncSession, *, now: datetime, enabled: bool) -> int:
    """Turn the notices above the watermark into `dm` rows; returns how many rows were written.
    Only flushes."""
    state = await telegram_service.state(db)
    if not enabled:
        # D-26: no rows, but the watermark keeps up, so a later token never replays history.
        top = (await db.execute(select(func.max(Notification.id)))).scalar_one_or_none() or 0
        if top > state.notify_watermark:
            state.notify_watermark = top
        await db.flush()
        return 0
    rows = (
        await db.execute(
            select(Notification, ActivityEvent, User)
            .outerjoin(ActivityEvent, ActivityEvent.id == Notification.event_id)
            .join(User, User.id == Notification.user_id)
            .where(Notification.id > state.notify_watermark)
            .order_by(Notification.id)
            .limit(FANOUT_BATCH)
        )
    ).all()
    oldest = now - settings.TELEGRAM_DM_MAX_AGE
    written = 0
    due_at: dict[int, datetime] = {}  # per user, for this run
    # Plain values first: a savepoint rollback below expires the ORM rows of this batch.
    batch = [(note.id, note, event, user) for note, event, user in rows]
    for note_id, note, event, user in batch:
        try:
            async with db.begin_nested():
                written += await _fan_out_one(
                    db, note, event, user, now=now, oldest=oldest, due_at=due_at
                )
        except Exception as exc:
            # outbox WR-03: one notice that cannot become a DM is skipped, never the batch: the
            # watermark still moves past it, so the queue behind it keeps flowing.
            log.warning("telegram: notice %s not fanned out: %s", note_id, type(exc).__name__)
        state.notify_watermark = note_id
    await db.flush()
    return written


async def _fan_out_one(
    db: AsyncSession,
    note: Notification,
    event: ActivityEvent | None,
    user: User,
    *,
    now: datetime,
    oldest: datetime,
    due_at: dict[int, datetime],
) -> int:
    """The `dm` row for one notice, when it is one (1), else 0. Only flushes."""
    if not (wants_dm(note, event) and may_get_dms(user) and _aware(note.created_at) > oldest):
        return 0
    # A meeting DM expires at the occurrence's start (D-22, A7): one whose start has passed is
    # never queued, and the claim fails a queued one once it has.
    expires_at = meeting_start(note) if note.reason in MEETING_REASONS else None
    if expires_at is not None and expires_at <= now:
        return 0
    bypass = quiet_bypass(note, user)
    item = await dm_input(db, note, event, now=now)
    body = dm_line(item, base_url=settings.PUBLIC_UI_URL)
    if bypass:
        # D-24: due as soon as the interval allows, never moved to the quiet end.
        not_before = await dm_interval_due(db, user_id=user.id, now=now)
    else:
        if user.id not in due_at:
            due_at[user.id] = await dm_not_before(db, user_id=user.id, now=now)
        not_before = due_at[user.id]
    result = await db.execute(
        sqlite_insert(OutboundTelegram)
        .values(
            kind="dm",
            user_id=user.id,
            notification_id=note.id,
            dedupe_key=f"n:{note.id}",
            body_html=body,
            status="pending",
            attempts=0,
            not_before=not_before,
            created_at=now,
            expires_at=expires_at,
            quiet_bypass=bypass,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
    )
    return max(result.rowcount or 0, 0)


@dataclass(frozen=True)
class DmClaim:
    """Plain values of one claimed chat, safe to use with no session open."""

    chat_id: int
    user_id: int
    row_ids: tuple[int, ...]
    bodies: tuple[str, ...]


class SendResult(Protocol):
    """What the sender reports (the client's `TgResult`; the service never imports the client)."""

    @property
    def outcome(self) -> str: ...

    @property
    def error(self) -> str: ...

    @property
    def retry_after(self) -> int | None: ...

    @property
    def migrate_to(self) -> int | None: ...


def _due_dm(now: datetime):
    return (
        (OutboundTelegram.kind == "dm")
        & (OutboundTelegram.status == "pending")
        & (OutboundTelegram.not_before <= now)
    )


async def _skip_pending(db: AsyncSession, user_id: int | None, *, error: str) -> None:
    owner = (
        OutboundTelegram.user_id.is_(None)
        if user_id is None
        else OutboundTelegram.user_id == user_id
    )
    await db.execute(
        update(OutboundTelegram)
        .where((OutboundTelegram.kind == "dm") & (OutboundTelegram.status == "pending") & owner)
        .values(status="skipped", body_html=None, lease_until=None, last_error=error)
    )


async def _expire_dms(db: AsyncSession, *, now: datetime) -> None:
    """Due `dm` rows that became due more than `TELEGRAM_DM_MAX_AGE` ago fail `expired`, body
    nulled (deploy WR-03): after Telegram was off or down for hours, nothing old is sent. A row
    held for the night is due at the window's end, so the hold itself never expires it. A
    pending meeting DM whose `expires_at` (the occurrence's start) has come fails `expired` too,
    due or still held (D-22, A7): nothing about a call that already started is sent."""
    stale = _due_dm(now) & (OutboundTelegram.not_before < now - settings.TELEGRAM_DM_MAX_AGE)
    started = (
        (OutboundTelegram.kind == "dm")
        & (OutboundTelegram.status == "pending")
        & OutboundTelegram.expires_at.is_not(None)
        & (OutboundTelegram.expires_at <= now)
    )
    await db.execute(
        update(OutboundTelegram)
        .where(stale | started)
        .values(status="failed", body_html=None, lease_until=None, last_error=EXPIRED)
    )


# The meeting notices a queued DM is re-checked for at claim (R1 WR-02). A `meeting_cancelled`
# notice (a series cancel, a skip, a removal) carries no Join and stays true enough to send: a
# restore after it is its own `meeting_changed` notice, queued behind it.
_RECHECKED_REASONS = frozenset({"meeting_created", "meeting_changed", "meeting_reminder"})


def _payload_day(payload: dict) -> date | None:
    raw = payload.get("occurrence_date")
    try:
        return date.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError:
        return None


def _meeting_dm_stale(
    note: Notification,
    meeting: Meeting,
    *,
    attendees: set[int],
    exceptions: list[recurrence.ExceptionRule],
    answers: dict[tuple[int, date, int], str],
    now: datetime,
) -> bool:
    """Whether a queued meeting DM no longer tells the truth (R1 WR-02, D-25).

    A series notice (`meeting_created`, a series-scope `meeting_changed`: an invite or a series
    time change) is about the series, not about the occurrence it names as "the next call"
    (R2 WR-02): it is stale only when the series is cancelled or the reader is no longer
    invited, so a skip or a move of that next occurrence never swallows the invite or the new
    time (the skip or move has its own notice). It is also stale once that named call has
    started at its current time (R3 WR-04): moved earlier while the DM was held, the call has
    taken place, and the DM would print a time and a Join for a call that is over or under way.
    Occurrence notices and reminders keep the occurrence check."""
    payload = note.payload_json if isinstance(note.payload_json, dict) else {}
    day = _payload_day(payload)
    if day is None:
        return True
    if meeting.cancelled_at is not None:
        return True
    if note.reason == "meeting_created" or (
        note.reason == "meeting_changed" and payload.get("scope") == "series"
    ):
        if note.user_id not in attendees:
            return True
        named = recurrence.occurrence_on(meeting_service.rule_of(meeting), exceptions, day)
        return named is not None and named.status != "skipped" and named.start <= now
    occ = recurrence.occurrence_on(meeting_service.rule_of(meeting), exceptions, day)
    if occ is None or occ.status == "skipped":
        return True
    if note.reason == "meeting_rsvp":
        return False  # the organizer still hears who can't make an occurrence that is on
    if note.user_id not in attendees:
        return True
    if meeting_start(note) != occ.start:  # moved, or the series retimed, since the notice
        return True
    return note.reason == "meeting_reminder" and answers.get((meeting.id, day, note.user_id)) == (
        "cant"
    )


async def _stale_meeting_dms(db: AsyncSession, *, now: datetime) -> None:
    """Fail the due meeting DMs whose notice no longer holds (R1 WR-02): a DM is rendered at
    fan-out and may be held for the night, so at claim its meeting is read again (the series
    cancelled, the occurrence skipped or moved, the reader no longer an attendee, a reminder
    after a can't; an RSVP alert whose series is cancelled or occurrence skipped; a series
    notice only for a cancel, the reader taken off, or its named call already started at its
    current time, R2 WR-02, R3 WR-04).
    Such a row fails `meeting_changed`, body nulled. A batched read of the meetings involved; a
    notice with no meeting (gone) is left to the renderer, which shows no title and no Join."""
    rows = (
        await db.execute(
            select(OutboundTelegram.id, Notification)
            .join(Notification, Notification.id == OutboundTelegram.notification_id)
            .where(
                _due_dm(now),
                Notification.reason.in_(_RECHECKED_REASONS | {"meeting_rsvp"}),
                Notification.meeting_id.is_not(None),
            )
        )
    ).all()
    if not rows:
        return
    ids = sorted({note.meeting_id for _, note in rows})
    meetings = {
        m.id: m for m in (await db.execute(select(Meeting).where(Meeting.id.in_(ids)))).scalars()
    }
    attendees = await meeting_service.current_attendees(db, list(meetings.values()))
    exceptions = await meeting_service.exception_rules(db, list(meetings))
    answers = {
        (mid, day, uid): response
        for mid, day, uid, response in await db.execute(
            select(
                MeetingRsvp.meeting_id,
                MeetingRsvp.occurrence_date,
                MeetingRsvp.user_id,
                MeetingRsvp.response,
            ).where(MeetingRsvp.meeting_id.in_(list(meetings)))
        )
    }
    stale: list[int] = []
    for row_id, note in rows:
        meeting = meetings.get(note.meeting_id)
        if meeting is None:
            continue
        try:
            gone = _meeting_dm_stale(
                note,
                meeting,
                attendees=attendees.get(meeting.id, set()),
                exceptions=exceptions.get(meeting.id, []),
                answers=answers,
                now=now,
            )
        except Exception as exc:  # a meeting that can no longer be expanded: send nothing
            log.warning("telegram: meeting dm %s not re-checked: %s", row_id, type(exc).__name__)
            gone = True
        if gone:
            stale.append(row_id)
    if stale:
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id.in_(stale))
            .values(status="failed", body_html=None, lease_until=None, last_error=MEETING_CHANGED)
        )
        await db.flush()


async def _stale_publications(db: AsyncSession, *, now: datetime) -> None:
    """Skip the waiting publications nobody subscribes to any more (Phase 12, D-13, D-16): a
    pending `dm` row with a `topic` whose `destination_id` is NULL (the destination is gone),
    whose `(destination_id, topic)` subscription is missing or disabled, or whose user is no
    longer one the topic may reach (`publication_service.TOPIC_RECIPIENTS`: for `pr_digest` an
    active, non-system lead; review WR-04, so a lead demoted or deactivated after the digest was
    queued never gets it, even before the next hourly sync turns the subscription off), or whose
    topic this build does not know, is `skipped` `unsubscribed`, body nulled, lease cleared, due
    or still held. It reads `telegram_subscriptions` and `users` and never writes either. Only
    flushes."""
    del now  # every waiting row is checked, due or held
    subscribed = (
        select(TelegramSubscription.id)
        .where(
            TelegramSubscription.destination_id == OutboundTelegram.destination_id,
            TelegramSubscription.topic == OutboundTelegram.topic,
            TelegramSubscription.enabled.is_(True),
        )
        .correlate(OutboundTelegram)
        .exists()
    )
    eligible = or_(
        *(
            (OutboundTelegram.topic == topic)
            & select(User.id)
            .where(
                User.id == OutboundTelegram.user_id, publication_service.recipients_clause(topic)
            )
            .correlate(OutboundTelegram)
            .exists()
            for topic in publication_service.TOPIC_RECIPIENTS
        )
    )
    await db.execute(
        update(OutboundTelegram)
        .where(
            (OutboundTelegram.kind == "dm")
            & (OutboundTelegram.status == "pending")
            & OutboundTelegram.topic.is_not(None)
            & (OutboundTelegram.destination_id.is_(None) | ~subscribed | ~eligible)
        )
        .values(status="skipped", body_html=None, lease_until=None, last_error=UNSUBSCRIBED)
    )
    await db.flush()


async def claim_next_dm(db: AsyncSession, *, now: datetime) -> DmClaim | None:
    """Claim the due `dm` rows of the user with the oldest due row: `sending`, a lease, one more
    attempt. Rows that have been due longer than `TELEGRAM_DM_MAX_AGE` fail `expired` first
    (deploy WR-03), and due meeting DMs whose notice no longer holds fail `meeting_changed` (R1
    WR-02). Waiting publications whose subscription is gone or off are `skipped` `unsubscribed`
    (Phase 12, D-16). A user who may no longer get DMs has their pending rows `skipped`
    (Pitfall 19) and the search goes on. None when nothing is due. Only flushes."""
    await _expire_dms(db, now=now)
    await _stale_meeting_dms(db, now=now)
    await _stale_publications(db, now=now)
    while True:
        first = (
            await db.execute(
                select(OutboundTelegram).where(_due_dm(now)).order_by(OutboundTelegram.id).limit(1)
            )
        ).scalar_one_or_none()
        if first is None:
            return None
        user = await db.get(User, first.user_id) if first.user_id is not None else None
        if not may_get_dms(user):
            await _skip_pending(db, first.user_id, error="not_eligible")
            await db.flush()
            continue
        assert user is not None and user.telegram_chat_id is not None
        # Re-check the interval and the quiet hours (D-10, D-11): a retry or a row queued
        # before the last DM went out may be due now but must still wait. The two holds are
        # apart (D-24): a `quiet_bypass` row waits for the interval only, so when only the
        # quiet window holds, that user's due bypass rows go alone (one digest of those) and
        # the rest wait for the window's end.
        mine = _due_dm(now) & (OutboundTelegram.user_id == user.id)
        interval_due = await dm_interval_due(db, user_id=user.id, now=now)
        quiet = _quiet_end(interval_due)
        hold = quiet or interval_due
        if interval_due > now:
            await db.execute(
                update(OutboundTelegram)
                .where(mine & OutboundTelegram.quiet_bypass.is_(True))
                .values(not_before=interval_due)
            )
            await db.execute(
                update(OutboundTelegram)
                .where(mine & OutboundTelegram.quiet_bypass.is_(False))
                .values(not_before=hold)
            )
            await db.flush()
            continue
        if quiet is not None:
            await db.execute(
                update(OutboundTelegram)
                .where(mine & OutboundTelegram.quiet_bypass.is_(False))
                .values(not_before=quiet)
            )
            await db.flush()
            mine = mine & OutboundTelegram.quiet_bypass.is_(True)
        rows = (
            (
                await db.execute(
                    select(OutboundTelegram)
                    .where(mine)
                    .order_by(OutboundTelegram.id)
                    .limit(CLAIM_MAX_ROWS)
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            continue
        # A publication is its own message (Phase 12, D-17): the first due row with a topic goes
        # alone; otherwise only the bell rows go, as one digest, and a topic row waits its turn.
        rows = rows[:1] if rows[0].topic is not None else [r for r in rows if r.topic is None]
        for row in rows:
            row.status = "sending"
            row.lease_until = now + CLAIM_LEASE
            row.attempts += 1
        await db.flush()
        return DmClaim(
            chat_id=user.telegram_chat_id,
            user_id=user.id,
            row_ids=tuple(r.id for r in rows),
            bodies=tuple(r.body_html for r in rows if r.body_html),
        )


async def recover_expired_leases(db: AsyncSession, *, now: datetime) -> int:
    """Rows still `sending` after their lease belong to a worker that died mid-send (A8). A `dm`
    row goes back to `pending` with the attempt counted (a rare duplicate DM is accepted, A7), or
    is `failed` once it had `MAX_ATTEMPTS`, so a crash loop never resends forever. A
    `team_report` part may have reached the chat, so it is `failed` `unknown_outcome` with the
    rest of its posting `previous_part_failed`: never resent on its own, the lead decides
    (A15). Returns how many rows were recovered. Only flushes."""
    rows = (
        (
            await db.execute(
                select(OutboundTelegram)
                .where(
                    (OutboundTelegram.status == "sending") & (OutboundTelegram.lease_until <= now)
                )
                .order_by(OutboundTelegram.id)
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        if row.kind == "team_report":
            await _fail_part(db, row, UNKNOWN_OUTCOME)
            continue
        row.lease_until = None
        row.last_error = "lease_expired"
        if row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            row.body_html = None
        else:
            row.status = "pending"
    await db.flush()
    return len(rows)


async def record_dm(db: AsyncSession, claim: DmClaim, result: SendResult, *, now: datetime) -> None:
    """Record the outcome of one digest for every row it carried (D-12, A7, A13, A25):

    - `ok`: `sent`;
    - `throttled` (429): the attempt is returned and the rows wait `retry_after`;
    - `hold` (401/404, the token was refused): the attempt is returned and the body kept; the
      sender holds the whole outbox in memory;
    - `forbidden` (403, the user blocked the bot; or 400 "chat not found", the chat is gone):
      `skipped`, and the user is unlinked (chat id cleared, the profile handle kept; reason
      `blocked` or `chat_not_found`), with no bell notice; when the user linked another chat
      after the claim, the rows wait for it instead, with the attempt returned (IN-01);
    - `permanent` (another 400) and `migrated` (a private chat cannot be upgraded): `failed`;
    - `ambiguous` a second time in a row: `failed` `unknown_outcome` (IN-05: the digest may
      already be in the chat twice);
    - `retry`, a first `ambiguous`, `conflict` and anything else: back to `pending` after
      `BACKOFF`, or `failed` once a row had `MAX_ATTEMPTS`.

    Only rows still `sending` are touched, bodies are nulled at every final outcome, and no row
    is ever lost. Only flushes."""
    rows = (
        (
            await db.execute(
                select(OutboundTelegram).where(
                    OutboundTelegram.id.in_(claim.row_ids), OutboundTelegram.status == "sending"
                )
            )
        )
        .scalars()
        .all()
    )
    outcome = result.outcome
    error = (result.error or outcome)[:_ERROR_MAX]
    user = await db.get(User, claim.user_id) if outcome == "forbidden" else None
    relinked = (
        outcome == "forbidden"
        and user is not None
        and user.telegram_chat_id is not None
        and user.telegram_chat_id != claim.chat_id
    )
    for row in rows:
        row.lease_until = None
        if outcome == "ok":
            row.status = "sent"
            row.sent_at = now
            row.body_html = None
            row.last_error = None
        elif outcome in ("throttled", "hold"):
            # Telegram's state, not this message's: the attempt does not count.
            row.status = "pending"
            row.attempts = max(row.attempts - 1, 0)
            row.last_error = error
            if outcome == "throttled":
                wait = result.retry_after or THROTTLE_WAIT_SECONDS
                row.not_before = now + timedelta(seconds=max(wait, 1))
        elif outcome == "forbidden" and relinked:
            # outbox IN-01: the user linked another chat after the claim; the notices are
            # theirs, so they wait for the new chat and the attempt does not count.
            row.status = "pending"
            row.attempts = max(row.attempts - 1, 0)
            row.last_error = error
        elif outcome == "forbidden":
            row.status = "skipped"
            row.body_html = None
            row.last_error = error
        elif outcome == "ambiguous" and row.last_error in AMBIGUOUS_ERRORS:
            # outbox IN-05: the digest may have arrived twice already; one retry is enough.
            row.status = "failed"
            row.body_html = None
            row.last_error = UNKNOWN_OUTCOME
        elif outcome in ("permanent", "migrated") or row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            row.body_html = None
            row.last_error = error
        else:
            # retry, conflict, and a first ambiguous outcome (the request may have arrived: a
            # rare duplicate DM is accepted, A7), and any outcome this code does not know.
            row.status = "pending"
            row.not_before = now + BACKOFF[min(row.attempts, len(BACKOFF)) - 1]
            row.last_error = error
    if outcome == "forbidden" and user is not None and not relinked:
        # Only the chat this digest went to: a user who re-linked meanwhile keeps the new one.
        reason = "chat_not_found" if error == CHAT_NOT_FOUND else "blocked"
        await telegram_service.unlink_user(db, user_id=user.id, now=now, reason=reason)
    await db.flush()


# ── publications (Phase 12, D-05 revised, D-12, D-17) ────────────────────────


async def queue_publication(
    db: AsyncSession,
    *,
    subscription: TelegramSubscription,
    destination: TelegramDestination,
    body_html: str,
    dedupe_key: str,
    now: datetime,
    expires_at: datetime,
) -> bool:
    """Queue one publication of `subscription`'s topic to `destination`; the only way a
    publication enters the outbox. For a `user_dm` destination: one `dm` row for its user with
    `destination_id`, `topic`, no notification, due at `dm_not_before` (the interval and the
    quiet hours) and never sent at or after `expires_at` (required: every publication has one, so
    none can wait forever). Insert-or-ignore on `dedupe_key`, so the same key twice writes one
    row. True when a row was written.

    Raises ValueError, writing nothing, for a topic outside `publication_service.TOPICS`, a
    destination kind the topic may not reach, a destination that is not the subscription's, or
    any kind but `user_dm` (no other kind has a sender yet). Only flushes."""
    topic = subscription.topic
    kinds = publication_service.TOPICS.get(topic)
    if kinds is None:
        raise ValueError(f"unknown topic: {topic!r}")
    if destination.kind not in kinds or destination.kind != "user_dm":
        raise ValueError(f"topic {topic!r} cannot be published to a {destination.kind!r}")
    if subscription.destination_id != destination.id or destination.user_id is None:
        raise ValueError("the destination is not the subscription's")
    not_before = await dm_not_before(db, user_id=destination.user_id, now=now)
    result = await db.execute(
        sqlite_insert(OutboundTelegram)
        .values(
            kind="dm",
            user_id=destination.user_id,
            notification_id=None,
            destination_id=destination.id,
            topic=topic,
            dedupe_key=dedupe_key,
            body_html=body_html,
            status="pending",
            attempts=0,
            not_before=not_before,
            created_at=now,
            expires_at=expires_at,
            quiet_bypass=False,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
    )
    await db.flush()
    return (result.rowcount or 0) > 0


# ── the operator's test DM (A31) ─────────────────────────────────────────────

# Fixed text with no tracker data, so a test can never leak anything (T-06-36).
TEST_DM_TEXT = "Test message from Ulbi Tracker. Telegram notifications work."


async def queue_test_dm(db: AsyncSession, *, user: User, now: datetime) -> OutboundTelegram:
    """Queue one test DM for `user` through the real outbox (A31, `python -m src.cli
    telegram-test`; there is no REST or MCP surface). The row is an ordinary `dm` row with no
    notification (`dedupe_key` `t:<random hex>`, so every run is a new message) and no bell
    notice; the sender claims it like any DM, so the interval and the quiet hours still apply.

    Refused, with nothing queued: 503 `telegram_unavailable` without a bot token, 409
    `system_user` for the built-in GitHub account, 409 `account_deactivated`, 409
    `telegram_not_linked` for an account that never linked its Telegram and 409
    `telegram_dms_off` when the user turned Telegram notifications off (the sender would skip
    the row). Only flushes."""
    if not telegram_service.telegram_enabled():
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't set up on this server yet."
        )
    if user.is_system:
        raise ConflictError("system_user", "The GitHub account is built in and gets no messages.")
    if not user.is_active:
        raise ConflictError(
            "account_deactivated", "This account is deactivated. Reactivate it first."
        )
    if user.telegram_chat_id is None:
        raise ConflictError(
            "telegram_not_linked",
            f"{user.username} hasn't connected Telegram yet (Settings → Telegram).",
        )
    if not user.telegram_notify:
        raise ConflictError(
            "telegram_dms_off", f"{user.username} turned Telegram notifications off."
        )
    row = OutboundTelegram(
        kind="dm",
        user_id=user.id,
        notification_id=None,
        dedupe_key=f"t:{uuid.uuid4().hex}",
        body_html=telegram_format.esc(TEST_DM_TEXT),
        status="pending",
        attempts=0,
        not_before=now,
        created_at=now,
    )
    db.add(row)
    await db.flush()
    return row


# ── the team report (D-10, D-11, D-20, D-21, D-23; A7, A8, A9, A15, A23) ──────


@dataclass(frozen=True)
class TeamPartPreview:
    """One message as Telegram will show it, with its visible UTF-16 length."""

    text: str
    chars: int


@dataclass(frozen=True)
class PostedInfo:
    """When this exact text was posted for the cycle to the current binding, the poster's display
    name and the title of the chat it went to (outbox HI-02, ui HI-02)."""

    posted_at: datetime
    posted_by: str | None
    chat_title: str | None


@dataclass(frozen=True)
class TeamPostView:
    """The preview (`applied` false: nothing written) or the confirm (`queued` parts). Never a
    chat or topic id (D-25). `text_sha256` fingerprints the previewed text and `binding_gen` the
    previewed team chat binding: the confirm must send both back (outbox WR-05, review round 2
    WR-01). `unknown_parts` lists the parts of this posting that may or may not have arrived
    (`unknown_outcome`): they are never sent again (outbox WR-08)."""

    applied: bool
    cycle_key: str
    chat_title: str | None
    submitted: int
    expected: int
    text_sha256: str
    binding_gen: int
    parts: list[TeamPartPreview] = field(default_factory=list)
    posted: PostedInfo | None = None
    queued: int = 0
    unknown_parts: list[int] = field(default_factory=list)


def team_text_sha256(team_text: str) -> str:
    """The sha256 hex of the team report text: the preview's fingerprint (outbox WR-05)."""
    return hashlib.sha256(team_text.encode()).hexdigest()


def team_post_key(binding_gen: int, cycle_key: str, team_text: str) -> str:
    """`r:<binding gen>:<cycle>:<sha256 of the text>`: one posting of one text for one cycle to
    one binding of the team chat (D-20, outbox HI-02). After a rebind the same text is a new
    posting, so the new chat gets every part."""
    return f"r:{binding_gen}:{cycle_key}:{team_text_sha256(team_text)}"


async def _posting_rows(db: AsyncSession, post_key: str) -> list[OutboundTelegram]:
    return list(
        (
            await db.execute(
                select(OutboundTelegram)
                .where(
                    (OutboundTelegram.kind == "team_report")
                    & (OutboundTelegram.post_key == post_key)
                )
                .order_by(OutboundTelegram.part, OutboundTelegram.id)
            )
        )
        .scalars()
        .all()
    )


def _known_missing(row: OutboundTelegram) -> bool:
    """A failed part that surely never arrived (outbox WR-08): every failure except
    `unknown_outcome`, which may be in the chat and is never sent again."""
    return row.status == "failed" and row.last_error != UNKNOWN_OUTCOME


def _unknown_parts(rows: list[OutboundTelegram]) -> list[int]:
    return sorted(
        r.part
        for r in rows
        if r.status == "failed" and r.last_error == UNKNOWN_OUTCOME and r.part is not None
    )


async def _posted_info(db: AsyncSession, rows: list[OutboundTelegram]) -> PostedInfo | None:
    """The posting's time (its first part's `created_at`), poster and chat title, or None when
    there is no posting or a part of it surely did not arrive (then the lead may post it again,
    A15). A part whose outcome is unknown does not reopen the posting (outbox WR-08)."""
    if not rows or any(_known_missing(r) for r in rows):
        return None
    first = rows[0]
    poster = None if first.posted_by is None else await db.get(User, first.posted_by)
    return PostedInfo(
        posted_at=_aware(first.created_at),
        posted_by=None if poster is None else poster.name,
        chat_title=first.chat_title,
    )


async def post_team_report(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle_ref: str = "current",
    confirm: bool = False,
    text_sha256: str | None = None,
    binding_gen: int | None = None,
    now: datetime | None = None,
) -> TeamPostView:
    """Preview or post the team report to the bound team chat (D-20, D-21, D-23). Lead only,
    checked first. Then 503 `telegram_unavailable` without a bot token, 409
    `team_chat_not_bound` without a team chat and 422 `nothing_to_post` when nobody submitted.

    The text is exactly `report_service.team_report`'s `team_text`, split by
    `telegram_format.split_report` from its `header` and `blocks` (A9). The preview writes
    nothing; it carries `text_sha256` (the text's fingerprint), `binding_gen` (the generation of
    the team chat binding it shows, `chat_title`) and, in `posted`, when this exact text was
    already posted for the cycle to the current binding, by whom and to which chat.

    The confirm needs that `text_sha256` and that `binding_gen` (422 `text_sha256_required`,
    then 422 `binding_gen_required`, without them) and refuses, with nothing written: 409
    `team_chat_broken` while the binding is broken (the bot was removed, or Telegram refused the
    chat); 409 `team_chat_changed` (extra `binding_gen`, the current one) when the team chat was
    bound again or disconnected and bound since the preview, so the report never goes to a chat
    the lead did not see in the preview (review round 2 WR-01); 409 `report_changed` (extra
    `text_sha256`, the current one) when the report changed since the preview (outbox WR-05).
    It then queues one
    `team_report` row per part (`dedupe_key` `post_key:K`, due now: quiet hours never apply,
    D-11), each recording the binding generation and the chat title it is for (outbox HI-02).
    Nothing but the lead's confirm ever queues a post (D-23).

    The same text again for the cycle and the same binding is 409 `already_posted` (extras
    `posted_at`, `posted_by`, `chat_title`, `unknown_parts`; the detail never names the chat,
    R2-WR-03, and says "may already be in" when only parts of unknown outcome are missing,
    R2-IN-06) while no part of it surely failed. Only a new binding (connecting the team chat
    again) posts such a report in full. Once one did, the
    confirm puts back the parts that surely did not arrive, with their stored body (the split of
    the original posting, outbox WR-04), attempts 0, due now and queued now (`created_at`, so
    they go after any posting confirmed before, R2-WR-02); sent parts and parts whose outcome is
    unknown are not sent again (A15, outbox WR-08). After a rebind the posting key is
    new, so every part goes to the new chat. `queued` counts the rows really queued (IN-07).
    Posting does not need the lead's own Telegram link (A23). Only flushes."""
    require_lead(actor)
    now = now or datetime.now(UTC)
    if not telegram_service.telegram_enabled():
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't set up on this server yet."
        )
    row = await telegram_service.state(db)
    if row.team_chat_id is None:
        raise ConflictError("team_chat_not_bound", "Connect the team chat first.")
    team = await report_service.team_report(db, actor=actor, cycle_ref=cycle_ref, now=now)
    if not team.blocks:
        raise UnprocessableError(
            "nothing_to_post",
            "Nobody has submitted a report for this week yet, so there's nothing to post.",
        )
    rendered = telegram_format.render(
        telegram_format.split_report(team.header, team.blocks, budget=settings.TELEGRAM_TEXT_BUDGET)
    )
    gen = row.team_binding_gen or 0
    fingerprint = team_text_sha256(team.team_text)
    post_key = team_post_key(gen, team.cycle.key, team.team_text)
    existing = await _posting_rows(db, post_key)
    posted = await _posted_info(db, existing)
    view = TeamPostView(
        applied=False,
        cycle_key=team.cycle.key,
        chat_title=row.team_chat_title,
        submitted=team.submitted,
        expected=team.expected,
        text_sha256=fingerprint,
        binding_gen=gen,
        parts=[TeamPartPreview(text=p.plain, chars=u16(p.plain)) for p in rendered],
        posted=posted,
        unknown_parts=_unknown_parts(existing),
    )
    if not confirm:
        return view
    if not text_sha256:
        raise UnprocessableError(
            "text_sha256_required",
            "Preview first, then confirm with the preview's text_sha256.",
        )
    if binding_gen is None:
        raise UnprocessableError(
            "binding_gen_required",
            "Preview first, then confirm with the preview's binding_gen and text_sha256.",
        )
    if row.team_last_error is not None:
        raise ConflictError(
            "team_chat_broken",
            "The bot can't post to the team chat any more. Connect the team chat again.",
        )
    if binding_gen != gen:
        raise ConflictError(
            "team_chat_changed",
            "The team chat changed since the preview. Review it again.",
            extra={"binding_gen": gen},
        )
    if text_sha256 != fingerprint:
        raise ConflictError(
            "report_changed",
            "The report changed since the preview. Review it again.",
            extra={"text_sha256": fingerprint},
        )
    poster = actor.id if isinstance(actor, User) else None
    if existing and posted is not None:
        when = posted.posted_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
        by = posted.posted_by or "a former lead"
        unknown = view.unknown_parts
        # Never the chat title in `detail`: it is the group's own text, and MCP passes the
        # detail through unwrapped (R2-WR-03). REST clients get it in the extras.
        if unknown:
            # Only parts whose outcome is unknown are missing (R2-IN-06): they may be in the
            # chat, and they are never sent again to this binding.
            listed = ", ".join(str(k) for k in unknown)
            parts = (
                f"part {listed} may not have arrived and is"
                if len(unknown) == 1
                else f"parts {listed} may not have arrived and are"
            )
            detail = (
                f"This exact report may already be in the team chat (posted {when} by {by}): "
                f"{parts} never sent again. Check the chat; "
                "to post the whole report again, connect the team chat again first."
            )
        else:
            detail = f"This exact report is already in the team chat (posted {when} by {by})."
        raise ConflictError(
            "already_posted",
            detail,
            extra={
                "posted_at": posted.posted_at.isoformat(),
                "posted_by": posted.posted_by,
                "chat_title": posted.chat_title,
                "unknown_parts": unknown,
            },
        )
    queued = 0
    if existing:
        # A part of this posting surely did not arrive (A15): put back those parts with the
        # body stored at the first confirm (the original split, outbox WR-04). Sent parts and
        # parts whose outcome is unknown are not sent again (outbox WR-08).
        for old in existing:
            if not _known_missing(old) or old.part is None:
                continue
            body = old.body_html
            if not body and old.parts == len(rendered) and old.part <= len(rendered):
                body = rendered[old.part - 1].html  # a row from before bodies were kept
            if not body:
                continue
            old.status = "pending"
            old.body_html = body
            old.attempts = 0
            old.not_before = now
            old.created_at = now  # queued again: it follows the postings queued before (R2-WR-02)
            old.lease_until = None
            old.last_error = None
            old.posted_by = poster
            queued += 1
        await db.flush()
    else:
        for k, part in enumerate(rendered, 1):
            result = await db.execute(
                sqlite_insert(OutboundTelegram)
                .values(
                    kind="team_report",
                    dedupe_key=f"{post_key}:{k}",
                    post_key=post_key,
                    body_html=part.html,
                    part=k,
                    parts=len(rendered),
                    status="pending",
                    attempts=0,
                    not_before=now,
                    created_at=now,
                    posted_by=poster,
                    cycle_key=team.cycle.key,
                    binding_gen=gen,
                    chat_title=row.team_chat_title,
                )
                .on_conflict_do_nothing(index_elements=["dedupe_key"])
            )
            queued += max(result.rowcount or 0, 0)
        await db.flush()
    rows = await _posting_rows(db, post_key)
    return TeamPostView(
        applied=True,
        cycle_key=view.cycle_key,
        chat_title=view.chat_title,
        submitted=view.submitted,
        expected=view.expected,
        text_sha256=fingerprint,
        binding_gen=gen,
        parts=view.parts,
        posted=await _posted_info(db, rows),
        queued=queued,
        unknown_parts=_unknown_parts(rows),
    )


@dataclass(frozen=True)
class TeamPartClaim:
    """Plain values of one claimed team report part, safe with no session open. The chat and the
    topic are the binding's at the moment of the claim, and the binding is the one the part was
    confirmed for (`binding_gen`)."""

    row_id: int
    post_key: str
    part: int
    parts: int
    chat_id: int
    thread_id: int | None
    body: str
    binding_gen: int = 0


async def _last_team_sent(db: AsyncSession) -> datetime | None:
    value = (
        await db.execute(
            select(func.max(OutboundTelegram.sent_at)).where(
                (OutboundTelegram.kind == "team_report") & (OutboundTelegram.status == "sent")
            )
        )
    ).scalar_one_or_none()
    return _aware(value) if value is not None else None


async def _earlier_parts_done(db: AsyncSession, row: OutboundTelegram) -> bool:
    """Every earlier part of the posting went out as far as anyone knows: `sent`, or failed
    `unknown_outcome` (it may be in the chat and is never sent again, outbox WR-08)."""
    waiting = (
        await db.execute(
            select(func.count(OutboundTelegram.id)).where(
                (OutboundTelegram.kind == "team_report")
                & (OutboundTelegram.post_key == row.post_key)
                & (OutboundTelegram.part < row.part)
                & (OutboundTelegram.status != "sent")
                & ~(
                    (OutboundTelegram.status == "failed")
                    & (OutboundTelegram.last_error == UNKNOWN_OUTCOME)
                )
            )
        )
    ).scalar_one()
    return waiting == 0


async def _fail_other_generations(db: AsyncSession, *, gen: int) -> None:
    """Pending parts confirmed for another binding never go out (outbox HI-02): the binding's
    end already failed them; this catches any the eager failure missed."""
    stale = (
        (
            await db.execute(
                select(OutboundTelegram).where(
                    (OutboundTelegram.kind == "team_report")
                    & (OutboundTelegram.status == "pending")
                    & (
                        OutboundTelegram.binding_gen.is_(None)
                        | (OutboundTelegram.binding_gen != gen)
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    for row in stale:
        if row.status == "pending":  # an earlier `_fail_rest` may have failed it already
            await _fail_part(db, row, telegram_service.CHAT_CHANGED)


async def _expire_team_parts(db: AsyncSession, *, now: datetime) -> None:
    """Pending parts due for more than `TEAM_PART_MAX_AGE` fail `expired`, with the rest of their
    posting (deploy WR-03): an old report is never posted when Telegram comes back. The lead may
    post it again, which makes it due now."""
    stale = (
        (
            await db.execute(
                select(OutboundTelegram)
                .where(
                    (OutboundTelegram.kind == "team_report")
                    & (OutboundTelegram.status == "pending")
                    & (OutboundTelegram.not_before < now - TEAM_PART_MAX_AGE)
                )
                .order_by(OutboundTelegram.part)
            )
        )
        .scalars()
        .all()
    )
    for row in stale:
        if row.status == "pending":
            await _fail_part(db, row, EXPIRED)


async def claim_next_team_part(db: AsyncSession, *, now: datetime) -> TeamPartClaim | None:
    """Claim the next team report part (D-10, D-11). One posting at a time, in confirm order
    (outbox WR-02, review round 2 WR-02): of the postings with a part still `pending` or
    `sending`, the one whose waiting parts were queued first (their `created_at`: the first
    confirm, or the re-post that put them back) is the only one served, so two postings never
    interleave in the chat, and a re-post of an older posting waits for a newer one in flight. Its lowest `pending` part is claimed when it is due,
    every earlier part went out (`sent`, or `unknown_outcome`), nothing of it is in flight and
    the last sent part is `TEAM_PART_GAP` old. Quiet hours never apply (the lead pressed the
    button). Nothing is claimed while the team chat is unbound or broken (`team_last_error`). A
    part confirmed for another binding generation fails `chat_changed` here and is never sent
    (outbox HI-02). The chat and topic ids are read from the state now, never stored on a row.
    None when nothing is due. Only flushes."""
    state_row = await telegram_service.state(db)
    if state_row.team_chat_id is None or state_row.team_last_error is not None:
        return None
    gen = state_row.team_binding_gen or 0
    await _fail_other_generations(db, gen=gen)
    await _expire_team_parts(db, now=now)
    last = await _last_team_sent(db)
    if last is not None and now - last < TEAM_PART_GAP:
        await db.flush()
        return None
    oldest = (
        await db.execute(
            select(OutboundTelegram.post_key)
            .where(
                (OutboundTelegram.kind == "team_report")
                & OutboundTelegram.status.in_(("pending", "sending"))
                & OutboundTelegram.post_key.is_not(None)
            )
            .group_by(OutboundTelegram.post_key)
            .order_by(func.min(OutboundTelegram.created_at), func.min(OutboundTelegram.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    if oldest is None:
        await db.flush()
        return None
    rows = await _posting_rows(db, oldest)
    if any(r.status == "sending" for r in rows):
        await db.flush()
        return None  # a part of this posting is in flight
    row = next((r for r in rows if r.status == "pending"), None)
    if row is not None and (row.part is None or not row.body_html):
        # Nothing to send (a malformed row): fail it, so it never blocks the postings after it.
        await _fail_part(db, row, "empty")
        await db.flush()
        return None
    if (
        row is None
        or row.part is None
        or not row.body_html
        or _aware(row.not_before) > now
        or not await _earlier_parts_done(db, row)
    ):
        await db.flush()
        return None  # the posting waits (a backoff, or an earlier part to go first)
    row.status = "sending"
    row.lease_until = now + CLAIM_LEASE
    row.attempts += 1
    await db.flush()
    return TeamPartClaim(
        row_id=row.id,
        post_key=oldest,
        part=row.part,
        parts=row.parts or 1,
        chat_id=state_row.team_chat_id,
        thread_id=state_row.team_thread_id,
        body=row.body_html,
        binding_gen=gen,
    )


async def _fail_rest(db: AsyncSession, *, post_key: str, after_part: int) -> None:
    """The parts after a failed one can never go in order: `failed` `previous_part_failed` (A7,
    A8, A15). Their bodies are kept: a re-post sends them again as they were split (WR-04)."""
    await db.execute(
        update(OutboundTelegram)
        .where(
            (OutboundTelegram.kind == "team_report")
            & (OutboundTelegram.post_key == post_key)
            & (OutboundTelegram.part > after_part)
            & (OutboundTelegram.status == "pending")
        )
        .values(status="failed", lease_until=None, last_error=PREVIOUS_PART_FAILED)
    )


async def _fail_part(db: AsyncSession, row: OutboundTelegram, error: str) -> None:
    row.status = "failed"
    row.lease_until = None
    row.last_error = error[:_ERROR_MAX]
    if row.post_key is not None and row.part is not None:
        await _fail_rest(db, post_key=row.post_key, after_part=row.part)


# `last_error` of a part whose answers kept moving the chat (`migrate_to_chat_id`): after this
# many moves the part fails (outbox IN-04).
MAX_MIGRATIONS = 2
_MIGRATED = "migrated"
TOO_MANY_MIGRATIONS = "too_many_migrations"


async def record_team_part(
    db: AsyncSession, claim: TeamPartClaim, result: SendResult, *, now: datetime
) -> None:
    """Record the outcome of one team report part (D-12 team side, A7, A8, A13):

    - `ok`: `sent`, the body nulled;
    - `forbidden` (403, the bot was removed or lost access; or a 400 "chat not found"): `failed`,
      the rest of the posting `failed` `previous_part_failed`, and, when the state still names
      the binding the part went to (its chat and its generation), the binding marked broken (`team_last_error` `http_403` or
      `chat_not_found`) and every other waiting part failed with that code (outbox HI-02);
    - `migrated` (the group became a supergroup): the binding moves to the new chat id (same
      condition; the generation is kept), the attempt is returned and the part is due at once,
      at most `MAX_MIGRATIONS` times, then `failed` `too_many_migrations` (outbox IN-04);
    - `ambiguous` (a read timeout or a whole-send cut after the request went out; `sendMessage`
      has no idempotency key): `failed` `unknown_outcome` with the rest, never resent: a re-post
      sends only the parts that surely did not arrive (WR-08);
    - `throttled` (429) and `hold` (401/404): the attempt is returned and the body kept (the
      sender holds the whole outbox in memory); a 429 also waits `retry_after`;
    - `permanent` (another 400): `failed` with the rest;
    - `retry`, `conflict` and anything else: `BACKOFF`, and `failed` with the rest at
      `MAX_ATTEMPTS`.

    Only a row still `sending` is touched. Only flushes."""
    row = await db.get(OutboundTelegram, claim.row_id)
    if row is None or row.status != "sending":
        return
    outcome = result.outcome
    error = (result.error or outcome)[:_ERROR_MAX]
    row.lease_until = None
    state_row = await telegram_service.state(db)
    # The part went to the binding that is still current: the same chat and the same generation.
    # A same-chat rebind while the part was in flight is a new binding, so a stale 403 or move
    # for the old one never breaks or moves it (R2-IN-01).
    same_binding = (
        state_row.team_chat_id == claim.chat_id
        and (state_row.team_binding_gen or 0) == claim.binding_gen
    )
    migrate_to = getattr(result, "migrate_to", None)
    if outcome == "ok":
        row.status = "sent"
        row.sent_at = now
        row.body_html = None
        row.last_error = None
    elif outcome == "migrated" and type(migrate_to) is int:
        hops = 1
        if row.last_error and row.last_error.startswith(_MIGRATED + ":"):
            hops = int(row.last_error.split(":", 1)[1] or 0) + 1
        if hops > MAX_MIGRATIONS or migrate_to == claim.chat_id:
            await _fail_part(db, row, TOO_MANY_MIGRATIONS)
        else:
            if same_binding:
                state_row.team_chat_id = migrate_to
            row.status = "pending"
            row.attempts = max(row.attempts - 1, 0)
            row.not_before = now
            row.last_error = f"{_MIGRATED}:{hops}"
    elif outcome in ("throttled", "hold"):
        row.status = "pending"
        row.attempts = max(row.attempts - 1, 0)
        row.last_error = error
        if outcome == "throttled":
            wait = result.retry_after or THROTTLE_WAIT_SECONDS
            row.not_before = now + timedelta(seconds=max(wait, 1))
    elif outcome == "forbidden":
        await _fail_part(db, row, error)
        if same_binding:
            state_row.team_last_error = error if error == CHAT_NOT_FOUND else TEAM_FORBIDDEN
            await telegram_service.fail_pending_team_parts(db, error=state_row.team_last_error)
    elif outcome == "ambiguous":
        await _fail_part(db, row, UNKNOWN_OUTCOME)
    elif outcome in ("permanent", "migrated") or row.attempts >= MAX_ATTEMPTS:
        await _fail_part(db, row, error)
    else:
        row.status = "pending"
        row.not_before = now + BACKOFF[min(row.attempts, len(BACKOFF)) - 1]
        row.last_error = error
    await db.flush()
