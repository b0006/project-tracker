"""roles, forced password change, token_version, case-insensitive usernames, tickets FTS repair

- users.role: 'lead' | 'member' (CHECK ck_users_role), default 'member' (D-01). Backfill: the
  active user `andrew` (any case) becomes lead, else the lowest-id active user (D-02).
- users.must_change_password (default false) and users.token_version (default 0).
- ix_users_username (case-sensitive unique) is replaced by uq_users_username_lower, a unique
  index on lower(username) (D-19). The upgrade aborts BEFORE any DDL, naming the offenders,
  if usernames differ only by case or surrounding whitespace.
- The tickets FTS triggers died when 0003 rebuilt `tickets` in Alembic batch mode. They are
  recreated (IF NOT EXISTS) and tickets_fts is rebuilt so existing tickets are searchable (D-40).

Never use Alembic batch mode on tickets or comments: the table rebuild drops their FTS triggers
(D-29). Plain ALTER TABLE ADD COLUMN on users is safe.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-06

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same three statements as 0002, made idempotent: some DBs may still have them.
_TICKET_TRIGGERS = (
    """
    CREATE TRIGGER IF NOT EXISTS tickets_ai AFTER INSERT ON tickets BEGIN
      INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS tickets_ad AFTER DELETE ON tickets BEGIN
      INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
      VALUES ('delete', old.id, old.title, old.body_md);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS tickets_au AFTER UPDATE ON tickets BEGIN
      INSERT INTO tickets_fts(tickets_fts, rowid, title, body_md)
      VALUES ('delete', old.id, old.title, old.body_md);
      INSERT INTO tickets_fts(rowid, title, body_md) VALUES (new.id, new.title, new.body_md);
    END
    """,
)


def upgrade() -> None:
    conn = op.get_bind()
    dups = (
        conn.execute(
            sa.text(
                "SELECT group_concat(username, ', ') FROM users "
                "GROUP BY lower(trim(username)) HAVING count(*) > 1"
            )
        )
        .scalars()
        .all()
    )
    if dups:  # before any DDL; transactional DDL would roll back anyway
        raise RuntimeError(
            "0006 aborted: usernames that differ only by case/whitespace must be merged or "
            "renamed first: " + "; ".join(dups)
        )

    # Raw SQL so the CHECK is column-level: SQLite's DROP COLUMN refuses a column named in a
    # table-level CHECK, and downgrade() needs to drop it.
    op.execute(
        "ALTER TABLE users ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'member' "
        "CONSTRAINT ck_users_role CHECK (role IN ('lead', 'member'))"
    )
    op.add_column(
        "users",
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0")
    )

    op.execute(
        "UPDATE users SET role = 'lead' WHERE id = COALESCE("
        " (SELECT id FROM users WHERE lower(username) = 'andrew' AND is_active = 1"
        "  ORDER BY id LIMIT 1),"
        " (SELECT min(id) FROM users WHERE is_active = 1))"
    )

    op.drop_index("ix_users_username", table_name="users")
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)

    for ddl in _TICKET_TRIGGERS:
        op.execute(ddl)
    op.execute("INSERT INTO tickets_fts(tickets_fts) VALUES ('rebuild')")


def downgrade() -> None:
    # The tickets triggers stay: they were meant to exist since 0002.
    op.drop_index("uq_users_username_lower", table_name="users")
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.drop_column("users", "token_version")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "role")
