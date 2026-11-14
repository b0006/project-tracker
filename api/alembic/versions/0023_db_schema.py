"""db_schema: generated doc pages and the schema refresh state (Phase 11)

D-04, D-11, D-12, D-14 (CONTEXT of Phase 11).

- doc_pages: a third `source`, `'generated'` (ck_doc_pages_source now reads
  `source IN ('repo', 'team', 'generated')`), and `source` widens from VARCHAR(8) to VARCHAR(16).
  A generated page is the database schema page the worker builds from the product's
  schema.prisma under the reserved root `generated/`; it is written only by
  `docs_service.write_generated_page` and is read-only everywhere else.
  ck_doc_pages_repo_visibility keeps its text (`source = 'team' OR visibility = 'team'`), so a
  generated page can only be team-visible. An earlier downgrade parks a generated page as an
  archived `repo` page; this upgrade turns any `repo` page under `generated/` back into a
  generated one.
- db_schema_state: the one row (`id = 1`) of the refresh job's state: the request and handled
  counters, the last check's time, outcome and error code, the commit and blob shas and the
  generator version. Counts and codes only; created on first use by the service.

Why a rebuild, and why it is safe here. SQLite cannot alter a CHECK in place, so `doc_pages` is
rebuilt in batch mode (`recreate="always"`: CREATE the new table, copy, DROP, RENAME). That bends
the `_docs/MIGRATIONS.md` rule "nothing references it": `doc_page_versions`, `doc_sections` and
`doc_comments` reference `doc_pages.id` (ADR 0029 records it). The rebuild keeps every row and id,
and the children's `REFERENCES doc_pages (id)` clauses name the table, not the copy, so they
point at the rebuilt table again once it is renamed. Migrations run with foreign keys off
(alembic/env.py), so the DROP of the referenced table neither fails nor cascades. `doc_pages`
itself has no trigger and no FTS index: the append-only triggers live on `doc_page_versions`, the
FTS5 triggers on `doc_sections`, and neither table is rebuilt. `tickets` and `comments` are not
touched. The migration test proves rows, child links, triggers, both docs FTS indexes and an
empty `PRAGMA foreign_key_check`, both ways.

Deploy-safe: the 0022 release never writes `generated` and never reads `db_schema_state`; a
wider CHECK and a wider VARCHAR accept everything it writes. The rebuild of about a hundred rows
holds the write lock for a moment while the old release keeps serving.

Downgrade keeps every row: a generated page becomes an archived `repo` page (the 0022 code then
treats it as read-only and keeps it out of the tree; its versions are untouched, since they are
append-only), the CHECK and the column narrow back, and `db_schema_state` is dropped (it holds
only the refresh state, which the next check rebuilds).

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-14

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SOURCE_CHECK = "ck_doc_pages_source"
# _SOURCE_PREV must equal the CHECK text at the down revision (0013).
_SOURCE_PREV = "source IN ('repo', 'team')"
_SOURCE_NEW = "source IN ('repo', 'team', 'generated')"


def _rebuild_doc_pages(check: str, *, length: int, existing_length: int) -> None:
    """Rebuild `doc_pages` with ck_doc_pages_source set to `check` and `source` as
    VARCHAR(`length`). Every other column, constraint and row is copied as it is."""
    with op.batch_alter_table("doc_pages", recreate="always") as b:
        b.drop_constraint(_SOURCE_CHECK, type_="check")
        b.create_check_constraint(_SOURCE_CHECK, check)
        b.alter_column(
            "source",
            type_=sa.String(length=length),
            existing_type=sa.String(length=existing_length),
            existing_nullable=False,
        )


def upgrade() -> None:
    _rebuild_doc_pages(_SOURCE_NEW, length=16, existing_length=8)
    # A page an earlier downgrade parked under the generated root comes back as generated (still
    # archived until the generator writes it again).
    op.execute(
        "UPDATE doc_pages SET source = 'generated' WHERE source = 'repo' AND path LIKE 'generated/%'"
    )
    op.create_table(
        "db_schema_state",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("request_seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("handled_seq", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("commit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("error", sa.String(length=40), nullable=True),
        sa.Column("source_key", sa.String(length=400), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("blob_sha", sa.String(length=64), nullable=True),
        sa.Column("generator_version", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_db_schema_state_one_row"),
        sa.CheckConstraint(
            "outcome IS NULL OR outcome IN ('updated', 'unchanged', 'error')",
            name="ck_db_schema_state_outcome",
        ),
    )


def downgrade() -> None:
    op.drop_table("db_schema_state")
    # The 0022 code knows no generated page: park it as an archived repo page (read-only there,
    # out of the tree) instead of losing it or its history.
    op.execute(
        "UPDATE doc_pages SET source = 'repo', archived_at = COALESCE(archived_at, datetime('now')) "
        "WHERE source = 'generated'"
    )
    _rebuild_doc_pages(_SOURCE_PREV, length=8, existing_length=16)
