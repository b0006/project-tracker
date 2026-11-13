"""ticket_links: which tickets a ticket needs (Phase 9)

D-05 (CONTEXT of Phase 9).

- ticket_links: the dependency edges between tickets, PK (ticket_id, depends_on_id):
  `ticket_id` needs `depends_on_id`. "Blocks" is the inverse, computed on read, never stored.
  Both FKs are ON DELETE CASCADE, so deleting a ticket drops its links in both directions; a
  ticket never needs itself (ck_ticket_links_not_self). Indexed on `depends_on_id`
  (ix_ticket_links_depends_on_id) for the "blocks" side. `created_by` is the user who added the
  link (NULL for the system actor).

Deploy-safe: create-table only. The 0021 release's code never reads the table, so it keeps
serving while this migration runs. `tickets` is not altered, so its FTS5 triggers are never at
risk, and there is no batch mode anywhere. The table is made with `op.create_table`, whose
table-level FOREIGN KEY options do reflect, so the model carries the same `ondelete` and
`alembic check` stays clean (as in 0016 and 0018).

Timestamps are DateTime(timezone=True); the model wraps them in UTCDateTime. No app import.

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-12

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ticket_links",
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "depends_on_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.CheckConstraint("ticket_id <> depends_on_id", name="ck_ticket_links_not_self"),
    )
    op.create_index("ix_ticket_links_depends_on_id", "ticket_links", ["depends_on_id"])


def downgrade() -> None:
    op.drop_index("ix_ticket_links_depends_on_id", table_name="ticket_links")
    op.drop_table("ticket_links")
