"""phase_dates: a planned window on roadmap phases (ADR 0031)

- phases.start_date, phases.due_date: DATE, nullable. Both inclusive calendar days, set together
  or not at all (the service's rule: `core/phase_track.check_window`; SQLite cannot add a CHECK
  to an existing table without a rebuild, and the one writer is `roadmap_service`). Existing
  rows stay NULL: no phase has dates until the lead sets them. The free-text `schedule` stays.

Deploy-safe with the 0024 release's code: its phase inserts and reads leave the columns out, and
NULL is their default. `phases` is not an FTS table and has no trigger: a plain in-place ADD
COLUMN, no rebuild; nothing touches `tickets` or `comments`, so their FTS triggers survive.

No app import.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("phases", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("phases", sa.Column("due_date", sa.Date(), nullable=True))


def downgrade() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("phases", "due_date")
    op.drop_column("phases", "start_date")
