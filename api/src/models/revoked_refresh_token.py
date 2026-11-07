"""Refresh JWTs that may no longer be used (WR-02, ADR 0012).

A denylist, not a session table: a refresh JWT is valid unless its `jti` is here (or its `tv` is
stale). Rows are written when a refresh JWT is spent by `/auth/refresh` (`reason='rotated'`) or
presented to `/auth/logout` (`reason='logout'`), and pruned once the JWT would have expired anyway.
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
    # 'rotated' (spent by /auth/refresh) or 'logout'.
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    # The JWT's own `exp`; the row is useless after it and gets pruned.
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
