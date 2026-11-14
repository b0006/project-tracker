"""Telegram linking and the bot's update handling, the database side (Phase 6, D-02, D-14..D-16).

The worker is the only process that talks to Telegram (`worker/telegram.py`); this module never
does any network I/O and never imports the client. Functions here only `flush()`: the worker or
the REST handler owns the transaction.

- `state(db)`: the one `telegram_state` row, created on first use (Pitfall 21: the `create_all`
  test schema has no seeded row) with the fan-out watermark at the newest notification, so
  turning Telegram on never replays the bell's history (D-03).
- `issue_link_token`: a one-time `/start` (`user_link`) or team-chat (`team_chat`) token. The raw
  token is returned once to the caller and never stored or logged; the table keeps its sha256
  (`hash_secret`). Issuing supersedes the user's unused tokens of that purpose (D-02).
- `me`, `create_user_link`, `quiet_hours_view` (REST, D-24, A19): the caller's own view and the
  one-time `t.me` deep link, built from the bot username the worker cached; the API never calls
  Telegram (D-16). 503 `telegram_unavailable` without a token or a cached name, 429
  `rate_limited` above `LINK_TOKENS_PER_HOUR` (counted in the DB).
- `unlink_user`, `disconnect`, `set_notify`, `supersede_tokens`: unlinking (`/stop`, a blocked
  bot, the sender's 403, a lead's password reset), Settings' Disconnect (which also supersedes
  the unused Connect link), the DM switch, and the token cleanup of a deactivation and a reset
  (A21, core HI-01).
- `record_bot_identity`, `poll_offset`: the worker's cached `getMe` answer and the `getUpdates`
  offset.
- `apply_updates`: one `getUpdates` batch, applied in the caller's one transaction together with
  the new offset (D-14, Pitfall 9: a crash before the commit refetches the same batch, and the
  single-use tokens make every bind idempotent). Private chats: `/start TOKEN` binds, `/stop`
  unlinks, `my_chat_member` `kicked` (the user blocked the bot) unlinks with no reply. A chat
  linked to an active, non-system account may ask the read-only query commands (ADR 0028, Phase
  10 D-02): they become `QueryIntent`s like the team chat's, and a bare `/start`, free text or
  any other command gets the command list, ranked as a help text (D-20). An unlinked chat (a deactivated or
  system account's too) gets one fixed help reply for a bare `/start`, `/help`, a query command
  or any other text, never an echo of the input and never a hint why. It returns the replies
  the worker sends after the commit, at most one per chat per batch. Replies
  are plain text (no `parse_mode`), so a display name needs no escaping. Groups and supergroups
  (D-17..D-19): `/start@bot TOKEN`, `/bindchat@bot TOKEN` or a bare `/bindchat TOKEN` binds the
  team chat for the token's lead; every failed check is silent in the group, and any other group
  text is dropped unread (D-18), except a query command (`core.bot_commands`, ADR 0028) from a
  human sender in the bound, unbroken team chat: it becomes a `QueryIntent`, plain data the
  worker answers after the commit in its own session (`worker/telegram_queries.py`, Phase 10
  D-06). A channel never binds (A26).
- `team_chat_status`, `create_team_chat_token`, `unbind_team_chat` (REST, lead only,
  `require_lead` first): the binding as the lead sees it (no ids), the `startgroup` link and the
  `/bindchat@bot` command, and Disconnect.
- `status_counts` (the lead's `/github` Status card, D-24, D-31): whether Telegram is on, whether
  a working team chat is bound, the outbox counts of the last 24 hours and how many people are
  linked. Counts and booleans only; the caller has run `require_lead` already.

Only the bind checks decide; every failed check gets the same "expired" reply, so the bot is no
oracle on which check failed (D-15). Update text is never logged or echoed.
"""

from __future__ import annotations

import logging
import re
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import bot_commands
from ..core.config import settings
from ..core.errors import RateLimitedError, ServiceUnavailableError
from ..core.security import hash_secret
from ..integrations import telegram_cards
from ..models import Notification, OutboundTelegram, TelegramLinkToken, TelegramState, User
from ..models.telegram import TELEGRAM_LINK_PURPOSES
from .authz import Actor, require_lead

log = logging.getLogger("tracker.telegram")

# A link token lives 30 minutes and works once (D-02).
LINK_TTL = timedelta(minutes=30)
# `user_link` tokens one user may be issued per rolling hour, counted in the DB (D-24, T-06-07).
LINK_TOKENS_PER_HOUR = 10
# After this long with no update the `getUpdates` offset is omitted (A6, Pitfall 7): Telegram may
# restart update ids at a random, lower value after a week of silence, and a stored offset above
# it would confirm (drop) the next updates unseen. Every earlier update was already confirmed.
IDLE_OFFSET_RESET = timedelta(days=6)

CONNECTED_TEXT = (
    "Connected to Ulbi Tracker as {name}. You'll get a message when work needs you. "
    "Send /stop to disconnect."
)
EXPIRED_TEXT = (
    "This link has expired. Open Settings → Telegram in the tracker and press Connect again."
)
STOPPED_TEXT = "Disconnected. You can connect again from Settings."
HELP_TEXT = (
    "This bot sends Ulbi Tracker notifications. To connect, open Settings → Telegram in the "
    "tracker and press Connect Telegram. Send /stop to disconnect."
)

