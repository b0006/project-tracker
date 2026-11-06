"""add avatar_color to users

Optional per-user chosen avatar color (hex string like `#faad14`).
NULL = UI falls back to a deterministic hash of the display name.

Revision ID: 0005
Revises: 0004
Create Date: 2026-04-22

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_color", sa.String(length=7), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_color")
