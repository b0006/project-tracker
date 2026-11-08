"""Issued sign-in and verification links (Phase 5.1, D-06, migration 0015).

One row per link. `purpose` is `login` (the emailed sign-in link and code), `lead_login` (the
one-time link a lead copies for a teammate) or `verify_email` (the confirmation of an address).
The table holds only the sha256 hex of the link token (`token_hash`, unique) and an HMAC of the
6-digit code (`code_hash`), never a raw secret, so a DB dump spends nothing. `email` is the
address the link went to; `created_by` is the lead behind a `lead_login`. A link is spent once
(`used_at`), dies when a newer link of the same purpose supersedes it (`superseded_at`) or after
too many wrong codes (`attempts`), and expires at `expires_at`.

Every timestamp is `UTCDateTime`. Constraint and index names match migration 0015 exactly, so
`alembic check` stays clean.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base

AUTH_LINK_PURPOSES = ("login", "lead_login", "verify_email")


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AuthLink(Base):
    __tablename__ = "auth_links"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    __table_args__ = (
        CheckConstraint(
            "purpose IN ('login', 'lead_login', 'verify_email')", name="ck_auth_links_purpose"
        ),
        UniqueConstraint("token_hash", name="uq_auth_links_token_hash"),
        Index("ix_auth_links_user_purpose", "user_id", "purpose"),
    )
