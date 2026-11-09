"""The lead's runtime WIP limits (Phase 5.4, D-01a..D-01c): the one settings row, the per-person
overrides and the append-only history of every change.

`team_settings` holds exactly one row (`id = 1`); a NULL limit means "use the env default".
`team_settings_overrides` holds a personal per-person limit for some users. `team_settings_changes`
records every effective change, one row per field, and is append-only (DB triggers in the
migration, mirrored in `tests/conftest.py`).
Only `services/team_settings_service.py` writes these tables; `services/wip_service.py` reads them.

Every timestamp is `UTCDateTime`. The constraint, index and table-arg names match the flow
migration (`…_daily.py`) exactly, so `alembic check` stays clean. No relationships: the service
reads the user names it needs in one batched query.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class TeamSettings(Base):
    """The one settings row. A NULL limit falls back to the env default."""

    __tablename__ = "team_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    wip_person_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wip_blocked_extra: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wip_review_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint("id = 1", name="ck_team_settings_single_row"),
        CheckConstraint(
            "wip_person_limit IS NULL OR wip_person_limit BETWEEN 1 AND 5",
            name="ck_team_settings_person_limit",
        ),
        CheckConstraint(
            "wip_blocked_extra IS NULL OR wip_blocked_extra BETWEEN 0 AND 3",
            name="ck_team_settings_blocked_extra",
        ),
        CheckConstraint(
            "wip_review_limit IS NULL OR wip_review_limit BETWEEN 1 AND 20",
            name="ck_team_settings_review_limit",
        ),
    )


class TeamSettingsOverride(Base):
    """A person's own WIP limit (D-01c). It replaces the team's per-person limit for them; the
    BLOCKED extra still adds on top. Ignored while the user is deactivated."""

    __tablename__ = "team_settings_overrides"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), primary_key=True, autoincrement=False
    )
    wip_person_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "wip_person_limit BETWEEN 1 AND 5", name="ck_team_settings_overrides_limit"
        ),
    )


class TeamSettingsChange(Base):
    """One changed field (D-01b): `wip_person_limit`, `wip_blocked_extra`, `wip_review_limit` or
    `override:<user_id>`. NULL old or new value = the env default, or no override. Append-only."""

    __tablename__ = "team_settings_changes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    old_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_team_settings_changes_changed_at", "changed_at"),
        # Ids are never reused, so the history order by id is the order of the changes.
        {"sqlite_autoincrement": True},
    )