# `/start`, an optional `@bot` suffix and an optional deep-link payload (A-Z a-z 0-9 _ -, up to
# 64 characters, Bot API deep links).
_START_RE = re.compile(r"^/start(?:@(\w+))?(?:\s+([A-Za-z0-9_-]{1,64}))?\s*$")
# `/stop` with an optional `@bot` suffix and nothing after it.
_STOP_RE = re.compile(r"^/stop(?:@(\w+))?\s*$")
# The team-chat bind in a group (D-17, A3): `/start@bot TOKEN` (what the `startgroup` link
# posts), `/bindchat@bot TOKEN` (the command the lead types) or a bare `/bindchat TOKEN`.
_GROUP_BIND_RE = re.compile(r"^/(start|bindchat)(?:@(\w+))?\s+([A-Za-z0-9_-]{1,64})\s*$")
_GROUP_TYPES = frozenset({"group", "supergroup"})

TEAM_BOUND_TEXT = "This chat will receive the team's Friday report."
# `telegram_state.team_last_error` when the bot left or was removed from the team chat (D-19).
BOT_REMOVED = "bot_removed"


def telegram_enabled() -> bool:
    """Telegram is on when the server has a bot token (D-26)."""
    return settings.telegram_enabled


async def state(db: AsyncSession) -> TelegramState:
    """The `telegram_state` row (`id = 1`), created on first use. Only flushes."""
    row = await db.get(TelegramState, 1)
    if row is not None:
        return row
    watermark = select(func.coalesce(func.max(Notification.id), 0)).scalar_subquery()
    await db.execute(
        sqlite_insert(TelegramState)
        .values(id=1, notify_watermark=watermark)
        .on_conflict_do_nothing(index_elements=["id"])
    )
    row = await db.get(TelegramState, 1)
    assert row is not None
    return row


# ── link tokens ──────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class IssuedTelegramToken:
    """The raw token exists only here: it goes into the deep link or the bind command, never into
    the database or a log."""

    token: str
    expires_at: datetime

    def __repr__(self) -> str:  # never the token
        return f"IssuedTelegramToken(expires_at={self.expires_at.isoformat()})"


async def _supersede(
    db: AsyncSession, *, user_id: int, purpose: str, now: datetime, keep_id: int | None = None
) -> None:
    stmt = (
        update(TelegramLinkToken)
        .where(
            TelegramLinkToken.user_id == user_id,
            TelegramLinkToken.purpose == purpose,
            TelegramLinkToken.used_at.is_(None),
            TelegramLinkToken.superseded_at.is_(None),
        )
        .values(superseded_at=now)
        .execution_options(synchronize_session=False)
    )
    if keep_id is not None:
        stmt = stmt.where(TelegramLinkToken.id != keep_id)
    await db.execute(stmt)


async def issue_link_token(
    db: AsyncSession, *, user: User, purpose: str, now: datetime
) -> IssuedTelegramToken:
    """Issue one 30-minute token of `purpose` for `user`, superseding the user's unused tokens of
    that purpose first (D-02). `secrets.token_urlsafe(24)` is 32 characters of `[A-Za-z0-9_-]`,
    inside the 64-character deep-link limit. Only flushes."""
    await _supersede(db, user_id=user.id, purpose=purpose, now=now)
    token = secrets.token_urlsafe(24)
    expires_at = now + LINK_TTL
    db.add(
        TelegramLinkToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_secret(token),
            created_at=now,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return IssuedTelegramToken(token=token, expires_at=expires_at)


# ── the user's own link (REST, D-24) ─────────────────────────────────────────


@dataclass(frozen=True)
class QuietHoursView:
    start: str
    end: str
    tz: str
    label: str


@dataclass(frozen=True)
class TelegramMeView:
    """The caller's own Telegram state. Never the chat id (D-25)."""

    enabled: bool
    bot_username: str | None
    linked: bool
    telegram_username: str | None
    linked_at: datetime | None
    notify: bool
    handle_mismatch: bool
    telegram_handle: str | None
    quiet_hours: QuietHoursView | None


_QUIET_RE = re.compile(r"([0-9]{1,2})-([0-9]{1,2})")
_EN_DASH = "\u2013"


def quiet_hours_view() -> QuietHoursView | None:
    """`TELEGRAM_QUIET_HOURS` (`22-09`) in `TEAM_TZ` as display values (A19); `None` when quiet
    hours are off. The label joins the hours with an en dash and names the zone by its last
    segment: "22:00\u201309:00 Moscow time"."""
    raw = settings.TELEGRAM_QUIET_HOURS.strip()
    match = _QUIET_RE.fullmatch(raw)
    if match is None:  # empty (off); the settings validator refuses any other shape
        return None
    start = f"{int(match.group(1)):02d}:00"
    end = f"{int(match.group(2)):02d}:00"
    tz = settings.TEAM_TZ
    place = tz.rsplit("/", 1)[-1].replace("_", " ")
    label = f"{start}{_EN_DASH}{end} {place} time"
    return QuietHoursView(start=start, end=end, tz=tz, label=label)


def _handle_mismatch(user: User) -> bool:
    """D-01: a neutral hint only. True when the user is linked, both the Telegram username and the
    profile handle are set, and they differ ignoring case."""
    if user.telegram_chat_id is None:
        return False
    if not user.telegram_username or not user.telegram_handle:
        return False
    return user.telegram_username.casefold() != user.telegram_handle.casefold()


async def me(db: AsyncSession, *, actor: User) -> TelegramMeView:
    """The caller's own view (D-24). Only flushes (the state row may be created)."""
    row = await state(db)
    return TelegramMeView(
        enabled=telegram_enabled(),
        bot_username=row.bot_username,
        linked=actor.telegram_chat_id is not None,
        telegram_username=actor.telegram_username,
        linked_at=actor.telegram_linked_at,
        notify=bool(actor.telegram_notify),
        handle_mismatch=_handle_mismatch(actor),
        telegram_handle=actor.telegram_handle,
        quiet_hours=quiet_hours_view(),
    )


async def _tokens_since(db: AsyncSession, *, user_id: int, purpose: str, since: datetime) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(TelegramLinkToken)
            .where(
                TelegramLinkToken.user_id == user_id,
                TelegramLinkToken.purpose == purpose,
                TelegramLinkToken.created_at > since,
            )
        )
    ).scalar_one()


