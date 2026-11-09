"""tz coverage: tz_items, ticket_tz_links, tz_link_imports (Phase 5.3)

D-01, D-03, D-04 and D-20.

- tz_items: one row per item of the product ТЗ. `code` is `TZ-<SECTION>-<nn>`, stored upper-case
  and unique (uq_tz_items_code); it is parsed only by `core/tz_codes.normalise_code`. `section`
  is the code's middle segment, `text` the original Russian text (never rewritten), `optional`
  marks an optional item (`required` in every answer is `not optional`), `spec_line` the item's
  line in the spec file (NULL when unknown). `status` is NOT_STARTED, IN_PROGRESS, DONE or
  DROPPED (ck_tz_items_status, default NOT_STARTED), set only by a lead; `status_set_by` /
  `status_set_at` record the last change. The suggestion from linked tickets is computed on read,
  never stored.
- ticket_tz_links: which tickets implement which items, PK (ticket_id, tz_item_id), indexed on
  `tz_item_id` (ix_ticket_tz_links_tz_item_id). Both FKs are ON DELETE CASCADE, so deleting a
  ticket or an item drops its links; `created_by` is the user who added the link (NULL allowed).
- tz_link_imports: every link the ТЗ importer ever made, PK (ticket_import_id, tz_item_id), both
  FKs ON DELETE CASCADE, so a re-import never puts back a link someone removed (D-04).

`tickets` is not altered: the link table carries the relation, so the tickets FTS5 triggers are
never at risk, and there is no batch mode anywhere. The tables are made with `op.create_table`,
whose table-level FOREIGN KEY options do reflect, so the models carry the same `ondelete` and
`alembic check` stays clean (as in 0016). `tz_items` is AUTOINCREMENT, so an item id is never
reused under a provenance row.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-09

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tz_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("section", sa.String(length=32), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("optional", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("spec_line", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="NOT_STARTED"),
        sa.Column("status_set_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("status_set_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'DONE', 'DROPPED')",
            name="ck_tz_items_status",
        ),
        sa.UniqueConstraint("code", name="uq_tz_items_code"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "ticket_tz_links",
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tz_item_id",
            sa.Integer(),
            sa.ForeignKey("tz_items.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_ticket_tz_links_tz_item_id", "ticket_tz_links", ["tz_item_id"])
    op.create_table(
        "tz_link_imports",
        sa.Column(
            "ticket_import_id",
            sa.Integer(),
            sa.ForeignKey("ticket_imports.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tz_item_id",
            sa.Integer(),
            sa.ForeignKey("tz_items.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("tz_link_imports")
    op.drop_index("ix_ticket_tz_links_tz_item_id", table_name="ticket_tz_links")
    op.drop_table("ticket_tz_links")
    op.drop_table("tz_items")
