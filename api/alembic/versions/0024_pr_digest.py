"""pr_digest: the org PR store and the generic Telegram publication schema (Phase 12)

D-04, D-06, D-08, D-12, D-17 (CONTEXT of Phase 12).

- github_pull_requests: one row per org PR, whether or not it names a ticket, keyed by
  (repo_full_name, pr_number) (uq_github_pull_requests_repo_number). The snapshot fields of the
  webhook's PR (title, url, state, draft, the author and whether it is a bot, the requested
  reviewers, the newest review per reviewer and the review state computed from them, GitHub's
  created and updated times, when it was last marked ready, when it merged), the source of the
  last write, and the tracker's own `first_seen_at` and `updated_at`. CHECKs on `state`
  (open, closed, merged), `review_state` (the exact list of ck_git_links_review_state) and
  `source` (webhook, reconcile, manual); ix_github_pull_requests_state serves the digest's
  "open PRs". No body column (size and privacy). AUTOINCREMENT, so a pruned id never comes back.
- telegram_destinations: where a publication goes. `kind` is `user_dm`, `team_chat` or
  `channel` (ck_telegram_destinations_kind); a `user_dm` row needs `user_id`
  (ck_telegram_destinations_user_dm, FK users ON DELETE CASCADE); `chat_id` is set exactly on a
  `channel` row (ck_telegram_destinations_chat): the chat ids of a user's DM and of the team chat
  stay where they are (users, telegram_state) and are read at claim time. One `user_dm` per user
  (uq_telegram_destinations_user_dm) and one `channel` per chat id
  (uq_telegram_destinations_channel), both partial unique indexes. AUTOINCREMENT.
- telegram_subscriptions: one destination x one topic (uq_telegram_subscriptions_destination_
  topic), FK telegram_destinations ON DELETE CASCADE, with `enabled`, the topic's `state_json`
  and `last_queued_at`. `topic` is VARCHAR(32) with no CHECK on purpose: a new topic is code,
  never a migration. AUTOINCREMENT.
- outbound_telegram: ck_outbound_telegram_kind widens to `kind IN ('dm', 'team_report', 'pub')`,
  and the table gains `destination_id` (FK telegram_destinations ON DELETE SET NULL, named
  fk_outbound_telegram_destination_id_telegram_destinations, so an outbox row outlives its
  destination as history) and `topic` (VARCHAR(32)). A `user_dm` publication is a `dm` row with
  both set; `pub` is reserved for chat destinations, which no code writes yet.

Why a rebuild, and why it is safe here. SQLite cannot alter a CHECK in place, so
`outbound_telegram` is rebuilt in batch mode (`recreate="always"`: CREATE the new table, copy,
DROP, RENAME), one batch for the CHECK and the two columns. The `_docs/MIGRATIONS.md` rule holds:
the table has no FTS index and no trigger, and nothing references it (`notification_id` is a plain
integer, A2), the same as the 0019 and 0020 rebuilds of `notifications`. The rebuild keeps every
row and id, the status CHECK, uq_outbound_telegram_dedupe_key,
ix_outbound_telegram_status_not_before and both users foreign keys (`user_id`, `posted_by`).
Migrations run with foreign keys off (alembic/env.py). It is not AUTOINCREMENT (0017 made it
without), so there is no sequence mark to keep. `tickets`, `comments`, `notifications` and
`ticket_git_links` are not touched. The migration test proves rows, ids, indexes, foreign keys,
the triggers and an empty `PRAGMA foreign_key_check`, both ways.

Deploy-safe with the 0023 release: the new columns are nullable and the CHECK is wider; the 0023
code inserts and selects only named columns, so its `dm` and `team_report` rows are unaffected,
and it never reads the three new tables. The rebuild of a few thousand outbox rows holds the
write lock for a moment while the old worker keeps sending (its write waits on busy_timeout). A
code rollback with 0024 still applied: the 0023 sender would merge a waiting topic row into a
bell digest, which is harmless. The migration writes no data row.

Downgrade keeps every row it can: it deletes `pub` rows (none exist in Phase 12) and the
`pending`/`sending` rows that carry a topic (the 0023 sender would merge them into a bell digest);
a sent or failed topic row stays as plain `dm` history. The CHECK narrows back to 0017's text
exactly, the FK and the two columns go, then the three tables.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-25

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND_CHECK = "ck_outbound_telegram_kind"
# _KIND_PREV must equal the CHECK text at the down revision (0017's).
_KIND_PREV = "kind IN ('dm', 'team_report')"
_KIND_NEW = "kind IN ('dm', 'team_report', 'pub')"
_FK_DESTINATION = "fk_outbound_telegram_destination_id_telegram_destinations"


def _ts(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "github_pull_requests",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("repo_full_name", sa.String(length=200), nullable=False),
        sa.Column("pr_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("draft", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("author_login", sa.String(length=64), nullable=True),
        sa.Column("author_github_id", sa.Integer(), nullable=True),
        sa.Column("author_is_bot", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("requested_reviewers_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reviews_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("review_state", sa.String(length=24), nullable=False, server_default="none"),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="webhook"),
        _ts("gh_created_at"),
        _ts("gh_updated_at"),
        _ts("ready_at", nullable=True),
        _ts("merged_at", nullable=True),
        _ts("first_seen_at"),
        _ts("updated_at"),
        sa.CheckConstraint(
            "state IN ('open', 'closed', 'merged')", name="ck_github_pull_requests_state"
        ),
        sa.CheckConstraint(
            "review_state IN ('none', 'review_required', 'approved', 'changes_requested')",
            name="ck_github_pull_requests_review_state",
        ),
        sa.CheckConstraint(
            "source IN ('webhook', 'reconcile', 'manual')", name="ck_github_pull_requests_source"
        ),
        sa.UniqueConstraint(
            "repo_full_name", "pr_number", name="uq_github_pull_requests_repo_number"
        ),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_github_pull_requests_state", "github_pull_requests", ["state"])

    op.create_table(
        "telegram_destinations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("chat_id", sa.BigInteger(), nullable=True),
        sa.Column("thread_id", sa.BigInteger(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column(
            "bound_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("binding_gen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(length=32), nullable=True),
        _ts("created_at"),
        _ts("bound_at", nullable=True),
        sa.CheckConstraint(
            "kind IN ('user_dm', 'team_chat', 'channel')", name="ck_telegram_destinations_kind"
        ),
        sa.CheckConstraint(
            "kind != 'user_dm' OR user_id IS NOT NULL", name="ck_telegram_destinations_user_dm"
        ),
        sa.CheckConstraint(
            "(kind = 'channel') = (chat_id IS NOT NULL)", name="ck_telegram_destinations_chat"
        ),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "uq_telegram_destinations_user_dm",
        "telegram_destinations",
        ["user_id"],
        unique=True,
        sqlite_where=sa.text("kind = 'user_dm'"),
    )
    op.create_index(
        "uq_telegram_destinations_channel",
        "telegram_destinations",
        ["chat_id"],
        unique=True,
        sqlite_where=sa.text("kind = 'channel'"),
    )

    op.create_table(
        "telegram_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "destination_id",
            sa.Integer(),
            sa.ForeignKey("telegram_destinations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # No CHECK on purpose (D-12): a new topic is code, never a migration.
        sa.Column("topic", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("state_json", sa.JSON(), nullable=False, server_default="{}"),
        _ts("last_queued_at", nullable=True),
        _ts("created_at"),
        _ts("updated_at"),
        sa.UniqueConstraint(
            "destination_id", "topic", name="uq_telegram_subscriptions_destination_topic"
        ),
        sqlite_autoincrement=True,
    )

    # The one rebuild: outbound_telegram only (no FTS, no trigger, nothing references it).
    with op.batch_alter_table("outbound_telegram", recreate="always") as b:
        b.add_column(sa.Column("destination_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("topic", sa.String(length=32), nullable=True))
        b.create_foreign_key(
            _FK_DESTINATION,
            "telegram_destinations",
            ["destination_id"],
            ["id"],
            ondelete="SET NULL",
        )
        b.drop_constraint(_KIND_CHECK, type_="check")
        b.create_check_constraint(_KIND_CHECK, _KIND_NEW)


def downgrade() -> None:
    # The 0023 code knows no `pub` row, and its sender would merge a waiting topic row into a bell
    # digest; a sent or failed topic row stays as plain `dm` history.
    op.execute("DELETE FROM outbound_telegram WHERE kind = 'pub'")
    op.execute(
        "DELETE FROM outbound_telegram WHERE topic IS NOT NULL AND status IN ('pending', 'sending')"
    )
    with op.batch_alter_table("outbound_telegram", recreate="always") as b:
        b.drop_constraint(_FK_DESTINATION, type_="foreignkey")
        b.drop_column("topic")
        b.drop_column("destination_id")
        b.drop_constraint(_KIND_CHECK, type_="check")
        b.create_check_constraint(_KIND_CHECK, _KIND_PREV)

    op.drop_table("telegram_subscriptions")
    op.drop_index("uq_telegram_destinations_channel", table_name="telegram_destinations")
    op.drop_index("uq_telegram_destinations_user_dm", table_name="telegram_destinations")
    op.drop_table("telegram_destinations")
    op.drop_index("ix_github_pull_requests_state", table_name="github_pull_requests")
    op.drop_table("github_pull_requests")
