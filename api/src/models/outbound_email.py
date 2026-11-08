"""The mail outbox (Phase 5.1, D-13 as amended by A4/A5, migration 0015).

One row per message the worker has to send. Only `email_service` (which queues) and the worker
(which sends) write this table. `status` is `pending`, `sent` or `failed`; the worker claims due
`pending` rows by `next_attempt_at` (the lease and the backoff, ix_outbound_emails_status_next),
counts `attempts` and keeps a short `last_error`. `idempotency_key` is random and stored
(uq_outbound_emails_idempotency_key), so the provider never mistakes a new message for an old one
after a DB restore reuses row ids. `expires_at` is the expiry of the link inside the message: an
expired row fails without being sent. The bodies hold a live link and code, so they are nulled
after a send or a final failure.

Every timestamp is `UTCDateTime`. Constraint and index names match migration 0015 exactly, so
`alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base

OUTBOUND_EMAIL_KINDS = ("login_link", "verify_email")
OUTBOUND_EMAIL_STATUSES = ("pending", "sent", "failed")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class OutboundEmail(Base):
    __tablename__ = "outbound_emails"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    to_email: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    next_attempt_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=_utcnow
    )
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    __table_args__ = (
        CheckConstraint("kind IN ('login_link', 'verify_email')", name="ck_outbound_emails_kind"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed')", name="ck_outbound_emails_status"
        ),
        UniqueConstraint("idempotency_key", name="uq_outbound_emails_idempotency_key"),
        Index("ix_outbound_emails_status_next", "status", "next_attempt_at"),
    )
