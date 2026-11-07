"""Refresh JWTs that may no longer be used (WR-02, ADR 0012).

A denylist, not a session table: a refresh JWT is valid unless its `jti` is here (or its `tv` is
stale). Rows are written when a refresh JWT is spent by `/auth/refresh` (`reason='rotated'`, with
the `successor_jti` issued in its place), presented to `/auth/logout` (`reason='logout'`), or
cancelled as the unused successor of a reused one (`reason='superseded'`). They are pruned once
the JWT would have expired anyway.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


class RevokedRefreshToken(Base):
    __tablename__ = "revoked_refresh_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # 'rotated' (spent by /auth/refresh), 'logout', or 'superseded' (an unused successor that was
    # cancelled because its spent predecessor came back after the grace window, WR-31).
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    # For 'rotated' rows: the jti of the refresh JWT issued in its place (migration 0008). NULL on
    # rows written before 0008 and on rows of other reasons.
    successor_jti: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revoked_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # The JWT's own `exp`; the row is useless after it and gets pruned.
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
