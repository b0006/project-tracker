"""Team docs (Phase 5, D-01, D-04, D-19): pages, their append-only versions, derived sections and
comments.

`doc_pages` holds three sources: repo pages (`source = 'repo'`, synced read-only from the bundled
repo docs), team pages (`source = 'team'`, lead-edited) and generated pages (`source =
'generated'`, Phase 11, migration 0023: written only by `docs_service.write_generated_page` from
the product's schema.prisma, read-only everywhere else). `visibility` is 'team' or 'lead' (D-19);
a repo or generated page is always 'team' (`ck_doc_pages_repo_visibility`). `doc_page_versions`
is insert-only: migration 0013 (and `tests/conftest.py`) install BEFORE UPDATE / BEFORE DELETE
triggers that abort any change, so history can never be rewritten or removed, whatever the code
does. `doc_sections` is derived data, rebuilt by the service on every save or sync and indexed by
the `doc_sections_fts` (unstemmed) and `doc_sections_stem_fts` (porter) FTS5 tables (never edited
by hand). Only `services/docs_service.py` writes these tables.

Every timestamp is `UTCDateTime`. The constraint and index names match migrations 0013 and 0023
exactly, so `alembic check` stays clean. No relationships and no `ondelete`: pages and users are
never deleted.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class DocPage(Base):
    __tablename__ = "doc_pages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(
        String(8), nullable=False, default="page", server_default="page"
    )
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    superseded_by_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(8), nullable=False, default="team", server_default="team"
    )
    spec_labels: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    current_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint("path", name="uq_doc_pages_path"),
        CheckConstraint("source IN ('repo', 'team', 'generated')", name="ck_doc_pages_source"),
        CheckConstraint("kind IN ('page', 'adr')", name="ck_doc_pages_kind"),
        CheckConstraint(
            "status IS NULL OR status IN ('proposed', 'accepted', 'superseded')",
            name="ck_doc_pages_status",
        ),
        CheckConstraint("visibility IN ('team', 'lead')", name="ck_doc_pages_visibility"),
        # A repo or generated page is always visible to the whole team (D-19, Phase 11).
        CheckConstraint(
            "source = 'team' OR visibility = 'team'", name="ck_doc_pages_repo_visibility"
        ),
    )


class DocPageVersion(Base):
    """Append-only (DB triggers): a restore is a new version, history is never rewritten."""

    __tablename__ = "doc_page_versions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("doc_pages.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body_md: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    superseded_by_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(8), nullable=False, default="team", server_default="team"
    )
    spec_labels: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # NULL = the repo sync (shown as "Repo") or the schema generator (shown as "Generator"); never
    # the github system user (D-07).
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # The bundle key of the sync that wrote a repo version, or the commit sha of a generated one.
    source_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("page_id", "version", name="uq_doc_page_versions_page_version"),
    )


class DocSection(Base):
    """Derived from the current version by `doc_outline.sections`; rebuilt on every save/sync."""

    __tablename__ = "doc_sections"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("doc_pages.id"), nullable=False)
    anchor: Mapped[str] = mapped_column(String(300), nullable=False)
    heading: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (Index("ix_doc_sections_page_id", "page_id"),)


class DocComment(Base):
    __tablename__ = "doc_comments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("doc_pages.id"), nullable=False)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    body_md: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # True when the page was lead-only at the time of writing: the comment stays hidden from
    # members after the page becomes `team` (D-19, R2 WR-05), like the lead-only versions.
    lead_only: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    __table_args__ = (Index("ix_doc_comments_page_id", "page_id"),)
