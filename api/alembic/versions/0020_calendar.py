"""calendar: per-user time zones and the meeting calendar (Phase 7)

D-01, D-36 (CONTEXT of Phase 7).

- users.timezone: the user's IANA zone (VARCHAR(64), NULL). NULL means "the team default"
  (`settings.TEAM_TZ`), so existing rows need no backfill and a `TEAM_TZ` change moves every
  default user with it. Written only through `core/timezones.stored` (a name in the accepted
  set, never the team zone itself) and read only through `core/timezones.effective`. `users`
  is not an FTS table: a plain in-place ADD COLUMN, no rebuild.

Later plans of Phase 7 extend this file (it is never deployed between them): each adds its own
`_<part>_up` / `_<part>_down` helper pair, `upgrade()` runs the parts in order and
`downgrade()` runs them in reverse. It never rebuilds `tickets` or `comments` (no batch mode on
them), so their FTS triggers survive.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-09

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- users.timezone (D-01) -------------------------------------------------------------------


def _users_timezone_up() -> None:
    op.add_column("users", sa.Column("timezone", sa.String(length=64), nullable=True))


def _users_timezone_down() -> None:
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "timezone")


def upgrade() -> None:
    _users_timezone_up()


def downgrade() -> None:
    _users_timezone_down()