async def create_user_link(db: AsyncSession, *, actor: User, now: datetime) -> tuple[str, datetime]:
    """A one-time `https://t.me/<bot>?start=<token>` deep link for the caller (D-02, D-16).

    The API never calls Telegram: the link is built from the bot username the worker cached.
    503 `telegram_unavailable` without a bot token or before the worker cached the username;
    429 `rate_limited` once the caller was issued `LINK_TOKENS_PER_HOUR` links in the last hour
    (counted in the DB, so a restart resets nothing). The URL holds the raw token: the caller
    returns it once and never logs it. Only flushes."""
    if not telegram_enabled():
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't set up on this server yet."
        )
    row = await state(db)
    if not row.bot_username:
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't ready yet. Try again in a minute."
        )
    issued_last_hour = await _tokens_since(
        db, user_id=actor.id, purpose="user_link", since=now - timedelta(hours=1)
    )
    if issued_last_hour >= LINK_TOKENS_PER_HOUR:
        raise RateLimitedError(
            "rate_limited", "Too many Telegram links in an hour. Wait a while and try again."
        )
    issued = await issue_link_token(db, user=actor, purpose="user_link", now=now)
    return f"https://t.me/{row.bot_username}?start={issued.token}", issued.expires_at


async def unlink_user(db: AsyncSession, *, user_id: int, now: datetime, reason: str) -> bool:
    """Clear the user's Telegram binding (chat id, Telegram username, linked-at). The profile
    `telegram_handle` is kept. `telegram_notify` is left as it is here, but a later bind turns
    DMs back on (D-15: connecting means "send me messages"). `reason` is a short code
    (`settings`, `stop`, `blocked`, `reset`, `chat_not_found`); the log carries the user id and
    the code only. True when a binding was cleared; idempotent. Only flushes."""
    user = await db.get(User, user_id)
    if user is None or user.telegram_chat_id is None:
        return False
    user.telegram_chat_id = None
    user.telegram_username = None
    user.telegram_linked_at = None
    await db.flush()
    log.info("telegram: user %s unlinked: %s", user.id, reason)
    return True


async def disconnect(db: AsyncSession, *, user_id: int, now: datetime) -> bool:
    """Settings → Telegram → Disconnect (`DELETE /telegram/link`): unlink the chat and supersede
    the user's unused `user_link` tokens, so a Connect link that was never opened binds nothing
    afterwards (core IN-04). True when a binding was cleared; idempotent. Only flushes."""
    await _supersede(db, user_id=user_id, purpose="user_link", now=now)
    return await unlink_user(db, user_id=user_id, now=now, reason="settings")


async def set_notify(db: AsyncSession, *, actor: User, enabled: bool) -> None:
    """The caller's DM switch (D-24). Only flushes."""
    actor.telegram_notify = enabled
    await db.flush()


# ── the team chat (lead only, D-17..D-19, D-24) ──────────────────────────────


@dataclass(frozen=True)
class TeamChatView:
    """The team chat binding as the lead sees it. Never a chat or topic id (D-25)."""

    enabled: bool
    bound: bool
    chat_title: str | None
    thread: bool
    bound_by: str | None
    bound_at: datetime | None
    broken: bool
    last_error: str | None


async def team_chat_status(db: AsyncSession, *, actor: Actor) -> TeamChatView:
    """The team chat binding (D-19, D-24). `bound_by` is the binding lead's display name (None
    once that account is gone); `broken` is `team_last_error is not None`. Lead only, checked
    first. Only flushes (the state row may be created)."""
    require_lead(actor)
    row = await state(db)
    binder = None if row.team_bound_by is None else await db.get(User, row.team_bound_by)
    return TeamChatView(
        enabled=telegram_enabled(),
        bound=row.team_chat_id is not None,
        chat_title=row.team_chat_title,
        thread=row.team_thread_id is not None,
        bound_by=None if binder is None else binder.name,
        bound_at=row.team_bound_at,
        broken=row.team_last_error is not None,
        last_error=row.team_last_error,
    )


@dataclass(frozen=True)
class TeamChatToken:
    """The raw token lives only in these two strings, returned once and never logged."""

    startgroup_url: str
    command: str
    expires_at: datetime

    def __repr__(self) -> str:  # never the token
        return f"TeamChatToken(expires_at={self.expires_at.isoformat()})"


