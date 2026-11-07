"""ticket key watermark: ticket ids (and so `UL-n` keys) are never reused (CR-GAP-01)

`tickets.id` is `INTEGER PRIMARY KEY` without AUTOINCREMENT, so SQLite gives the id of a deleted
top row to the next insert. Since phase 2 the id is the public key `UL-n` (D-01) that people put in
branch names, links and AI-client memory, so a reused id silently re-points those references.

Adding AUTOINCREMENT would need a rebuild of `tickets`, and batch mode drops the FTS5 triggers
(D-29), so this revision only adds a separate one-row table: `ticket_key_watermark(id = 1,
high_water)`, seeded with the current `MAX(tickets.id)`. `ticket_service.create_ticket` assigns
`max(high_water, MAX(tickets.id)) + 1` explicitly and raises the watermark in the same BEGIN
IMMEDIATE transaction. `tickets` itself is not touched, so its triggers stay as they are.

An id that was deleted before this revision ran (above the remaining maximum) cannot be recovered
and may be handed out once more. A downgrade drops the table; a re-upgrade seeds it again from
`MAX(tickets.id)`. No app import.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-07

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ticket_key_watermark",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("high_water", sa.Integer(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_ticket_key_watermark_one_row"),
    )
    op.execute(
        "INSERT INTO ticket_key_watermark (id, high_water) "
        "SELECT 1, COALESCE(MAX(id), 0) FROM tickets"
    )


def downgrade() -> None:
    op.drop_table("ticket_key_watermark")
