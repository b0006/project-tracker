"""revoked_refresh_tokens.successor_jti: which refresh JWT replaced a spent one (WR-31, ADR 0012)

A spent refresh JWT that comes back after the grace window is theft only if its successor has
been used too (two holders). A lost refresh response leaves the successor unused, so only that
browser must sign in again. The grace window re-issues the successor's jti, so racing tabs stay
on one chain (IN-32).

One nullable column on the denylist table, added with a plain `op.add_column` (no batch mode,
no table rebuild; tickets/comments and their FTS triggers are not touched). Rows written before
this revision have no successor and are handled as "successor unknown".

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-07

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "revoked_refresh_tokens",
        sa.Column("successor_jti", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("revoked_refresh_tokens", "successor_jti")
