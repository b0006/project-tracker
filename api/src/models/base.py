"""Declarative base + common timestamp mixin."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


# Why: SQLAlchemy calls the `default=` callable independently for each column during INSERT,
# so `created_at` and `updated_at` end up microseconds apart and a fresh row would be rendered
# with an "(edited)" marker. Force them equal on insert for every new instance with both cols.
@event.listens_for(Session, "before_flush")
def _sync_updated_at_on_insert(session: Session, _flush_context, _instances) -> None:
    now = _utcnow()
    for obj in session.new:
        has_created = hasattr(obj, "created_at")
        has_updated = hasattr(obj, "updated_at")
        if has_created and has_updated:
            # Defaults haven't fired yet on session.new — set both explicitly so they share a value.
            if obj.created_at is None:
                obj.created_at = now
            obj.updated_at = obj.created_at