async def create_team_chat_token(db: AsyncSession, *, actor: User, now: datetime) -> TeamChatToken:
    """A one-time `team_chat` token for the lead (D-17, A3): the `startgroup` deep link and the
    `/bindchat@<bot> <token>` command (privacy mode only shows the bot commands addressed to it,
    Pitfall 4). Lead only, checked before anything else; then 503 `telegram_unavailable` without
    a bot token or a cached bot name, and 429 `rate_limited` above `LINK_TOKENS_PER_HOUR` team
    tokens in the last hour (counted in the DB, like the user links). A new token supersedes the
    lead's older unused one. Only flushes."""
    require_lead(actor)
    if not telegram_enabled():
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't set up on this server yet."
        )
    row = await state(db)
    if not row.bot_username:
        raise ServiceUnavailableError(
            "telegram_unavailable", "Telegram isn't ready yet. Try again in a minute."
        )
    issued_last_hour = await _tokens_since(
        db, user_id=actor.id, purpose="team_chat", since=now - timedelta(hours=1)
    )
    if issued_last_hour >= LINK_TOKENS_PER_HOUR:
        raise RateLimitedError(
            "rate_limited", "Too many team chat links in an hour. Wait a while and try again."
        )
    issued = await issue_link_token(db, user=actor, purpose="team_chat", now=now)
    bot = row.bot_username
    return TeamChatToken(
        startgroup_url=f"https://t.me/{bot}?startgroup={issued.token}",
        command=f"/bindchat@{bot} {issued.token}",
        expires_at=issued.expires_at,
    )


# `last_error` of the team-report parts that were waiting when their binding ended: the chat was
# unbound or replaced (`chat_changed`) or the bot was removed from it (`bot_removed`).
CHAT_CHANGED = "chat_changed"


async def fail_pending_team_parts(db: AsyncSession, *, error: str) -> int:
    """Fail every `pending` team-report part with `error` (outbox HI-02): their binding ended
    (unbound, rebound, or broken: the bot was removed or Telegram refused the chat), so they
    must never go to whatever chat is bound later. A part already `sending` is left to its
    record. The lead sees the posting as not posted and may post again to the new chat. Returns
    how many parts were failed. Only flushes."""
    result = await db.execute(
        update(OutboundTelegram)
        .where((OutboundTelegram.kind == "team_report") & (OutboundTelegram.status == "pending"))
        .values(status="failed", lease_until=None, last_error=error[:64])
        .execution_options(synchronize_session=False)
    )
    await db.flush()
    failed = max(result.rowcount or 0, 0)
    if failed:
        log.info("telegram: %s team report parts failed: %s", failed, error)
    return failed


async def _end_binding(db: AsyncSession, row: TelegramState) -> None:
    """The current binding ends (an unbind or a new bind): its waiting parts fail
    `chat_changed` and the generation moves on, so nothing confirmed for it is ever sent to
    the next chat (outbox HI-02). A supergroup migration is the same chat and keeps both."""
    await fail_pending_team_parts(db, error=CHAT_CHANGED)
    row.team_binding_gen = (row.team_binding_gen or 0) + 1


def _clear_team_chat(row: TelegramState) -> None:
    row.team_chat_id = None
    row.team_thread_id = None
    row.team_chat_title = None
    row.team_bound_by = None
    row.team_bound_at = None
    row.team_last_error = None


async def unbind_team_chat(db: AsyncSession, *, actor: Actor) -> None:
    """Disconnect the team chat (D-19): clears the binding and its broken marker, fails the
    parts still waiting for it (`chat_changed`) and moves the binding generation on (outbox
    HI-02). Idempotent. Lead only, checked first. Only flushes."""
    require_lead(actor)
    row = await state(db)
    was_bound = row.team_chat_id is not None
    if was_bound:
        await _end_binding(db, row)
    _clear_team_chat(row)
    await db.flush()
    if was_bound:
        log.info("telegram: team chat unbound")


async def supersede_tokens(db: AsyncSession, *, user_id: int, now: datetime) -> None:
    """Supersede every unused Telegram token of `user_id`, both purposes (A21): deactivation
    calls it, so a reactivation never revives a token issued before it. Only flushes."""
    for purpose in TELEGRAM_LINK_PURPOSES:
        await _supersede(db, user_id=user_id, purpose=purpose, now=now)
    await db.flush()


# ── counts for the lead's status card (D-24, D-31) ──────────────────────────


@dataclass(frozen=True)
class TelegramCounts:
    """Counts and booleans only: never the token, a chat id, a username or a body (D-25)."""

    enabled: bool
    team_chat_bound: bool
    pending: int
    sent_24h: int
    failed_24h: int
    linked_users: int


async def status_counts(db: AsyncSession, *, now: datetime) -> TelegramCounts:
    """The Telegram line of `GET /github/status`. No lead check here: the route calls it only
    after `github_service.status` has run `require_lead`. Read-only (the state row is read, not
    created). `team_chat_bound` means bound and not broken; `pending` counts the rows still
    waiting (`pending` and `sending`); `sent_24h` counts by `sent_at` and `failed_24h` by
    `created_at` in the last 24 hours; `linked_users` counts active, non-system users with a
    bound chat."""
    since = now - timedelta(hours=24)

    async def _count(*where) -> int:
        return (
            await db.execute(select(func.count()).select_from(OutboundTelegram).where(*where))
        ).scalar_one()

    row = await db.get(TelegramState, 1)
    linked = (
        await db.execute(
            select(func.count())
            .select_from(User)
            .where(
                User.telegram_chat_id.is_not(None),
                User.is_active.is_(True),
                User.is_system.is_(False),
            )
        )
    ).scalar_one()
    return TelegramCounts(
        enabled=telegram_enabled(),
        team_chat_bound=(
            row is not None and row.team_chat_id is not None and row.team_last_error is None
        ),
        pending=await _count(OutboundTelegram.status.in_(("pending", "sending"))),
        sent_24h=await _count(OutboundTelegram.status == "sent", OutboundTelegram.sent_at > since),
        failed_24h=await _count(
            OutboundTelegram.status == "failed", OutboundTelegram.created_at > since
        ),
        linked_users=linked,
    )


