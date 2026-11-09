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
- it is younger than `TELEGRAM_DM_MAX_AGE` (checked here only, against the notice's time, so an
  outage never floods anyone and a row held for the night still goes, Pitfall 18).

A new row is due at `dm_not_before`: now, or the user's last sent DM plus
`TELEGRAM_DM_MIN_INTERVAL_SECONDS` (D-10), moved to the end of the quiet hours
(`TELEGRAM_QUIET_HOURS` in `TEAM_TZ`, `quiet_end`) when it falls inside them (D-11). So notices
of a night wait for the morning and leave as one digest, and a chat gets at most one DM a
minute.

The watermark moves past every notice read, whatever the outcome; ids are never reused since
0016 (A2), so `id > watermark` is exact. Without a bot token the fan-out writes no rows and moves
the watermark to `MAX(notifications.id)`, so turning Telegram on never replays history (D-26).

`claim_next_dm` and `record_dm` are the two transactions of the sender (`worker/telegram_outbox`,
the `worker/outbox.py` pattern): the claim picks the user with the oldest due `pending` row,
re-checks that they may still get DMs (else their pending rows are `skipped`, Pitfall 19),
re-checks the interval and the quiet hours (else their due rows wait, and the search goes on)
and marks their due rows `sending` under a lease with `attempts + 1`; the chat id is read from the
user at that moment and never stored on a row. The record turns the outcome into `sent`,
`failed` or a retry with `BACKOFF`; bodies are nulled at every final outcome.

The DM text is built by the pure `integrations.telegram_format`. It names the reason, the ticket
key and title, the actor and, for a mention, up to 300 characters of the comment: never an email
address, a token or lead-only data (D-08).

Services only flush: the worker commits.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.errors import ConflictError, ServiceUnavailableError, UnprocessableError
from ..core.ticket_keys import format_ticket_key
from ..integrations import telegram_format
from ..integrations.telegram_format import DmInput, cut_words, dm_line, u16
from ..models import ActivityEvent, Comment, Notification, OutboundTelegram, Ticket, User
from . import report_service, telegram_service
from .authz import Actor, require_lead

# The reasons a DM is sent for (D-06). `watching` and `member_joined` stay bell-only.
TELEGRAM_REASONS = frozenset(
    {"assigned", "mention", "review_requested", "blocked_on_you", "report_reminder"}
)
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
# `last_error` of a team part (A7, A8): the parts after a failed one, and a part that may or may
# not have arrived (a read timeout after the send, or a worker that died mid-send).
PREVIOUS_PART_FAILED = "previous_part_failed"
UNKNOWN_OUTCOME = "unknown_outcome"
# `telegram_state.team_last_error` when Telegram refused a part with 403 (the binding is broken).
TEAM_FORBIDDEN = "http_403"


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


async def dm_input(db: AsyncSession, note: Notification, event: ActivityEvent | None) -> DmInput:
    """The plain facts of the DM for `note`. Only names, the ticket key and title and the comment
    text: never an email, a token or lead-only data (D-08)."""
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


async def dm_not_before(db: AsyncSession, *, user_id: int, now: datetime) -> datetime:
    """When a DM to `user_id` may go out at the earliest: `now`, or the user's last sent DM
    plus `TELEGRAM_DM_MIN_INTERVAL_SECONDS` (D-10), and if that instant falls inside the quiet
    hours, the window's end (D-11). Rows that wait join the next digest."""
    due = now
    last = await _last_dm_sent(db, user_id)
    if last is not None:
        due = max(due, last + timedelta(seconds=settings.TELEGRAM_DM_MIN_INTERVAL_SECONDS))
    return _quiet_end(due) or due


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
    for note, event, user in rows:
        if wants_dm(note, event) and may_get_dms(user) and _aware(note.created_at) > oldest:
            item = await dm_input(db, note, event)
            if user.id not in due_at:
                due_at[user.id] = await dm_not_before(db, user_id=user.id, now=now)
            result = await db.execute(
                sqlite_insert(OutboundTelegram)
                .values(
                    kind="dm",
                    user_id=user.id,
                    notification_id=note.id,
                    dedupe_key=f"n:{note.id}",
                    body_html=dm_line(item, base_url=settings.PUBLIC_UI_URL),
                    status="pending",
                    attempts=0,
                    not_before=due_at[user.id],
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["dedupe_key"])
            )
            written += max(result.rowcount or 0, 0)
        state.notify_watermark = note.id
    await db.flush()
    return written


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


