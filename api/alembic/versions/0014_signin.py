"""signin: the whole Phase 5.1 schema in one revision (sign-in by email, email links, the outbox)

- users: `email` (String(320)), `email_verified_at`, `telegram_handle` (String(32), stored without
  the leading `@`) and `self_registered_at`, all nullable and all plain `op.add_column` (users is
  not an FTS table). `email` and `telegram_handle` are unique case-insensitively through
  uq_users_email_lower and uq_users_telegram_lower on lower(), the uq_users_github_login_lower
  precedent of 0012 (D-01 as amended by D-27, D-27 for `self_registered_at`). No FK column on users.
- auth_links: one row per issued sign-in or verification link (D-06). `purpose` is 'login',
  'lead_login' or 'verify_email' (ck_auth_links_purpose). Only the sha256 hex of the link token
  (uq_auth_links_token_hash) and an HMAC of the 6-digit code are stored, never a raw secret.
  FK users ON DELETE CASCADE; `created_by` names the lead behind a 'lead_login'.
  ix_auth_links_user_purpose serves "the newest unused link of this user and purpose".
- outbound_emails: the worker's mail outbox (D-13 as amended by A4/A5). CHECKs on `kind`
  (ck_outbound_emails_kind) and `status` (ck_outbound_emails_status), a random stored
  `idempotency_key` (uq_outbound_emails_idempotency_key; a rowid-derived key would repeat after a
  DB restore), `next_attempt_at` (claim lease and backoff, ix_outbound_emails_status_next for the
  drain) and `expires_at` (the link expiry; the worker fails an expired row without sending).
- notifications: rebuilt in batch mode with `subject_user_id` (FK users ON DELETE SET NULL) and the
  same-named CHECK ck_notifications_event_or_reminder widened to
  `event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined')`: the lead's bell notice
  that someone registered themselves is the second event-less reason (D-21). Existing rows, the
  three ix_notifications_* indexes and the FK cascades survive, as in 0012.

No batch mode on users, tickets or comments; notifications is rebuilt in batch mode (allowed there
as in 0012: no FTS, no triggers, nothing references it), which needs foreign keys off, as
`alembic/env.py` runs them. The downgrade deletes the `member_joined` rows before restoring the
0012 CHECK. Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app
import.

Renumbering (A14): Lane B also claims 0014. If `main` already has a 0014 at merge time, rename
this file to the next free number, set `down_revision` to main's head and update `HEAD` in
test_migrations.py (05.1-21 carries the checklist).

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
_CHECK_0012 = "event_id IS NOT NULL OR reason = 'report_reminder'"
_CHECK_0014 = "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined')"


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    # users is not an FTS table: plain in-place ADD COLUMN, no rebuild.
    op.add_column("users", sa.Column("email", sa.String(length=320), nullable=True))
    op.add_column("users", _ts("email_verified_at", nullable=True))
    op.add_column("users", sa.Column("telegram_handle", sa.String(length=32), nullable=True))
    op.add_column("users", _ts("self_registered_at", nullable=True))
    op.execute("CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email))")
    op.execute("CREATE UNIQUE INDEX uq_users_telegram_lower ON users (lower(telegram_handle))")

    op.create_table(
        "auth_links",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        _ts("created_at"),
        _ts("expires_at"),
        _ts("used_at", nullable=True),
        _ts("superseded_at", nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "purpose IN ('login', 'lead_login', 'verify_email')", name="ck_auth_links_purpose"
        ),
        sa.UniqueConstraint("token_hash", name="uq_auth_links_token_hash"),
    )
    op.create_index("ix_auth_links_user_purpose", "auth_links", ["user_id", "purpose"])

    op.create_table(
        "outbound_emails",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("to_email", sa.String(length=320), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(length=200), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        _ts("created_at"),
        _ts("next_attempt_at"),
        _ts("expires_at", nullable=True),
        _ts("sent_at", nullable=True),
        sa.Column("provider_id", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "kind IN ('login_link', 'verify_email')", name="ck_outbound_emails_kind"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed')", name="ck_outbound_emails_status"
        ),
        sa.UniqueConstraint("idempotency_key", name="uq_outbound_emails_idempotency_key"),
    )
    op.create_index(
        "ix_outbound_emails_status_next", "outbound_emails", ["status", "next_attempt_at"]
    )

    # Existing rows survive the rebuild (0012 precedent); the CHECK keeps its name.
    with op.batch_alter_table("notifications", recreate="always") as b:
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.add_column(
            sa.Column(
                "subject_user_id",
                sa.Integer(),
                sa.ForeignKey(
                    "users.id",
                    name="fk_notifications_subject_user_id_users",
                    ondelete="SET NULL",
                ),
                nullable=True,
            )
        )
        b.create_check_constraint(_NOTIFICATIONS_CHECK, _CHECK_0014)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE reason = 'member_joined'")
    with op.batch_alter_table("notifications", recreate="always") as b:
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.drop_constraint("fk_notifications_subject_user_id_users", type_="foreignkey")
        b.drop_column("subject_user_id")
        b.create_check_constraint(_NOTIFICATIONS_CHECK, _CHECK_0012)

    op.drop_index("ix_outbound_emails_status_next", "outbound_emails")
    op.drop_table("outbound_emails")
    op.drop_index("ix_auth_links_user_purpose", "auth_links")
    op.drop_table("auth_links")

    op.execute("DROP INDEX IF EXISTS uq_users_telegram_lower")
    op.execute("DROP INDEX IF EXISTS uq_users_email_lower")
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "self_registered_at")
    op.drop_column("users", "telegram_handle")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email")