# ── worker state ─────────────────────────────────────────────────────────────


async def record_bot_identity(
    db: AsyncSession, *, username: str | None, can_read_all: bool, now: datetime
) -> None:
    """Cache the bot's `getMe` username (D-16); `None` (a rejected token) clears it, so the API
    stops handing out deep links. Only flushes."""
    row = await state(db)
    row.bot_username = username
    row.bot_checked_at = now
    if can_read_all:
        # Privacy mode should stay on (D-18): the bot only needs commands addressed to it.
        log.warning("telegram: privacy mode is off for the bot")
    await db.flush()


async def poll_offset(db: AsyncSession, *, now: datetime) -> int | None:
    """The offset of the next `getUpdates` call; `None` before the first update and once the last
    update is older than `IDLE_OFFSET_RESET` (A6)."""
    row = await state(db)
    if row.last_update_at is not None and now - row.last_update_at > IDLE_OFFSET_RESET:
        return None
    return row.update_offset


# ── updates ──────────────────────────────────────────────────────────────────


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class TgUser(_Lenient):
    id: StrictInt
    is_bot: bool = False
    username: str | None = None


class TgChat(_Lenient):
    id: StrictInt
    type: str
    title: str | None = None


class TgMessage(_Lenient):
    message_id: StrictInt | None = None
    chat: TgChat
    from_: TgUser | None = Field(default=None, alias="from")
    # Set when the message was sent on behalf of a chat (an anonymous admin, a channel).
    sender_chat: TgChat | None = None
    date: StrictInt | None = None
    text: str | None = None
    message_thread_id: StrictInt | None = None
    is_topic_message: bool = False
    migrate_to_chat_id: StrictInt | None = None


class TgChatMember(_Lenient):
    status: str


class TgChatMemberUpdated(_Lenient):
    chat: TgChat
    from_: TgUser | None = Field(default=None, alias="from")
    date: StrictInt | None = None
    new_chat_member: TgChatMember


class TgUpdate(_Lenient):
    update_id: StrictInt
    message: TgMessage | None = None
    my_chat_member: TgChatMemberUpdated | None = None


# How much a reply matters when a batch has more of them than the worker sends (core IN-01): a
# bind confirmation or `/stop` above the expired answer, the expired answer above the help text.
RANK_HELP = 0
RANK_EXPIRED = 1
RANK_CONFIRM = 2


@dataclass(frozen=True)
class Reply:
    """One message the worker sends after the commit (plain text, link previews off). A query
    answer (Phase 10, D-08) replies to the asking message (`reply_to`), and still goes out when
    that message was deleted meanwhile."""

    chat_id: int
    text: str
    thread_id: int | None = None
    rank: int = RANK_HELP
    reply_to: int | None = None

    def payload(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "chat_id": self.chat_id,
            "text": self.text,
            "link_preview_options": {"is_disabled": True},
        }
        if self.thread_id is not None:
            body["message_thread_id"] = self.thread_id
        if self.reply_to is not None:
            body["reply_parameters"] = {
                "message_id": self.reply_to,
                "allow_sending_without_reply": True,
            }
        return body


@dataclass(frozen=True)
class QueryIntent:
    """A query command the poll accepted (Phase 10, ADR 0028, D-06): plain data, no ORM object,
    answered by the worker after the poll's commit. `asker` is the sender's Telegram id, a rate
    key held in memory only; `user_id` is the asker's linked tracker account when the command
    needs one (`/me`), else None. Never logged: the repr names the scope and the command only."""

    chat_id: int
    thread_id: int | None
    reply_to: int | None
    scope: str  # "team" | "private"
    asker: int
    user_id: int | None
    command: str
    args: tuple[str, ...]
    raw: str

    def __repr__(self) -> str:
        return f"QueryIntent(scope={self.scope!r}, command={self.command!r})"


@dataclass
class ApplyResult:
    """What one applied batch leaves for the worker: the replies (at most one per chat, highest
    rank first) and the query intents in arrival order. Intents never replace a reply."""

    replies: list[Reply]
    intents: list[QueryIntent]


async def _bind_user_chat(
    db: AsyncSession, *, msg: TgMessage, sender: TgUser, token: str, now: datetime
) -> Reply:
    """`/start TOKEN` in a private chat: bind the chat to the token's owner (D-15)."""
    chat_id = msg.chat.id
    expired = Reply(chat_id, EXPIRED_TEXT, rank=RANK_EXPIRED)
    # A18: a private chat with the bot has the user's own id; anything else is not a user's DM.
    if msg.chat.type != "private" or chat_id != sender.id or sender.is_bot:
        return expired
    found = (
        await db.execute(
            select(TelegramLinkToken, User)
            .join(User, User.id == TelegramLinkToken.user_id)
            .where(
                TelegramLinkToken.token_hash == hash_secret(token),
                TelegramLinkToken.purpose == "user_link",
                TelegramLinkToken.used_at.is_(None),
                TelegramLinkToken.superseded_at.is_(None),
                TelegramLinkToken.expires_at > now,
                User.is_active.is_(True),
                User.is_system.is_(False),
            )
        )
    ).first()
    if found is None:
        return expired
    link, user = found
    # One chat, one account: another user bound to this chat loses the binding first.
    await db.execute(
        update(User)
        .where(User.telegram_chat_id == chat_id, User.id != user.id)
        .values(telegram_chat_id=None, telegram_username=None, telegram_linked_at=None)
    )
    await db.flush()
    user.telegram_chat_id = chat_id
    user.telegram_username = sender.username[:32] if sender.username else None
    user.telegram_linked_at = now
    # D-15: connecting means "send me messages", so a new bind turns DMs on again (core IN-02).
    user.telegram_notify = True
    link.used_at = now
    await _supersede(db, user_id=user.id, purpose="user_link", now=now, keep_id=link.id)
    await db.flush()
    log.info("telegram: user %s linked", user.id)
    return Reply(chat_id, CONNECTED_TEXT.format(name=user.name), rank=RANK_CONFIRM)