async def claim_next_dm(db: AsyncSession, *, now: datetime) -> DmClaim | None:
    """Claim the due `dm` rows of the user with the oldest due row: `sending`, a lease, one more
    attempt. A user who may no longer get DMs has their pending rows `skipped` (Pitfall 19) and
    the search goes on. None when nothing is due. Only flushes."""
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
        # before the last DM went out may be due now but must still wait.
        hold = await dm_not_before(db, user_id=user.id, now=now)
        if hold > now:
            await db.execute(
                update(OutboundTelegram)
                .where(_due_dm(now) & (OutboundTelegram.user_id == user.id))
                .values(not_before=hold)
            )
            await db.flush()
            continue
        rows = (
            (
                await db.execute(
                    select(OutboundTelegram)
                    .where(_due_dm(now) & (OutboundTelegram.user_id == user.id))
                    .order_by(OutboundTelegram.id)
                    .limit(CLAIM_MAX_ROWS)
                )
            )
            .scalars()
            .all()
        )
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
    - `forbidden` (403, the user blocked the bot): `skipped`, and the user is unlinked (chat id
      cleared, the profile handle kept), with no bell notice;
    - `permanent` (another 400) and `migrated` (a private chat cannot be upgraded): `failed`;
    - `retry`, `ambiguous`, `conflict` and anything else: back to `pending` after `BACKOFF`, or
      `failed` once a row had `MAX_ATTEMPTS`.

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
        elif outcome == "forbidden":
            row.status = "skipped"
            row.body_html = None
            row.last_error = error
        elif outcome in ("permanent", "migrated") or row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            row.body_html = None
            row.last_error = error
        else:
            # retry, conflict, and ambiguous (the request may have arrived: a rare duplicate DM
            # is accepted, A7), and any outcome this code does not know.
            row.status = "pending"
            row.not_before = now + BACKOFF[min(row.attempts, len(BACKOFF)) - 1]
            row.last_error = error
    if outcome == "forbidden":
        user = await db.get(User, claim.user_id)
        # Only the chat this digest went to: a user who re-linked meanwhile keeps the new one.
        if user is not None and user.telegram_chat_id == claim.chat_id:
            await telegram_service.unlink_user(db, user_id=user.id, now=now, reason="blocked")
    await db.flush()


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
            f"{user.username} hasn't connected Telegram yet (Settings → Notifications).",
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
    """When this exact text was posted for the cycle, and the poster's display name."""

    posted_at: datetime
    posted_by: str | None


@dataclass(frozen=True)
class TeamPostView:
    """The preview (`applied` false: nothing written) or the confirm (`queued` parts). Never a
    chat or topic id (D-25)."""

    applied: bool
    cycle_key: str
    chat_title: str | None
    submitted: int
    expected: int
    parts: list[TeamPartPreview] = field(default_factory=list)
    posted: PostedInfo | None = None
    queued: int = 0


def team_post_key(cycle_key: str, team_text: str) -> str:
    """`r:<cycle>:<sha256 of the text>`: one posting of one text for one cycle (D-20)."""
    return f"r:{cycle_key}:{hashlib.sha256(team_text.encode()).hexdigest()}"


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


async def _posted_info(db: AsyncSession, rows: list[OutboundTelegram]) -> PostedInfo | None:
    """The posting's time (its first part's `created_at`) and poster, or None when there is no
    posting or a part of it failed (then the lead may post it again, A15)."""
    if not rows or any(r.status == "failed" for r in rows):
        return None
    first = rows[0]
    poster = None if first.posted_by is None else await db.get(User, first.posted_by)
    return PostedInfo(
        posted_at=_aware(first.created_at), posted_by=None if poster is None else poster.name
    )


