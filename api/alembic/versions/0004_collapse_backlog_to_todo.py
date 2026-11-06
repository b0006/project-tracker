"""collapse BACKLOG status into TODO

Status enum was IDEA/BACKLOG/TODO/IN_PROGRESS/IN_REVIEW/BLOCKED/DONE/WONTFIX.
With the new Active/Backlog sidebar split, BACKLOG and TODO are semantically
the same bucket ("not yet started"), so we collapse BACKLOG → TODO.

Data-only migration; schema unchanged (status is TEXT, validated at Pydantic boundary).

Revision ID: 0004
Revises: 0003
Create Date: 2026-04-20

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE tickets SET status = 'TODO' WHERE status = 'BACKLOG'")


def downgrade() -> None:
    # Irreversible in practice — we can't tell which TODO tickets used to be BACKLOG.
    # No-op downgrade; leaving the comment so no one's surprised.
    pass
