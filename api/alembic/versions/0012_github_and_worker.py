"""github and worker: the whole Phase 4 schema in one revision (D-31)

- scheduled_runs: one row per (job, period_key) (uq_scheduled_runs_job_period), the worker's
  claim; CHECK status IN ('running', 'done', 'failed') (D-04).
- github_deliveries: the webhook inbox, UNIQUE delivery_id (uq_github_deliveries_delivery_id), the
  raw body as TEXT, CHECK on status, ix_github_deliveries_status_id for the drain (D-09).
- ticket_git_links: one branch or PR snapshot per ticket, FK tickets ON DELETE CASCADE, CHECKs on
  kind/state/source/review_state/ci_state, identity as partial unique indexes per kind
  (uq_git_links_pr WHERE kind = 'pr', uq_git_links_branch WHERE kind = 'branch': NULL pr_number
  would defeat one composite UNIQUE), ix_git_links_repo_pr, ix_git_links_repo_sha,
  ix_git_links_ticket (D-14 as amended).
- github_unmapped_accounts: GitHub accounts seen in deliveries that map to no member, UNIQUE
  github_user_id (uq_github_unmapped_user_id) (D-21).
- users.github_login (uq_users_github_login_lower on lower(github_login)), users.github_user_id
  (uq_users_github_user_id), users.is_system (NOT NULL DEFAULT 0), all plain `op.add_column`
  (users is not an FTS table) (D-19).
- the `github` system user row (D-18): username `github`, or `github-system` when a human already
  owns `github` case-insensitively; an unusable password hash, so it can never log in. Inserted
  only when no `is_system` row exists; a row left behind by a downgrade (same unusable hash) is
  re-adopted instead of duplicated.
- notifications: rebuilt so `event_id` may be NULL, with a new `link` column and the CHECK
  ck_notifications_event_or_reminder (`event_id IS NOT NULL OR reason = 'report_reminder'`): the
  Friday report reminder is a bell notice with no ticket event behind it (D-06 as amended by the
  research gate). Existing rows, the three ix_notifications_* indexes and the FK cascades survive.

No batch mode on tickets or comments; notifications is rebuilt in batch mode (no FTS, no triggers,
nothing references it), which needs foreign keys off, as `alembic/env.py` runs them. The downgrade
deletes the event-less reminder rows before restoring `event_id NOT NULL`. Timestamps are
DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
# No Argon2 hash starts with "!", so verify_password is always False for it (InvalidHashError).
_SYSTEM_PASSWORD_HASH = "!system-account-no-login"


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "scheduled_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job", sa.String(length=64), nullable=False),
        sa.Column("period_key", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        _ts("started_at"),
        _ts("finished_at", nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "status IN ('running', 'done', 'failed')", name="ck_scheduled_runs_status"
        ),
        sa.UniqueConstraint("job", "period_key", name="uq_scheduled_runs_job_period"),
    )

    op.create_table(
        "github_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("delivery_id", sa.String(length=64), nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=True),
        sa.Column("repo_full_name", sa.String(length=200), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        _ts("received_at"),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        _ts("processed_at", nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'done', 'failed', 'ignored')",
            name="ck_github_deliveries_status",
        ),
        sa.UniqueConstraint("delivery_id", name="uq_github_deliveries_delivery_id"),
    )
    op.create_index("ix_github_deliveries_status_id", "github_deliveries", ["status", "id"])

    op.create_table(
        "ticket_git_links",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("repo_full_name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("pr_number", sa.Integer(), nullable=True),
        sa.Column("ref", sa.String(length=300), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("draft", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("base_ref", sa.String(length=300), nullable=True),
        sa.Column("default_branch", sa.String(length=300), nullable=True),
        sa.Column("is_revert", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("drives", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="webhook"),
        sa.Column("author_login", sa.String(length=64), nullable=True),
        sa.Column("author_github_id", sa.Integer(), nullable=True),
        sa.Column("head_sha", sa.String(length=64), nullable=True),
        sa.Column("review_state", sa.String(length=24), nullable=False, server_default="none"),
        sa.Column("ci_state", sa.String(length=16), nullable=False, server_default="none"),
        sa.Column("requested_reviewers_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reviews_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("checks_json", sa.JSON(), nullable=False, server_default="{}"),
        _ts("ready_at", nullable=True),
        _ts("gh_updated_at", nullable=True),
        _ts("merged_at", nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint("kind IN ('pr', 'branch')", name="ck_git_links_kind"),
        sa.CheckConstraint(
            "state IN ('open', 'closed', 'merged', 'unknown')", name="ck_git_links_state"
        ),
        sa.CheckConstraint(
            "source IN ('webhook', 'reconcile', 'manual')", name="ck_git_links_source"
        ),
        sa.CheckConstraint(
            "review_state IN ('none', 'review_required', 'approved', 'changes_requested')",
            name="ck_git_links_review_state",
        ),
        sa.CheckConstraint(
            "ci_state IN ('none', 'pending', 'success', 'failure')", name="ck_git_links_ci_state"
        ),
    )
    op.create_index(
        "uq_git_links_pr",
        "ticket_git_links",
        ["ticket_id", "repo_full_name", "pr_number"],
        unique=True,
        sqlite_where=sa.text("kind = 'pr'"),
    )
    op.create_index(
        "uq_git_links_branch",
        "ticket_git_links",
        ["ticket_id", "repo_full_name", "ref"],
        unique=True,
        sqlite_where=sa.text("kind = 'branch'"),
    )
    op.create_index("ix_git_links_repo_pr", "ticket_git_links", ["repo_full_name", "pr_number"])
    op.create_index("ix_git_links_repo_sha", "ticket_git_links", ["repo_full_name", "head_sha"])
    op.create_index("ix_git_links_ticket", "ticket_git_links", ["ticket_id"])

    op.create_table(
        "github_unmapped_accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("github_user_id", sa.Integer(), nullable=False),
        sa.Column("login", sa.String(length=64), nullable=False),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        _ts("first_seen"),
        _ts("last_seen"),
        sa.Column("sample_ref", sa.String(length=300), nullable=True),
        _ts("dismissed_at", nullable=True),
        sa.UniqueConstraint("github_user_id", name="uq_github_unmapped_user_id"),
    )

    # users is not an FTS table: plain in-place ADD COLUMN, no rebuild.
    op.add_column("users", sa.Column("github_login", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("github_user_id", sa.Integer(), nullable=True))
    op.add_column(
        "users", sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.execute("CREATE UNIQUE INDEX uq_users_github_login_lower ON users (lower(github_login))")
    op.create_index("uq_users_github_user_id", "users", ["github_user_id"], unique=True)

    # The github system user (D-18). A downgrade keeps its row (events may name it as the actor)
    # and drops the flag, so re-adopt that row first instead of creating a second account.
    op.execute(
        "UPDATE users SET is_system = 1, is_active = 1 WHERE id = ("
        f"SELECT min(id) FROM users WHERE password_hash = '{_SYSTEM_PASSWORD_HASH}')"
    )
    op.execute(
        "INSERT INTO users (username, name, password_hash, is_active, role, "
        "must_change_password, token_version, is_system, created_at, updated_at) "
        "SELECT CASE WHEN EXISTS (SELECT 1 FROM users WHERE lower(username) = 'github') "
        "THEN 'github-system' ELSE 'github' END, "
        f"'GitHub', '{_SYSTEM_PASSWORD_HASH}', 1, 'member', 0, 0, 1, "
        "datetime('now'), datetime('now') "
        "WHERE NOT EXISTS (SELECT 1 FROM users WHERE is_system = 1)"
    )

    with op.batch_alter_table("notifications", recreate="always") as b:
        b.alter_column("event_id", existing_type=sa.Integer(), nullable=True)
        b.add_column(sa.Column("link", sa.String(length=200), nullable=True))
        b.create_check_constraint(
            _NOTIFICATIONS_CHECK, "event_id IS NOT NULL OR reason = 'report_reminder'"
        )


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE event_id IS NULL")
    with op.batch_alter_table("notifications", recreate="always") as b:
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.drop_column("link")
        b.alter_column("event_id", existing_type=sa.Integer(), nullable=False)

    # The system user stays (events may reference it) but can no longer act.
    op.execute("UPDATE users SET is_active = 0 WHERE is_system = 1")
    op.drop_index("uq_users_github_user_id", "users")
    op.execute("DROP INDEX IF EXISTS uq_users_github_login_lower")
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "is_system")
    op.drop_column("users", "github_user_id")
    op.drop_column("users", "github_login")

    op.drop_table("github_unmapped_accounts")
    op.drop_index("ix_git_links_ticket", "ticket_git_links")
    op.drop_index("ix_git_links_repo_sha", "ticket_git_links")
    op.drop_index("ix_git_links_repo_pr", "ticket_git_links")
    op.drop_index("uq_git_links_branch", "ticket_git_links")
    op.drop_index("uq_git_links_pr", "ticket_git_links")
    op.drop_table("ticket_git_links")
    op.drop_index("ix_github_deliveries_status_id", "github_deliveries")
    op.drop_table("github_deliveries")
    op.drop_table("scheduled_runs")
