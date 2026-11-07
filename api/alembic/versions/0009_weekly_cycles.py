"""weekly cycles: cycles, cycle_tickets, tickets.cycle_id (D-08, D-15)

- cycles: one row per ISO week in TEAM_TZ. UNIQUE (iso_year, iso_week), CHECK on status, and the
  partial unique index uq_cycles_one_active (WHERE status = 'active'): at most one active cycle.
- cycle_tickets: cycle membership history, PK (cycle_id, ticket_id), CHECK on outcome.
- tickets.cycle_id: nullable pointer to the ticket's current cycle, indexed.

Never use Alembic batch mode on tickets or comments: the table rebuild drops their FTS triggers
(D-29). `op.add_column` with a ForeignKey raises NotImplementedError on SQLite ("No support for
ALTER of constraints"), so the FK column is added with a raw `ALTER TABLE … ADD COLUMN …
REFERENCES`, which SQLite does in place. The FK has no ON DELETE clause on purpose: SQLite
reflection does not report inline REFERENCES options, so a clause here would make `alembic check`
drift against the model. Cycles are never deleted, so it would be moot anyway.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime (D-10). No app import.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-07

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cycles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("iso_year", sa.Integer(), nullable=False),
        sa.Column("iso_week", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("summary_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('planned', 'active', 'closed')", name="ck_cycles_status"),
        sa.UniqueConstraint("iso_year", "iso_week", name="uq_cycles_iso_week"),
    )
    op.create_index("ix_cycles_starts_at", "cycles", ["starts_at"])
    op.create_index(
        "uq_cycles_one_active",
        "cycles",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "cycle_tickets",
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("cycles.id"), primary_key=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("added_mid_cycle", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("carried_to_cycle_id", sa.Integer(), sa.ForeignKey("cycles.id"), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "outcome IS NULL OR outcome IN ('done', 'wontfix', 'carried', 'removed')",
            name="ck_cycle_tickets_outcome",
        ),
    )
    op.create_index("ix_cycle_tickets_ticket_id", "cycle_tickets", ["ticket_id"])
    # In place, no table rebuild: the tickets FTS triggers survive (see the docstring).
    op.execute("ALTER TABLE tickets ADD COLUMN cycle_id INTEGER REFERENCES cycles (id)")
    op.create_index("ix_tickets_cycle_id", "tickets", ["cycle_id"])


def downgrade() -> None:
    op.drop_index("ix_tickets_cycle_id", table_name="tickets")
    # SQLite >= 3.35 drops a plain column in place (no rebuild), so the triggers stay.
    op.drop_column("tickets", "cycle_id")
    op.drop_index("ix_cycle_tickets_ticket_id", table_name="cycle_tickets")
    op.drop_table("cycle_tickets")
    op.drop_index("uq_cycles_one_active", table_name="cycles")
    op.drop_index("ix_cycles_starts_at", table_name="cycles")
    op.drop_table("cycles")