async def _linked_private_user(db: AsyncSession, msg: TgMessage, sender: TgUser) -> User | None:
    """The active, non-system account linked to this private chat, or None (Phase 10, D-02). A
    private chat with the bot has its user's own id (A18), so a sender other than the chat's
    owner, or a bot, is never anyone's linked account."""
    if msg.chat.type != "private" or sender.is_bot or sender.id != msg.chat.id:
        return None
    return (
        await db.execute(
            select(User)
            .where(
                User.telegram_chat_id == msg.chat.id,
                User.is_active.is_(True),
                User.is_system.is_(False),
            )
            .limit(1)
        )
    ).scalar_one_or_none()


async def _private_help(db: AsyncSession, chat_id: int) -> Reply:
    """The command list for a linked private chat (D-20). It ranks as a help text, so a bind
    confirmation or `/stop` in the same batch outranks it and stays the chat's one reply."""
    row = await state(db)
    return Reply(chat_id, telegram_cards.help_text("private", row.bot_username), rank=RANK_HELP)


async def _on_private_start(
    db: AsyncSession, *, msg: TgMessage, sender: TgUser, match: re.Match[str], now: datetime
) -> Reply | None:
    token = match.group(2)
    if token is None:
        # A bare /start: a linked chat gets its command list (D-11, D-20), any other how to connect.
        if await _linked_private_user(db, msg, sender) is not None:
            return await _private_help(db, msg.chat.id)
        return Reply(msg.chat.id, HELP_TEXT)
    return await _bind_user_chat(db, msg=msg, sender=sender, token=token, now=now)


async def _unlink_chat(db: AsyncSession, *, chat_id: int, now: datetime, reason: str) -> None:
    """Unlink whichever user is bound to the private chat `chat_id`, if any."""
    user_id = (
        await db.execute(select(User.id).where(User.telegram_chat_id == chat_id))
    ).scalar_one_or_none()
    if user_id is not None:
        await unlink_user(db, user_id=user_id, now=now, reason=reason)


async def _on_private_stop(
    db: AsyncSession, *, msg: TgMessage, sender: TgUser, match: re.Match[str], now: datetime
) -> Reply | None:
    """`/stop` (D-15): unlink this chat's user, if one is bound, and confirm either way."""
    await _unlink_chat(db, chat_id=msg.chat.id, now=now, reason="stop")
    return Reply(msg.chat.id, STOPPED_TEXT, rank=RANK_CONFIRM)


PrivateHandler = Callable[..., Awaitable["Reply | None"]]

# One handler per private command. Anything else, `/help` included, gets the help reply.
_PRIVATE_COMMANDS: tuple[tuple[re.Pattern[str], PrivateHandler], ...] = (
    (_START_RE, _on_private_start),
    (_STOP_RE, _on_private_stop),
)


def _bind_refused(reason: str, chat_type: str) -> None:
    """One INFO line per refused team-chat bind (deploy WR-07): the reason code and the chat type
    only, never an id, the token or any text. The group itself still gets no reply."""
    log.info("telegram: team-chat bind refused: %s (%s)", reason, chat_type)


async def _bind_team_chat(
    db: AsyncSession, *, msg: TgMessage, sender: TgUser, token: str, now: datetime
) -> Reply | None:
    """A bind command in a group or supergroup (D-17, A4, A24). Binds only when the token is a
    live `team_chat` token whose user is still an active, non-system lead and the sender is that
    lead's own linked Telegram account. A lead posting as an anonymous admin has a bot `from`
    (`GroupAnonymousBot`) and a `sender_chat`, and so has a message sent on behalf of a channel:
    both fail here (Pitfall 16). Every failed check returns None: no reply in the group, so the
    bot is no oracle on which check failed; the worker log gets one INFO line with the reason
    code (`not_a_group`, `anonymous_sender`, `dead_token`, `not_lead`, `sender_mismatch`) and
    the chat type, for the operator (deploy WR-07). Only flushes."""
    chat_type = msg.chat.type
    if chat_type not in _GROUP_TYPES:
        _bind_refused("not_a_group", chat_type)
        return None
    if sender.is_bot or msg.sender_chat is not None:
        _bind_refused("anonymous_sender", chat_type)
        return None
    link = (
        await db.execute(
            select(TelegramLinkToken).where(
                TelegramLinkToken.token_hash == hash_secret(token),
                TelegramLinkToken.purpose == "team_chat",
            )
        )
    ).scalar_one_or_none()
    if (
        link is None
        or link.used_at is not None
        or link.superseded_at is not None
        or link.expires_at <= now
    ):
        _bind_refused("dead_token", chat_type)
        return None
    lead = await db.get(User, link.user_id)
    if lead is None or not lead.is_active or lead.is_system or lead.role != "lead":
        _bind_refused("not_lead", chat_type)
        return None
    if lead.telegram_chat_id is None or lead.telegram_chat_id != sender.id:
        _bind_refused("sender_mismatch", chat_type)
        return None
    row = await state(db)
    # A bind (also of the same chat again) starts a new generation: parts still waiting for the
    # old binding fail `chat_changed` and are never sent here (outbox HI-02).
    await _end_binding(db, row)
    row.team_chat_id = msg.chat.id
    # Only a forum topic is a thread to post into; a reply thread is not (A4, Pitfall 5).
    row.team_thread_id = msg.message_thread_id if msg.is_topic_message else None
    row.team_chat_title = msg.chat.title[:255] if msg.chat.title else None
    row.team_bound_by = lead.id
    row.team_bound_at = now
    row.team_last_error = None
    link.used_at = now
    await _supersede(db, user_id=lead.id, purpose="team_chat", now=now, keep_id=link.id)
    await db.flush()
    log.info("telegram: team chat bound by user %s", lead.id)
    return Reply(msg.chat.id, TEAM_BOUND_TEXT, thread_id=row.team_thread_id, rank=RANK_CONFIRM)


