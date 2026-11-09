"""roadmap: phases, phase_links, phase_imports, ticket_imports, tickets.phase_id (Phase 5.2)

D-01, D-04, D-05, D-07, and D-17 as amended by the CONTEXT gate log (review WR-01).

- phases: one row per roadmap phase, lead-edited. `num` is the phase number as a string ("5",
  "5.2", "999.4"), unique (uq_phases_num); a first segment of 999 marks a backlog phase (D-03),
  derived, never stored. `title` is «Theme — a, b, c» for a numbered phase (free text for the
  backlog). `status` is TODO, IN_PROGRESS or DONE (ck_phases_status); `closed_at` is set when a
  phase becomes DONE. `success_criteria` and `spec_labels` are JSON lists. `revision` is the
  optimistic-concurrency counter bumped on every write.
- phase_links: the dependency edges, PK (phase_id, depends_on_id): `phase_id` depends on
  `depends_on_id`. "blocks" is the inverse, computed on read, never stored (D-04). Both FKs are
  ON DELETE CASCADE, so deleting a phase drops its edges; a phase never depends on itself
  (ck_phase_links_not_self).
- phase_imports: one row per phase the roadmap importer created or matched, unique by (source,
  source_key) (uq_phase_imports_source_key), where `source_key` is the file's phase number.
  `phase_id` is ON DELETE SET NULL, so a phase the lead deleted is never recreated, and a phase
  the lead renumbered is still found under its new number.
- phases and phase_imports are AUTOINCREMENT (review round 2 IN-01): an id is never reused, so a
  `phase_imports` row can never come to point at an unrelated phase created after a delete.
- ticket_imports: one row per ticket the roadmap importer created, unique by (source, source_key)
  (uq_ticket_imports_source_key), so a re-import is idempotent (D-17). `ticket_id` is ON DELETE
  SET NULL: the provenance row outlives a deleted ticket.
- tickets.phase_id: nullable pointer to the ticket's phase, indexed.

Never use Alembic batch mode on tickets or comments: the table rebuild drops their FTS triggers.
As in 0009, the FK column is added with a raw `ALTER TABLE … ADD COLUMN … REFERENCES`, which
SQLite does in place, so the tickets FTS5 triggers survive. That FK carries no ON DELETE clause
on purpose (D-05 as amended by the CONTEXT gate log, entry a): SQLite reflection does not report
inline REFERENCES options, so a clause here would make `alembic check` drift against the model.
The service refuses to delete a phase that still holds tickets (409 `phase_has_tickets`), and
with `foreign_keys=ON` the default NO ACTION is the database backstop. The new tables are made
with `op.create_table`, whose table-level FOREIGN KEY options do reflect.

Timestamps are DateTime(timezone=True); the models wrap them in UTCDateTime. No app import.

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


def upgrade() -> None:
    op.create_table(
        "phases",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("num", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("area", sa.String(length=20), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False, server_default=""),
        sa.Column("success_criteria", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="TODO"),
        sa.Column("spec_labels", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("schedule", sa.String(length=100), nullable=True),
        sa.Column("optional", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes_md", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.CheckConstraint("status IN ('TODO', 'IN_PROGRESS', 'DONE')", name="ck_phases_status"),
        sa.UniqueConstraint("num", name="uq_phases_num"),
        sqlite_autoincrement=True,
    )
    op.create_table(
        "phase_links",
        sa.Column(
            "phase_id",
            sa.Integer(),
            sa.ForeignKey("phases.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "depends_on_id",
            sa.Integer(),
            sa.ForeignKey("phases.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.CheckConstraint("phase_id <> depends_on_id", name="ck_phase_links_not_self"),
    )
    op.create_index("ix_phase_links_depends_on_id", "phase_links", ["depends_on_id"])
    op.create_table(
        "phase_imports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "phase_id",
            sa.Integer(),
            sa.ForeignKey("phases.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=32), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("source", "source_key", name="uq_phase_imports_source_key"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_phase_imports_phase_id", "phase_imports", ["phase_id"])
    op.create_table(
        "ticket_imports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "ticket_id",
            sa.Integer(),
            sa.ForeignKey("tickets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=600), nullable=False),
        sa.Column("tz_refs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("extra", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.UniqueConstraint("source", "source_key", name="uq_ticket_imports_source_key"),
    )
    op.create_index("ix_ticket_imports_ticket_id", "ticket_imports", ["ticket_id"])
    # In place, no table rebuild: the tickets FTS triggers survive, and no ON DELETE clause
    # (see the docstring).
    op.execute("ALTER TABLE tickets ADD COLUMN phase_id INTEGER REFERENCES phases (id)")
    op.create_index("ix_tickets_phase_id", "tickets", ["phase_id"])


def downgrade() -> None:
    op.drop_index("ix_tickets_phase_id", table_name="tickets")
    # SQLite >= 3.35 drops a plain column in place (no rebuild), so the triggers stay.
    op.drop_column("tickets", "phase_id")
    op.drop_index("ix_ticket_imports_ticket_id", table_name="ticket_imports")
    op.drop_table("ticket_imports")
    op.drop_index("ix_phase_imports_phase_id", table_name="phase_imports")
    op.drop_table("phase_imports")
    op.drop_index("ix_phase_links_depends_on_id", table_name="phase_links")
    op.drop_table("phase_links")
    op.drop_table("phases")
