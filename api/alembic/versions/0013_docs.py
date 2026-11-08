"""docs: doc_pages, doc_page_versions, doc_sections (+ doc_sections_fts), doc_comments (D-04)

- doc_pages: one row per page, repo-synced (`source = 'repo'`) or lead-edited (`source = 'team'`),
  unique by `path` (uq_doc_pages_path). `current_version` points at the latest row of
  doc_page_versions; `revision` is the optimistic-concurrency counter bumped on every page write.
  `visibility` is 'team' (everyone) or 'lead' (leads only, D-19); a repo page is always 'team'
  (ck_doc_pages_repo_visibility). Pages are never hard-deleted: `archived_at` is the soft state.
- doc_page_versions: the page history, versions 1, 2, … per page
  (uq_doc_page_versions_page_version). `author_id` is NULL for the repo sync, which records the
  bundle key in `source_ref`. Two BEFORE UPDATE / BEFORE DELETE triggers abort any change, so the
  database itself refuses to rewrite or remove history (copied from 0011).
- doc_sections: derived data, rebuilt by docs_service on every save and sync, one row per
  h1-h4 section (plus a level-0 row for the text before the first heading). The external-content
  FTS5 index doc_sections_fts follows it through doc_sections_ai/_ad/_au, shaped exactly like
  tickets_fts (0002). The `_fts` suffix keeps it and its shadow tables out of `alembic check`.
- doc_comments: comments on any page, soft-deleted with `deleted_at`. `lead_only` records that
  the page was lead-only when the comment was written, so the comment stays hidden from members
  after the page becomes `team` (D-19, review round 2 WR-05; added to this unreleased revision).

No batch mode: new tables only; tickets and comments and their FTS triggers are untouched. The FKs
have no ON DELETE clause: pages and users are never deleted, and a cascade into
doc_page_versions would collide with its DELETE trigger. Timestamps are DateTime(timezone=True);
the models wrap them in UTCDateTime. No app import.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-08

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TRIGGERS = (
    "doc_sections_au",
    "doc_sections_ad",
    "doc_sections_ai",
    "doc_page_versions_no_delete",
    "doc_page_versions_no_update",
)


def upgrade() -> None:
    op.create_table(
        "doc_pages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("path", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False, server_default="page"),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("superseded_by_path", sa.String(length=200), nullable=True),
        sa.Column("visibility", sa.String(length=8), nullable=False, server_default="team"),
        sa.Column("spec_labels", sa.JSON(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("path", name="uq_doc_pages_path"),
        sa.CheckConstraint("source IN ('repo', 'team')", name="ck_doc_pages_source"),
        sa.CheckConstraint("kind IN ('page', 'adr')", name="ck_doc_pages_kind"),
        sa.CheckConstraint(
            "status IS NULL OR status IN ('proposed', 'accepted', 'superseded')",
            name="ck_doc_pages_status",
        ),
        sa.CheckConstraint("visibility IN ('team', 'lead')", name="ck_doc_pages_visibility"),
        sa.CheckConstraint(
            "source = 'team' OR visibility = 'team'", name="ck_doc_pages_repo_visibility"
        ),
    )
    op.create_table(
        "doc_page_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("doc_pages.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("superseded_by_path", sa.String(length=200), nullable=True),
        sa.Column("visibility", sa.String(length=8), nullable=False, server_default="team"),
        sa.Column("spec_labels", sa.JSON(), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("source_ref", sa.String(length=64), nullable=True),
        sa.Column("change_note", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("page_id", "version", name="uq_doc_page_versions_page_version"),
    )
    op.execute(
        "CREATE TRIGGER doc_page_versions_no_update "
        "BEFORE UPDATE ON doc_page_versions "
        "BEGIN SELECT RAISE(ABORT, 'doc_page_versions is append-only'); END;"
    )
    op.execute(
        "CREATE TRIGGER doc_page_versions_no_delete "
        "BEFORE DELETE ON doc_page_versions "
        "BEGIN SELECT RAISE(ABORT, 'doc_page_versions is append-only'); END;"
    )
    op.create_table(
        "doc_sections",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("doc_pages.id"), nullable=False),
        sa.Column("anchor", sa.String(length=300), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_doc_sections_page_id", "doc_sections", ["page_id"])
    op.execute(
        "CREATE VIRTUAL TABLE doc_sections_fts USING fts5("
        "heading, text, content='doc_sections', content_rowid='id', "
        "tokenize='porter unicode61')"
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_ai AFTER INSERT ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_ad AFTER DELETE ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
        END
        """
    )
    op.execute(
        """
        CREATE TRIGGER doc_sections_au AFTER UPDATE ON doc_sections BEGIN
          INSERT INTO doc_sections_fts(doc_sections_fts, rowid, heading, text)
          VALUES ('delete', old.id, old.heading, old.text);
          INSERT INTO doc_sections_fts(rowid, heading, text) VALUES (new.id, new.heading, new.text);
        END
        """
    )
    op.create_table(
        "doc_comments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("page_id", sa.Integer(), sa.ForeignKey("doc_pages.id"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lead_only", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_doc_comments_page_id", "doc_comments", ["page_id"])


def downgrade() -> None:
    for trigger in _TRIGGERS:
        op.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    op.execute("DROP TABLE IF EXISTS doc_sections_fts")
    op.drop_index("ix_doc_comments_page_id", "doc_comments")
    op.drop_index("ix_doc_sections_page_id", "doc_sections")
    op.drop_table("doc_comments")
    op.drop_table("doc_sections")
    op.drop_table("doc_page_versions")
    op.drop_table("doc_pages")