async def _migrate_team_chat(db: AsyncSession, *, old_id: int, new_id: int) -> None:
    """The group became a supergroup (`migrate_to_chat_id`, a service message the bot gets
    whatever the privacy mode, Pitfall 15): the old id is dead, so the binding follows the new
    one. It is the same chat, so the binding generation is kept and waiting parts still go
    (outbox HI-02). A migration of any other chat changes nothing. Only flushes."""
    row = await state(db)
    if row.team_chat_id is None or row.team_chat_id != old_id:
        return
    row.team_chat_id = new_id
    await db.flush()
    log.info("telegram: team chat moved to its supergroup")


async def _team_query(
    db: AsyncSession, msg: TgMessage, sender: TgUser, text: str, *, bot_username: str | None
) -> QueryIntent | None:
    """A query command in a group (Phase 10, D-01, D-02): an intent only in the bound team chat
    while its binding works, and only from a human (not a bot, not an anonymous admin or a
    channel post). Anything else is None with no log line: the bot is silent everywhere else and
    never says why (no oracle)."""
    command = bot_commands.parse(text, bot_username=bot_username)
    if command is None:
        return None
    row = await state(db)
    if row.team_chat_id is None or row.team_chat_id != msg.chat.id:
        return None
    if row.team_last_error is not None or sender.is_bot or msg.sender_chat is not None:
        return None
    user_id = None
    if command.name == "me":
        user_id = (
            await db.execute(
                select(User.id).where(
                    User.telegram_chat_id == sender.id,
                    User.is_active.is_(True),
                    User.is_system.is_(False),
                )
            )
        ).scalar_one_or_none()
    return QueryIntent(
        chat_id=msg.chat.id,
        # The answer goes where the question was: a forum topic is a thread, a reply thread is
        # not (the bind's rule, A4).
        thread_id=msg.message_thread_id if msg.is_topic_message else None,
        reply_to=msg.message_id,
        scope="team",
        asker=sender.id,
        user_id=user_id,
        command=command.name,
        args=command.args,
        raw=command.raw,
    )


async def _on_group_message(
    db: AsyncSession, msg: TgMessage, *, bot_username: str | None, now: datetime
) -> Reply | QueryIntent | None:
    """A message in a group or supergroup. A bind command addressed to this bot (or to no bot)
    is acted on first; then a query command in the bound team chat becomes an intent (ADR
    0028). Any other text is dropped unread: never stored, logged or answered (D-18)."""
    if msg.migrate_to_chat_id is not None:
        await _migrate_team_chat(db, old_id=msg.chat.id, new_id=msg.migrate_to_chat_id)
        return None
    if msg.from_ is None or msg.text is None:
        return None
    match = _GROUP_BIND_RE.match(msg.text.strip())
    if match is None:
        return await _team_query(db, msg, msg.from_, msg.text, bot_username=bot_username)
    addressed_to = match.group(2)
    if addressed_to is not None and (
        not bot_username or addressed_to.casefold() != bot_username.casefold()
    ):
        return None  # a command for another bot
    return await _bind_team_chat(db, msg=msg, sender=msg.from_, token=match.group(3), now=now)


async def _on_message(
    db: AsyncSession, msg: TgMessage, *, now: datetime
) -> Reply | QueryIntent | None:
    if msg.chat.type in _GROUP_TYPES:
        row = await state(db)
        return await _on_group_message(db, msg, bot_username=row.bot_username, now=now)
    if msg.chat.type == "channel":
        # A26: posting to a channel is deferred and a channel never binds. Say so in the log
        # when someone tries (WR-07); everything else in a channel is dropped unread.
        if msg.text is not None and _GROUP_BIND_RE.match(msg.text.strip()):
            _bind_refused("not_a_group", "channel")
        return None
    if msg.chat.type != "private" or msg.from_ is None or msg.text is None:
        return None  # a message with no sender or text, or an unknown chat type
    text = msg.text.strip()
    for pattern, handler in _PRIVATE_COMMANDS:
        match = pattern.match(text)
        if match is not None:
            return await handler(db, msg=msg, sender=msg.from_, match=match, now=now)
    user = await _linked_private_user(db, msg, msg.from_)
    if user is None:
        # An unlinked chat (also a deactivated or system account's): `/help`, a query command,
        # any other command or free text all get the same fixed help text, never an echo of the
        # input and never a hint why nothing else was answered (D-02, no oracle).
        return Reply(msg.chat.id, HELP_TEXT)
    row = await state(db)
    command = bot_commands.parse(text, bot_username=row.bot_username)
    if command is None:
        # Free text, an unknown command, another bot's or a stray `/bindchat`: the command list,
        # which never echoes the input (D-20).
        return await _private_help(db, msg.chat.id)
    return QueryIntent(
        chat_id=msg.chat.id,
        thread_id=msg.message_thread_id if msg.is_topic_message else None,  # the bind's rule (A4)
        reply_to=msg.message_id,
        scope="private",
        asker=msg.from_.id,
        user_id=user.id,
        command=command.name,
        args=command.args,
        raw=command.raw,
    )


