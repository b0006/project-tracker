"""Team docs: the repo sync and the page reads (Phase 5, D-01..D-04, D-07, D-08, D-19, DOCS-01).

The docs rules shared by REST, MCP, the CLI and the worker. Rules:
- functions only `flush()`; the REST handler, MCP tool, CLI command or worker job owns `commit()`;
- authorization lives here (ADR 0010), because MCP has no router;
- visibility (D-19): `visible_clause(actor)` is THE one visibility filter. Every read query in this
  module and in every later plan (tree, page, versions, comments, search, doc links, linked-from,
  spec progress, MCP) puts it in its WHERE, so a lead-only page is simply not found for a member:
  404 `not_found`, never 403, so its existence does not leak;
- repo pages (`source = 'repo'`) come only from `sync_repo_docs`; the sync never reads or writes a
  team page. It appends a version only when the content changed, and it always rebuilds the
  page's sections;
- `doc_sections` is derived data: `_rebuild_sections` deletes and re-inserts a page's rows from
  `doc_outline.sections` on every save and sync (the FTS triggers follow). Nothing else edits it;
- `doc_page_versions` is append-only (DB triggers); the current body is the version
  `doc_pages.current_version`;
- sections and anchors come only from `core/doc_outline.py` (one algorithm, D-08).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..core import doc_outline
from ..core.errors import NotFoundError, UnprocessableError
from ..models import DocPage, DocPageVersion, DocSection, User
from .authz import Actor, SystemActor, is_lead

TITLE_MAX = 200
NOT_FOUND_DETAIL = "Page not found."


def visible_clause(actor: Actor) -> ColumnElement[bool]:
    """The one visibility filter (D-19): leads and the CLI see every page, everyone else only
    `visibility = 'team'` pages. Put it in the WHERE of every docs read."""
    if isinstance(actor, SystemActor) or is_lead(actor):
        return true()
    return DocPage.visibility == "team"


def _now() -> datetime:
    return datetime.now(UTC)


# ── Repo sync ─────────────────────────────────────────────────────────────────


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    archived: int = 0


@dataclass(frozen=True)
class _RepoContent:
    title: str
    body_md: str
    kind: str
    status: str | None
    superseded_by_path: str | None
    position: int


def _title_from(body_md: str, path: str) -> str:
    h1 = next((h for h in doc_outline.outline(body_md) if h.level == 1), None)
    title = (h1.text.strip() if h1 else "") or path.rsplit("/", 1)[-1]
    return title[:TITLE_MAX]


def _repo_content(file: doc_outline.BundleFile, position: int) -> _RepoContent:
    _front, body = doc_outline.strip_front_matter(file.raw)
    kind = "adr" if doc_outline.is_adr_relpath(file.relpath) else "page"
    return _RepoContent(
        title=_title_from(body, file.path),
        body_md=body,
        kind=kind,
        status=None,
        superseded_by_path=None,
        position=position,
    )


async def _current_version(db: AsyncSession, page: DocPage) -> DocPageVersion | None:
    if page.current_version <= 0:
        return None
    return (
        await db.execute(
            select(DocPageVersion).where(
                DocPageVersion.page_id == page.id,
                DocPageVersion.version == page.current_version,
            )
        )
    ).scalar_one_or_none()


async def _rebuild_sections(db: AsyncSession, page: DocPage, body_md: str) -> None:
    await db.execute(delete(DocSection).where(DocSection.page_id == page.id))
    for row in doc_outline.sections(body_md, title=page.title):
        db.add(
            DocSection(
                page_id=page.id,
                anchor=row.anchor,
                heading=row.heading,
                level=row.level,
                position=row.position,
                text=row.text,
            )
        )
    await db.flush()


async def sync_repo_docs(db: AsyncSession, *, root: Path, source_ref: str) -> SyncResult:
    """Upsert every bundled repo doc under `root` by its fixed path. A new version is appended only
    when (title, body, status, superseded_by) changed; the sections are always rebuilt."""
    result = SyncResult()
    files = doc_outline.read_bundle(root)
    existing = {
        p.path: p
        for p in (await db.execute(select(DocPage).where(DocPage.source == "repo"))).scalars()
    }
    for position, file in enumerate(files):
        content = _repo_content(file, position)
        now = _now()
        page = existing.get(file.path)
        if page is None:
            page = DocPage(
                path=file.path,
                title=content.title,
                source="repo",
                kind=content.kind,
                status=content.status,
                superseded_by_path=content.superseded_by_path,
                visibility="team",
                spec_labels=[],
                position=content.position,
                current_version=0,
                revision=1,
                created_at=now,
                updated_at=now,
            )
            db.add(page)
            await db.flush()
            current = None
            result.created += 1
        else:
            current = await _current_version(db, page)
        changed = current is None or (
            current.title,
            current.body_md,
            current.status,
            current.superseded_by_path,
        ) != (content.title, content.body_md, content.status, content.superseded_by_path)
        if changed:
            db.add(
                DocPageVersion(
                    page_id=page.id,
                    version=page.current_version + 1,
                    title=content.title,
                    body_md=content.body_md,
                    status=content.status,
                    superseded_by_path=content.superseded_by_path,
                    visibility="team",
                    spec_labels=[],
                    author_id=None,
                    source_ref=source_ref[:64],
                    created_at=now,
                )
            )
            if current is not None:
                page.revision += 1
                result.updated += 1
            page.current_version += 1
            page.updated_at = now
            page.updated_by = None
        else:
            result.unchanged += 1
        page.title = content.title
        page.kind = content.kind
        page.status = content.status
        page.superseded_by_path = content.superseded_by_path
        page.position = content.position
        await db.flush()
        await _rebuild_sections(db, page, content.body_md)
    return result


# ── Reads ─────────────────────────────────────────────────────────────────────


@dataclass
class PageView:
    page: DocPage
    title: str
    body_md: str
    sections: list[doc_outline.Heading]
    version: int
    author: User | None
    superseded_by: tuple[str, str] | None = None  # (path, title)
    supersedes: list[tuple[str, str]] = field(default_factory=list)


def check_path(path: str) -> None:
    if not doc_outline.is_valid_path(path):
        raise UnprocessableError(
            "invalid_doc_path",
            "A doc path is 1 to 4 lowercase segments of a-z, 0-9 and '-', joined by '/'.",
        )


async def _visible_page(db: AsyncSession, actor: Actor, path: str) -> DocPage:
    page = (
        await db.execute(select(DocPage).where(DocPage.path == path, visible_clause(actor)))
    ).scalar_one_or_none()
    if page is None:
        # Missing and hidden look the same (D-19).
        raise NotFoundError("not_found", NOT_FOUND_DETAIL)
    return page


async def get_page(db: AsyncSession, *, actor: Actor, path: str) -> PageView:
    check_path(path)
    page = await _visible_page(db, actor, path)
    version = await _current_version(db, page)
    title = version.title if version else page.title
    body = version.body_md if version else ""
    author = None
    if version is not None and version.author_id is not None:
        author = await db.get(User, version.author_id)
    return PageView(
        page=page,
        title=title,
        body_md=body,
        sections=[h for h in doc_outline.outline(body) if h.level <= 4],
        version=page.current_version,
        author=author,
    )


async def list_tree(db: AsyncSession, *, actor: Actor) -> list[DocPage]:
    """Every non-archived page the actor may see, ordered by path."""
    rows = await db.execute(
        select(DocPage)
        .where(DocPage.archived_at.is_(None), visible_clause(actor))
        .order_by(DocPage.path)
    )
    return list(rows.scalars())