async def post_team_report(
    db: AsyncSession,
    *,
    actor: Actor,
    cycle_ref: str = "current",
    confirm: bool = False,
    now: datetime | None = None,
) -> TeamPostView:
    """Preview or post the team report to the bound team chat (D-20, D-21, D-23). Lead only,
    checked first. Then 503 `telegram_unavailable` without a bot token, 409
    `team_chat_not_bound` without a team chat and 422 `nothing_to_post` when nobody submitted.

    The text is exactly `report_service.team_report`'s `team_text`, split by
    `telegram_format.split_report` from its `header` and `blocks` (A9). The preview writes
    nothing and says, in `posted`, when this exact text was already posted for the cycle. The
    confirm queues one `team_report` row per part (`dedupe_key` `post_key:K`, due now: quiet
    hours never apply, D-11). Nothing but the lead's confirm ever queues a post (D-23).

    The same text again for the cycle is 409 `already_posted` (extras `posted_at`, `posted_by`)
    while no part of it failed; once a part failed, the confirm puts the failed parts back
    (freshly rendered, attempts 0, due now) and the sent ones are not sent again (A15). Posting
    does not need the lead's own Telegram link (A23). Only flushes."""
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
    post_key = team_post_key(team.cycle.key, team.team_text)
    existing = await _posting_rows(db, post_key)
    posted = await _posted_info(db, existing)
    view = TeamPostView(
        applied=False,
        cycle_key=team.cycle.key,
        chat_title=row.team_chat_title,
        submitted=team.submitted,
        expected=team.expected,
        parts=[TeamPartPreview(text=p.plain, chars=u16(p.plain)) for p in rendered],
        posted=posted,
    )
    if not confirm:
        return view
    poster = actor.id if isinstance(actor, User) else None
    if existing and posted is not None:
        when = posted.posted_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
        raise ConflictError(
            "already_posted",
            f"This exact report is already in the team chat (posted {when} by "
            f"{posted.posted_by or 'a former lead'}).",
            extra={"posted_at": posted.posted_at.isoformat(), "posted_by": posted.posted_by},
        )
    if existing:
        # A part of this posting failed (A15): put the failed parts back, freshly rendered; the
        # parts that were sent are not sent again.
        requeued = 0
        for old in existing:
            if old.status != "failed" or old.part is None or old.part > len(rendered):
                continue
            old.status = "pending"
            old.body_html = rendered[old.part - 1].html
            old.attempts = 0
            old.not_before = now
            old.lease_until = None
            old.last_error = None
            old.posted_by = poster
            requeued += 1
        await db.flush()
        return TeamPostView(
            applied=True,
            cycle_key=view.cycle_key,
            chat_title=view.chat_title,
            submitted=view.submitted,
            expected=view.expected,
            parts=view.parts,
            posted=await _posted_info(db, await _posting_rows(db, post_key)),
            queued=requeued,
        )
    for k, part in enumerate(rendered, 1):
        await db.execute(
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
            )
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
        )
    await db.flush()
    posted = await _posted_info(db, await _posting_rows(db, post_key))
    return TeamPostView(
        applied=True,
        cycle_key=view.cycle_key,
        chat_title=view.chat_title,
        submitted=view.submitted,
        expected=view.expected,
        parts=view.parts,
        posted=posted,
        queued=len(rendered),
    )


@dataclass(frozen=True)
class TeamPartClaim:
    """Plain values of one claimed team report part, safe with no session open. The chat and the
    topic are the binding's at the moment of the claim."""

    row_id: int
    post_key: str
    part: int
    parts: int
    chat_id: int
    thread_id: int | None
    body: str


async def _last_team_sent(db: AsyncSession) -> datetime | None:
    value = (
        await db.execute(
            select(func.max(OutboundTelegram.sent_at)).where(
                (OutboundTelegram.kind == "team_report") & (OutboundTelegram.status == "sent")
            )
        )
    ).scalar_one_or_none()
    return _aware(value) if value is not None else None


async def _earlier_parts_sent(db: AsyncSession, row: OutboundTelegram) -> bool:
    waiting = (
        await db.execute(
            select(func.count(OutboundTelegram.id)).where(
                (OutboundTelegram.kind == "team_report")
                & (OutboundTelegram.post_key == row.post_key)
                & (OutboundTelegram.part < row.part)
                & (OutboundTelegram.status != "sent")
            )
        )
    ).scalar_one()
    return waiting == 0


