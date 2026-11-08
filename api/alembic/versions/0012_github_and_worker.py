"""github and worker: the whole Phase 4 schema in one revision (D-31)

- notifications: rebuilt so `event_id` may be NULL, with a new `link` column and the CHECK
  ck_notifications_event_or_reminder (`event_id IS NOT NULL OR reason = 'report_reminder'`): the
  Friday report reminder is a bell notice with no ticket event behind it (D-06 as amended by the
  research gate). Existing rows, the three ix_notifications_* indexes and the FK cascades survive.

No batch mode on tickets or comments; notifications is rebuilt in batch mode (no FTS, no triggers,
nothing references it), which needs foreign keys off, as `alembic/env.py` runs them. The downgrade
deletes the event-less reminder rows before restoring `event_id NOT NULL`. Timestamps are
DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"


def upgrade() -> None:
    with op.batch_alter_table("notifications", recreate="always") as b:
        b.alter_column("event_id", existing_type=sa.Integer(), nullable=True)
        b.add_column(sa.Column("link", sa.String(length=200), nullable=True))
        b.create_check_constraint(
            _NOTIFICATIONS_CHECK, "event_id IS NOT NULL OR reason = 'report_reminder'"
        )


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE event_id IS NULL")
    with op.batch_alter_table("notifications", recreate="always") as b:
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.drop_column("link")
        b.alter_column("event_id", existing_type=sa.Integer(), nullable=False)
