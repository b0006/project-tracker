"""telegram: the whole Phase 6 schema in one revision (linking, the DM and team-report outbox)

- users: `telegram_chat_id` (BigInteger, the private chat the bot bound), `telegram_username`
  (String(32), what Telegram reported at bind time, display only), `telegram_linked_at` and
  `telegram_notify` (Boolean NOT NULL, server default true: the per-user DM switch), all plain
  `op.add_column` (users is not an FTS table). `telegram_chat_id` is unique where set through
  uq_users_telegram_chat_id (NULLs never collide in SQLite). The Phase 5.1 `telegram_handle` is
  untouched: a hint, never proof (D-01). No FK column on users.
- telegram_link_tokens: one row per issued `/start` or team-chat bind token (D-02). `purpose` is
  'user_link' or 'team_chat' (ck_telegram_link_tokens_purpose). Only the sha256 hex of the token
  is stored (uq_telegram_link_tokens_token_hash), never the token. FK users ON DELETE CASCADE;
  ix_telegram_link_tokens_user_purpose serves "this user's unused tokens of this purpose".
- telegram_state: the one-row worker state (D-03 as amended by A6), `id = 1` only
  (ck_telegram_state_one_row): the `getUpdates` offset and the time of the last update, the
  fan-out watermark over notifications.id, the cached bot identity and the team chat binding
  (`team_bound_by` FK users ON DELETE SET NULL, `team_last_error` the broken marker of D-12/D-19,
  `team_binding_gen` NOT NULL default 0: +1 on every bind, rebind and unbind, kept by a
  supergroup migration; outbox HI-02, amended in place before release).
- outbound_telegram: the worker's Telegram outbox (D-04 as amended by A2). CHECKs on `kind`
  (ck_outbound_telegram_kind) and `status` (ck_outbound_telegram_status), one row per
  `dedupe_key` (uq_outbound_telegram_dedupe_key), `post_key` groups the parts of one team report,
  `not_before` is the quiet-hours / digest / retry time (ix_outbound_telegram_status_not_before
  for the drain). `notification_id` is a plain Integer with no FK (A2): nothing references
  notifications, so it can still be rebuilt in batch mode. `user_id` and `posted_by` FK users
  ON DELETE SET NULL. A team-report part records the binding it was confirmed for
  (`binding_gen`) and that chat's title (`chat_title`), so it never goes to a later binding
  (outbox HI-02).
- notifications: rebuilt in batch mode with SQLite AUTOINCREMENT (A2), so a deleted top id is never
  handed out again and the Telegram watermark never skips a notice. The 0015 CHECK
  ck_notifications_event_or_reminder keeps its name and text; rows, the three ix_notifications_*
  indexes and the FK cascades survive, as in 0012 and 0015.
- The telegram_state row is seeded with `notify_watermark = COALESCE(MAX(notifications.id), 0)`,
  so turning Telegram on never replays history (D-03).

No batch mode on users, tickets or comments; notifications is rebuilt in batch mode (allowed there
as in 0012 and 0015: no FTS, no triggers, nothing references it), which needs foreign keys off, as
`alembic/env.py` runs them. The downgrade drops the three tables, the index and the four columns
and rebuilds notifications without AUTOINCREMENT, keeping every row. Timestamps are
DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Renumbering: written as 0016 on lane A while Lane B may also take 0016; whoever merges second
renames this file and changes `revision` / `down_revision`, `HEAD` and the `test_0016_*` names in
`src/tests/test_migrations.py` (06-15 merge checklist).

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTIFICATIONS_CHECK = "ck_notifications_event_or_reminder"
# Unchanged since 0015 (copied, not imported: a migration never imports another one or the app).
_CHECK_0015 = "event_id IS NOT NULL OR reason IN ('report_reminder', 'member_joined')"


def _ts(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _user_fk(name: str, ondelete: str, nullable: bool = True) -> sa.Column:
    return sa.Column(
        name, sa.Integer(), sa.ForeignKey("users.id", ondelete=ondelete), nullable=nullable
    )


def _rebuild_notifications(autoincrement: bool) -> None:
    # The rebuild copies every row with its id; the CHECK is dropped and re-created with the same
    # name and text because batch mode does not carry reflected CHECKs over (0015 precedent).
    with op.batch_alter_table(
        "notifications",
        recreate="always",
        table_kwargs={"sqlite_autoincrement": autoincrement},
    ) as b:
        b.drop_constraint(_NOTIFICATIONS_CHECK, type_="check")
        b.create_check_constraint(_NOTIFICATIONS_CHECK, _CHECK_0015)


def upgrade() -> None:
    # users is not an FTS table: plain in-place ADD COLUMN, no rebuild.
    op.add_column("users", sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("telegram_username", sa.String(length=32), nullable=True))
    op.add_column("users", _ts("telegram_linked_at", nullable=True))
    op.add_column(
        "users",
        sa.Column("telegram_notify", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("uq_users_telegram_chat_id", "users", ["telegram_chat_id"], unique=True)

    op.create_table(
        "telegram_link_tokens",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _user_fk("user_id", "CASCADE", nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        _ts("created_at"),
        _ts("expires_at"),
        _ts("used_at", nullable=True),
        _ts("superseded_at", nullable=True),
        sa.CheckConstraint(
            "purpose IN ('user_link', 'team_chat')", name="ck_telegram_link_tokens_purpose"
        ),
        sa.UniqueConstraint("token_hash", name="uq_telegram_link_tokens_token_hash"),
    )
    op.create_index(
        "ix_telegram_link_tokens_user_purpose", "telegram_link_tokens", ["user_id", "purpose"]
    )

    op.create_table(
        "telegram_state",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("update_offset", sa.BigInteger(), nullable=True),
        _ts("last_update_at", nullable=True),
        sa.Column("notify_watermark", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bot_username", sa.String(length=64), nullable=True),
        _ts("bot_checked_at", nullable=True),
        sa.Column("team_chat_id", sa.BigInteger(), nullable=True),
        sa.Column("team_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("team_chat_title", sa.String(length=255), nullable=True),
        _user_fk("team_bound_by", "SET NULL"),
        _ts("team_bound_at", nullable=True),
        sa.Column("team_last_error", sa.String(length=32), nullable=True),
        sa.Column("team_binding_gen", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("id = 1", name="ck_telegram_state_one_row"),
    )

    op.create_table(
        "outbound_telegram",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        _user_fk("user_id", "SET NULL"),
        # A2: no FK, so nothing references notifications.
        sa.Column("notification_id", sa.Integer(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column("post_key", sa.String(length=100), nullable=True),
        sa.Column("body_html", sa.Text(), nullable=True),
        sa.Column("part", sa.Integer(), nullable=True),
        sa.Column("parts", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        _ts("not_before"),
        _ts("lease_until", nullable=True),
        sa.Column("last_error", sa.String(length=64), nullable=True),
        _ts("created_at"),
        _ts("sent_at", nullable=True),
        _user_fk("posted_by", "SET NULL"),
        sa.Column("cycle_key", sa.String(length=16), nullable=True),
        sa.Column("binding_gen", sa.Integer(), nullable=True),
        sa.Column("chat_title", sa.String(length=255), nullable=True),
        sa.CheckConstraint("kind IN ('dm', 'team_report')", name="ck_outbound_telegram_kind"),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'skipped')",
            name="ck_outbound_telegram_status",
        ),
        sa.UniqueConstraint("dedupe_key", name="uq_outbound_telegram_dedupe_key"),
    )
    op.create_index(
        "ix_outbound_telegram_status_not_before", "outbound_telegram", ["status", "not_before"]
    )

    # A2: AUTOINCREMENT, so ids are never reused and the watermark is exact.
    _rebuild_notifications(autoincrement=True)

    # D-03: the watermark starts at the newest notice, so enabling Telegram never replays history.
    op.execute(
        "INSERT INTO telegram_state (id, notify_watermark) "
        "SELECT 1, COALESCE(MAX(id), 0) FROM notifications"
    )


def downgrade() -> None:
    op.drop_index("ix_outbound_telegram_status_not_before", "outbound_telegram")
    op.drop_table("outbound_telegram")
    op.drop_table("telegram_state")
    op.drop_index("ix_telegram_link_tokens_user_purpose", "telegram_link_tokens")
    op.drop_table("telegram_link_tokens")

    op.drop_index("uq_users_telegram_chat_id", "users")
    # SQLite >= 3.35 drops a plain column in place (no rebuild).
    op.drop_column("users", "telegram_notify")
    op.drop_column("users", "telegram_linked_at")
    op.drop_column("users", "telegram_username")
    op.drop_column("users", "telegram_chat_id")

    # Back to 0015's plain INTEGER PRIMARY KEY; every row and id is kept.
    _rebuild_notifications(autoincrement=False)