async def _on_my_chat_member(
    db: AsyncSession, member: TgChatMemberUpdated, *, now: datetime
) -> Reply | None:
    """The bot's own membership changed. In a private chat `kicked` means the user blocked the
    bot (D-15): unlink, no reply (it could not be delivered). `member` (unblocked) relinks
    nothing: only a new `/start` token binds. In the bound team chat `left` or `kicked` marks the
    binding broken (`bot_removed`); being added back fixes nothing until the lead binds again."""
    if member.chat.type == "private" and member.new_chat_member.status == "kicked":
        await _unlink_chat(db, chat_id=member.chat.id, now=now, reason="blocked")
    elif member.chat.type in _GROUP_TYPES and member.new_chat_member.status in ("left", "kicked"):
        # The bot left or was removed from the team chat (D-19): keep the binding and mark it
        # broken, so the lead sees why posting stopped; a new bind clears the marker.
        row = await state(db)
        if row.team_chat_id is not None and row.team_chat_id == member.chat.id:
            row.team_last_error = BOT_REMOVED
            # The waiting parts can never go out now (outbox HI-02); the lead binds again.
            await fail_pending_team_parts(db, error=BOT_REMOVED)
            await db.flush()
            log.info("telegram: the bot was removed from the team chat")
    return None


async def _apply_one(
    db: AsyncSession, update_: TgUpdate, *, now: datetime
) -> Reply | QueryIntent | None:
    if update_.message is not None:
        return await _on_message(db, update_.message, now=now)
    if update_.my_chat_member is not None:
        return await _on_my_chat_member(db, update_.my_chat_member, now=now)
    return None


def _update_time(update_: TgUpdate, *, now: datetime) -> datetime | None:
    """When Telegram created the update (its message's or membership change's `date`), never
    later than `now`; None when it carries no date."""
    inner = update_.message or update_.my_chat_member
    date = None if inner is None else inner.date
    if date is None or date <= 0:
        return None
    try:
        return min(datetime.fromtimestamp(date, UTC), now)
    except (OverflowError, OSError, ValueError):
        return None


async def apply_updates(db: AsyncSession, updates: list[Any], *, now: datetime) -> ApplyResult:
    """Apply one `getUpdates` batch and move the offset past it, in the caller's transaction.

    Every update with an integer `update_id` moves the offset, also one that cannot be parsed or
    is not handled (unknown types can arrive for a moment after `allowed_updates` changes), and
    also one whose handling raised (core WR-03): each update runs in its own savepoint, so a
    failing one is rolled back alone, logged by its `update_id` and the exception class only,
    and skipped; it can never wedge the poll on the same batch.

    At most one reply per chat: a higher-ranked reply (a bind confirmation, `/stop`) is never
    replaced by a lower one (the help text), and among equals the last one wins. The replies come
    back highest rank first, so the worker's per-tick cap drops help texts before confirmations
    (core IN-01). Query commands come back as `QueryIntent`s in arrival order, beside the
    replies (Phase 10, ADR 0028): this transaction only records them, and the worker computes
    the answers after the commit in a session of their own (D-06). `last_update_at` is the newest update's own time when it carries one (core
    IN-03: Telegram's week of silence counts from its updates, not from when the worker read
    them), else `now`. Only flushes."""
    ids: list[int] = []
    replies: dict[int, Reply] = {}
    intents: list[QueryIntent] = []
    newest: datetime | None = None
    for raw in updates:
        if not isinstance(raw, dict):
            continue
        update_id = raw.get("update_id")
        if type(update_id) is int:
            ids.append(update_id)
        try:
            parsed = TgUpdate.model_validate(raw)
        except ValidationError:
            continue
        seen = _update_time(parsed, now=now)
        if seen is not None and (newest is None or seen > newest):
            newest = seen
        try:
            async with db.begin_nested():
                reply = await _apply_one(db, parsed, now=now)
        except Exception as exc:  # one bad update never blocks the queue
            log.warning("telegram: update %s skipped: %s", parsed.update_id, type(exc).__name__)
            continue
        if isinstance(reply, QueryIntent):
            intents.append(reply)
        elif reply is not None:
            held = replies.get(reply.chat_id)
            if held is not None and held.rank > reply.rank:
                continue
            replies.pop(reply.chat_id, None)
            replies[reply.chat_id] = reply
    if ids:
        row = await state(db)
        row.update_offset = max(ids) + 1
        row.last_update_at = newest or now
        await db.flush()
    return ApplyResult(replies=sorted(replies.values(), key=lambda r: -r.rank), intents=intents)
