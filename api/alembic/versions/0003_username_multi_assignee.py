"""rename users.email -> users.username; drop users.avatar_url;
add ticket_assignees M2M; drop tickets.assignee_id

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-20

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- users: rename email -> username, drop avatar_url ---
    # Drop the old index first; batch_alter_table on sqlite rebuilds the table so we re-create it.
    op.drop_index("ix_users_email", table_name="users")
    with op.batch_alter_table("users") as b:
        b.alter_column("email", new_column_name="username")
        b.drop_column("avatar_url")
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    # --- ticket_assignees M2M ---
    op.create_table(
        "ticket_assignees",
        sa.Column(
            "ticket_id", sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    # Backfill: every existing ticket with a non-null assignee_id becomes a ticket_assignees row
    op.execute(
        "INSERT INTO ticket_assignees (ticket_id, user_id, created_at) "
        "SELECT id, assignee_id, created_at FROM tickets WHERE assignee_id IS NOT NULL"
    )

    # --- drop tickets.assignee_id ---
    op.drop_index("ix_tickets_assignee_id", table_name="tickets")
    with op.batch_alter_table("tickets") as b:
        b.drop_column("assignee_id")


def downgrade() -> None:
    # Add assignee_id back (single value; pick any existing assignee if there were multiple)
    with op.batch_alter_table("tickets") as b:
        b.add_column(
            sa.Column("assignee_id", sa.Integer(),
                      sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
        )
    op.create_index("ix_tickets_assignee_id", "tickets", ["assignee_id"])
    op.execute(
        "UPDATE tickets SET assignee_id = ("
        "  SELECT user_id FROM ticket_assignees WHERE ticket_id = tickets.id LIMIT 1"
        ")"
    )
    op.drop_table("ticket_assignees")
    op.drop_index("ix_users_username", table_name="users")
    with op.batch_alter_table("users") as b:
        b.alter_column("username", new_column_name="email")
        b.add_column(sa.Column("avatar_url", sa.String(length=500), nullable=True))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