async def claim_next_team_part(db: AsyncSession, *, now: datetime) -> TeamPartClaim | None:
    """Claim the next team report part (D-10, D-11): the lowest due `pending` part, oldest
    posting first, whose earlier parts are all `sent`, and only once the last sent part is
    `TEAM_PART_GAP` old. Quiet hours never apply (the lead pressed the button). Nothing is
    claimed while the team chat is unbound or broken (`team_last_error`): the parts wait for the
    lead to bind it again. The chat and topic ids are read from the state now, never stored on a
    row. None when nothing is due. Only flushes."""
    state_row = await telegram_service.state(db)
    if state_row.team_chat_id is None or state_row.team_last_error is not None:
        return None
    last = await _last_team_sent(db)
    if last is not None and now - last < TEAM_PART_GAP:
        return None
    candidates = (
        (
            await db.execute(
                select(OutboundTelegram)
                .where(
                    (OutboundTelegram.kind == "team_report")
                    & (OutboundTelegram.status == "pending")
                    & (OutboundTelegram.not_before <= now)
                )
                .order_by(OutboundTelegram.id)
            )
        )
        .scalars()
        .all()
    )
    for row in candidates:
        if not row.body_html or row.post_key is None or row.part is None:
            continue
        if not await _earlier_parts_sent(db, row):
            continue
        row.status = "sending"
        row.lease_until = now + CLAIM_LEASE
        row.attempts += 1
        await db.flush()
        return TeamPartClaim(
            row_id=row.id,
            post_key=row.post_key,
            part=row.part,
            parts=row.parts or 1,
            chat_id=state_row.team_chat_id,
            thread_id=state_row.team_thread_id,
            body=row.body_html,
        )
    return None


async def _fail_rest(db: AsyncSession, *, post_key: str, after_part: int) -> None:
    """The parts after a failed one can never go in order: `failed` `previous_part_failed`, the
    body nulled (A7, A8, A15: the lead may post again, which re-queues them)."""
    await db.execute(
        update(OutboundTelegram)
        .where(
            (OutboundTelegram.kind == "team_report")
            & (OutboundTelegram.post_key == post_key)
            & (OutboundTelegram.part > after_part)
            & OutboundTelegram.status.in_(("pending", "sending"))
        )
        .values(
            status="failed",
            body_html=None,
            lease_until=None,
            last_error=PREVIOUS_PART_FAILED,
        )
    )


async def _fail_part(db: AsyncSession, row: OutboundTelegram, error: str) -> None:
    row.status = "failed"
    row.body_html = None
    row.lease_until = None
    row.last_error = error[:_ERROR_MAX]
    if row.post_key is not None and row.part is not None:
        await _fail_rest(db, post_key=row.post_key, after_part=row.part)


async def record_team_part(
    db: AsyncSession, claim: TeamPartClaim, result: SendResult, *, now: datetime
) -> None:
    """Record the outcome of one team report part (D-12 team side, A7, A8, A13):

    - `ok`: `sent`, the body nulled;
    - `forbidden` (403, the bot was removed or lost access): `failed`, the rest of the posting
      `failed` `previous_part_failed`, and the binding marked broken (`team_last_error`
      `http_403`), when the state still names the chat the part went to;
    - `migrated` (the group became a supergroup): the binding moves to the new chat id (same
      condition), the attempt is returned and the part is due at once;
    - `ambiguous` (a read timeout after the request went out; `sendMessage` has no idempotency
      key): `failed` `unknown_outcome` with the rest, never resent on its own: the lead decides;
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
    same_chat = state_row.team_chat_id == claim.chat_id
    migrate_to = getattr(result, "migrate_to", None)
    if outcome == "ok":
        row.status = "sent"
        row.sent_at = now
        row.body_html = None
        row.last_error = None
    elif outcome == "migrated" and type(migrate_to) is int:
        if same_chat:
            state_row.team_chat_id = migrate_to
        row.status = "pending"
        row.attempts = max(row.attempts - 1, 0)
        row.not_before = now
        row.last_error = error
    elif outcome in ("throttled", "hold"):
        row.status = "pending"
        row.attempts = max(row.attempts - 1, 0)
        row.last_error = error
        if outcome == "throttled":
            wait = result.retry_after or THROTTLE_WAIT_SECONDS
            row.not_before = now + timedelta(seconds=max(wait, 1))
    elif outcome == "forbidden":
        await _fail_part(db, row, error)
        if same_chat:
            state_row.team_last_error = TEAM_FORBIDDEN
    elif outcome == "ambiguous":
        await _fail_part(db, row, UNKNOWN_OUTCOME)
    elif outcome in ("permanent", "migrated") or row.attempts >= MAX_ATTEMPTS:
        await _fail_part(db, row, error)
    else:
        row.status = "pending"
        row.not_before = now + BACKOFF[min(row.attempts, len(BACKOFF)) - 1]
        row.last_error = error
    await db.flush()
