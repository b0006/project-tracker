"""sub_lead: the per-user flag that lets a member assign tickets to others (Phase 8)

D-02 (CONTEXT of Phase 8).

- users.can_assign: BOOLEAN NOT NULL DEFAULT false. Set only by a lead (D-06); a member with it
  is a sub-lead and may assign and unassign other people (D-01, D-03). Existing rows start off
  (plain members). Deploy-safe with the 0020 release's code: its user inserts leave the column
  out and the server default covers them. `users` is not an FTS table: a plain in-place ADD
  COLUMN, no rebuild; nothing touches `tickets` or `comments`, so their FTS triggers survive.

No app import.

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-12

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # users is not an FTS table: plain in-place ADD COLUMN (the 0017 / 0020 form).
    op.add_column(
        "users",
        sa.Column("can_assign", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "can_assign")
