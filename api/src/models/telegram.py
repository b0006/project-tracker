"""Telegram linking, worker state and outbox (Phase 6, D-02..D-04 as amended by A2 and A6,
migration 0017).

`TelegramLinkToken`: one row per issued `/start` token (`user_link`) or team-chat bind token
(`team_chat`). Only the sha256 hex of the token is stored (`token_hash`, unique), never the token,
and neither is ever logged. A token is spent once (`used_at`), dies when a newer one of the same
purpose supersedes it (`superseded_at`) and expires at `expires_at`.

`TelegramState`: the single worker-state row (`id = 1`): the `getUpdates` offset and the time of
the last update, the fan-out watermark over `notifications.id` (ids are never reused since 0017,
so it is exact), the cached bot identity and the team chat binding with its broken marker
(`team_last_error`) and its generation (`team_binding_gen`). Migration 0017 seeds the row; under
the `create_all` test schema the service creates it on first use.

`OutboundTelegram`: the Telegram outbox (`dm` rows from the bell fan-out, `team_report` parts).
Only `telegram_outbox_service`, `telegram_service` (failing the parts of a binding that ended)
and the worker write it. Chat ids are never stored here (they are read from the user or the
state row at claim time) and never leave the server. A `dm` body is nulled at its final
outcome; a team part keeps its body until it is sent, so a re-post re-sends the stored split
(outbox WR-04). `last_error` is a short code, never a token or a response body.
`notification_id` is a plain integer with no FK (A2: nothing references notifications).
Migration 0020 adds `expires_at` and `quiet_bypass` for the meeting DMs (Phase 7, D-22, D-24).

Every timestamp is `UTCDateTime`. Constraint and index names match migration 0017 exactly, so
`alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base

TELEGRAM_LINK_PURPOSES = ("user_link", "team_chat")
OUTBOUND_TELEGRAM_KINDS = ("dm", "team_report")
OUTBOUND_TELEGRAM_STATUSES = ("pending", "sending", "sent", "failed", "skipped")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TelegramLinkToken(Base):
    __tablename__ = "telegram_link_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    # sha256 hex of the token; the raw token is shown once and never stored or logged.
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "purpose IN ('user_link', 'team_chat')", name="ck_telegram_link_tokens_purpose"
        ),
        UniqueConstraint("token_hash", name="uq_telegram_link_tokens_token_hash"),
        Index("ix_telegram_link_tokens_user_purpose", "user_id", "purpose"),
    )


class TelegramState(Base):
    __tablename__ = "telegram_state"

    # Always 1 (ck_telegram_state_one_row).
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # The next `getUpdates` offset and when the last update arrived (A6: after 6 idle days the
    # offset is omitted, because Telegram may restart update ids after a week of silence).
    update_offset: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_update_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The last notifications.id the fan-out has read (D-03, D-05).
    notify_watermark: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Cached from `getMe`.
    bot_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bot_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The team chat binding (D-03, D-16..D-19). `team_last_error` marks a broken binding.
    team_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    team_thread_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    team_chat_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    team_bound_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    team_bound_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    team_last_error: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # +1 on every bind, rebind and unbind (a supergroup migration keeps it): a team-report part
    # is sent only to the binding generation it was confirmed for (outbox HI-02).
    team_binding_gen: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    __table_args__ = (CheckConstraint("id = 1", name="ck_telegram_state_one_row"),)


class OutboundTelegram(Base):
    __tablename__ = "outbound_telegram"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # The DM's recipient (`dm` rows).
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # The bell notice a `dm` row came from; no FK (A2).
    notification_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # `n:<notification id>` for a DM; the team report's own key per part.
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    # Groups the parts of one team report (`r:<binding gen>:<cycle>:<sha>`).
    post_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    part: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Not sent before this time: quiet hours, the digest window, a retry or a 429 hold.
    not_before: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    # Set while a row is `sending`; an expired lease means the worker died mid-send (A8).
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The lead who posted a team report, and its cycle key.
    posted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cycle_key: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # A team-report part: the binding generation it was confirmed for and that chat's title
    # (outbox HI-02); a part of another generation is never sent.
    binding_gen: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chat_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # A meeting DM (Phase 7, D-22, A7): never sent at or after this instant, the occurrence's
    # start (the claim fails it `expired`); NULL = no expiry (every other row).
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The 15-minute meeting reminder of a user with `meeting_15m_quiet_bypass` on (D-24): the
    # quiet hours do not hold it (the per-chat interval still does).
    quiet_bypass: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    __table_args__ = (
        CheckConstraint("kind IN ('dm', 'team_report')", name="ck_outbound_telegram_kind"),
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'skipped')",
            name="ck_outbound_telegram_status",
        ),
        UniqueConstraint("dedupe_key", name="uq_outbound_telegram_dedupe_key"),
        Index("ix_outbound_telegram_status_not_before", "status", "not_before"),
    )
