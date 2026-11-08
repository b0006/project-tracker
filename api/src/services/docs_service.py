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
- sections and anchors come only from `core/doc_outline.py` (one algorithm, D-08);
- repo ADRs carry the status parsed from their front matter (D-03, D-14): an unknown status fails
  the whole sync before any write; links between repo docs are rewritten on read, never stored;
- the sync fails closed (05-02, Pitfall 5): a missing fixed file, or no ADR file at all while
  repo ADR pages exist, raises `DocsBundleError` before any write, so a wrong `DOCS_SOURCE_DIR`
  or a partial bundle never archives the docs. A repo page whose file vanished is archived; its
  return unarchives it;
- `bundle_key(root)` is the worker's `docs_sync` period: a hash of the bundle files plus
  `OUTLINE_VERSION`, memoized per process on the files' (size, mtime) so the 5 s tick does not
  rehash them;
- search (D-10) runs FTS5 over `doc_sections_fts` with the ticket search's `fts_escape`, plus a
  prefix `*` on every term of 3+ characters (gate decision A4: Russian inflections match). The
  MATCH, `archived_at IS NULL` and `visible_clause(actor)` sit in one query, so a hidden or
  archived section never reaches ranking or snippets. Snippets mark matches with U+0002/U+0003,
  which section text never contains (C0 controls are stripped when sections are built).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import column, delete, func, literal_column, select, table, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..core import doc_outline
from ..core.errors import ConflictError, NotFoundError, UnprocessableError
from ..models import DocPage, DocPageVersion, DocSection, User
from . import search_service
from .authz import Actor, SystemActor, is_lead, require_lead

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


class DocsBundleError(RuntimeError):
    """The bundle under the docs root is incomplete; the sync refuses it before any write."""


_BUNDLE_KEY_LEN = 12
# One entry: (root, signature) -> key. The signature is cheap (stat only), the key is a full hash.
_bundle_key_memo: dict[Path, tuple[tuple, str]] = {}


def _bundle_signature(root: Path) -> tuple:
    entries: list[tuple[str, int, int]] = []
    candidates = [
        *doc_outline.FIXED_BUNDLE,
        *(f"{doc_outline.ADR_DIR}/{p.name}" for p in root.glob(doc_outline.ADR_GLOB)),
    ]
    for relpath in sorted(set(candidates)):
        try:
            st = (root / relpath).stat()
        except OSError:
            continue
        entries.append((relpath, st.st_size, st.st_mtime_ns))
    return (tuple(entries), doc_outline.OUTLINE_VERSION)


def bundle_key(root: Path) -> str:
    """The first 12 hex of sha256 over every bundle file (sorted by relpath: `relpath \\0 bytes
    \\0`) and `outline:<OUTLINE_VERSION>`. A code-only outline change bumps the version, so the
    key (and with it the worker's `docs_sync` period) changes too (Pitfall 6)."""
    root = root.resolve()
    signature = _bundle_signature(root)
    memo = _bundle_key_memo.get(root)
    if memo is not None and memo[0] == signature:
        return memo[1]
    digest = hashlib.sha256()
    for file in sorted(doc_outline.read_bundle(root), key=lambda f: f.relpath):
        digest.update(file.relpath.encode("utf-8") + b"\0")
        digest.update(file.raw.encode("utf-8") + b"\0")
    digest.update(f"outline:{doc_outline.OUTLINE_VERSION}".encode())
    key = digest.hexdigest()[:_BUNDLE_KEY_LEN]
    _bundle_key_memo[root] = (signature, key)
    return key


def clear_bundle_key_memo() -> None:
    _bundle_key_memo.clear()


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


def _repo_content(file: doc_outline.BundleFile, adr_paths: dict[str, str]) -> _RepoContent:
    front, body = doc_outline.strip_front_matter(file.raw)
    position = doc_outline.repo_position(file.relpath)
    if not doc_outline.is_adr_relpath(file.relpath):
        return _RepoContent(_title_from(body, file.path), body, "page", None, None, position)
    meta = doc_outline.adr_meta(file.relpath, front)
    superseded_by = adr_paths.get(meta.superseded_by_number or "")
    return _RepoContent(meta.title[:TITLE_MAX], body, "adr", meta.status, superseded_by, position)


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
    when (title, body, status, superseded_by) changed; the sections are always rebuilt. A repo
    page whose file is gone is archived (`archived`), one whose file is back is unarchived.
    Raises `DocsBundleError` before any write when a fixed file is missing or the ADR set is
    empty while repo ADR pages exist. Only flushes; the caller commits."""
    result = SyncResult()
    files = doc_outline.read_bundle(root)
    present = {f.relpath for f in files}
    missing = [relpath for relpath in doc_outline.FIXED_BUNDLE if relpath not in present]
    if missing:
        raise DocsBundleError(
            f"the docs bundle under {root} is missing {', '.join(missing)}; nothing was changed"
        )
    # "superseded by NNNN" names the ADR whose filename starts with NNNN- (D-03). Parse every file
    # before the first write, so a bad ADR status fails the sync with nothing changed.
    adr_paths = {
        f.relpath.rpartition("/")[2][:4]: f.path
        for f in files
        if doc_outline.is_adr_relpath(f.relpath)
    }
    contents = [_repo_content(f, adr_paths) for f in files]
    # Only repo rows are ever selected, so a team page is never read or written here.
    existing = {
        p.path: p
        for p in (await db.execute(select(DocPage).where(DocPage.source == "repo"))).scalars()
    }
    has_adr_files = any(doc_outline.is_adr_relpath(f.relpath) for f in files)
    if not has_adr_files and any(p.kind == "adr" for p in existing.values()):
        # An empty ADR set next to existing ADR pages is a wrong root, never "every ADR deleted".
        raise DocsBundleError(
            f"the docs bundle under {root} has no ADR file ({doc_outline.ADR_GLOB}) "
            "but the tracker has repo ADR pages; nothing was changed"
        )
    for file, content in zip(files, contents, strict=True):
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
        elif page.archived_at is not None:
            result.updated += 1
        else:
            result.unchanged += 1
        if page.archived_at is not None:
            # The file is back: the page returns (one revision bump with any content change).
            page.archived_at = None
            if not changed:
                page.revision += 1
                page.updated_at = now
        page.title = content.title
        page.kind = content.kind
        page.status = content.status
        page.superseded_by_path = content.superseded_by_path
        page.position = content.position
        await db.flush()
        await _rebuild_sections(db, page, content.body_md)
    in_bundle = {f.path for f in files}
    for path, page in sorted(existing.items()):
        if path in in_bundle or page.archived_at is not None:
            continue
        now = _now()
        page.archived_at = now
        page.revision += 1
        page.updated_at = now
        page.updated_by = None
        result.archived += 1
    await db.flush()
    return result


async def rebuild_team_sections(db: AsyncSession) -> int:
    """Rebuild the derived sections of every team page from its current version (the CLI runs
    this after an outline-code change, Pitfall 6). Versions are never touched. Returns the
    number of pages rebuilt."""
    pages = (await db.execute(select(DocPage).where(DocPage.source == "team"))).scalars().all()
    for page in pages:
        version = await _current_version(db, page)
        await _rebuild_sections(db, page, version.body_md if version else "")
    return len(pages)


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


async def _supersede_links(
    db: AsyncSession, actor: Actor, page: DocPage
) -> tuple[tuple[str, str] | None, list[tuple[str, str]]]:
    """(superseded_by, supersedes) as (path, title) pairs, both through `visible_clause`."""
    superseded_by = None
    if page.superseded_by_path:
        target = (
            await db.execute(
                select(DocPage.path, DocPage.title).where(
                    DocPage.path == page.superseded_by_path, visible_clause(actor)
                )
            )
        ).first()
        if target is not None:
            superseded_by = (target.path, target.title)
    rows = await db.execute(
        select(DocPage.path, DocPage.title)
        .where(
            DocPage.superseded_by_path == page.path,
            DocPage.archived_at.is_(None),
            visible_clause(actor),
        )
        .order_by(DocPage.path)
    )
    return superseded_by, [(r.path, r.title) for r in rows]


async def get_page(db: AsyncSession, *, actor: Actor, path: str) -> PageView:
    check_path(path)
    page = await _visible_page(db, actor, path)
    version = await _current_version(db, page)
    title = version.title if version else page.title
    body = version.body_md if version else ""
    author = None
    if version is not None and version.author_id is not None:
        author = await db.get(User, version.author_id)
    sections = [h for h in doc_outline.outline(body) if h.level <= 4]
    relpath = doc_outline.repo_relpath(page.path) if page.source == "repo" else None
    if relpath is not None:
        # Links between repo docs resolve to doc pages on read; the version keeps the raw source
        # (Pitfall 7). Link text never changes a heading, so the outline above stays valid.
        body = doc_outline.rewrite_links(relpath, body, base="")
    superseded_by, supersedes = await _supersede_links(db, actor, page)
    return PageView(
        page=page,
        title=title,
        body_md=body,
        sections=sections,
        version=page.current_version,
        author=author,
        superseded_by=superseded_by,
        supersedes=supersedes,
    )


async def list_tree(db: AsyncSession, *, actor: Actor) -> list[DocPage]:
    """Every non-archived page the actor may see, ordered by path."""
    rows = await db.execute(
        select(DocPage)
        .where(DocPage.archived_at.is_(None), visible_clause(actor))
        .order_by(DocPage.path)
    )
    return list(rows.scalars())


# ── Writes (team pages, D-01, D-05, D-07, D-14, D-19) ─────────────────────────

DOC_BODY_MAX = 200_000


@dataclass(frozen=True)
class ValidatedFields:
    """Every versioned field of a team page, checked and normalized by `validate_fields`."""

    title: str
    body_md: str
    status: str | None
    superseded_by_path: str | None
    spec_labels: list[str]
    visibility: str
    change_note: str | None


def _actor_id(actor: Actor) -> int | None:
    # The CLI operator (SYSTEM) has no user row; its versions read as authorless.
    return None if isinstance(actor, SystemActor) else actor.id


def check_team_path(path: str) -> None:
    """A team page path: the D-03 path rule, and never under a repo root (a team page can never
    impersonate a repo page). `project/`, `lead/`, `product/` and every other root are open."""
    check_path(path)
    if path.split("/", 1)[0] in doc_outline.REPO_ROOTS:
        raise UnprocessableError(
            "invalid_doc_path",
            f"The roots {', '.join(r + '/' for r in doc_outline.REPO_ROOTS)} hold the repo docs; "
            "pick another root, such as product/.",
        )


async def validate_fields(
    db: AsyncSession,
    *,
    kind: str,
    page_path: str,
    title: str,
    body_md: str,
    status: str | None,
    superseded_by: str | None,
    spec_labels: list[str],
    visibility: str,
    change_note: str | None,
) -> ValidatedFields:
    """The rules every team-page write shares (REST create/save and MCP `save_doc`)."""
    title = title.strip()
    if not 1 <= len(title) <= TITLE_MAX:
        raise UnprocessableError(
            "invalid_doc_title", f"A page title is 1 to {TITLE_MAX} characters."
        )
    if len(body_md) > DOC_BODY_MAX:
        raise UnprocessableError(
            "doc_too_long", f"A page body is at most {DOC_BODY_MAX:,} characters."
        )
    return ValidatedFields(
        title=title,
        body_md=body_md,
        status=status,
        superseded_by_path=superseded_by,
        spec_labels=list(spec_labels),
        visibility=visibility,
        change_note=change_note,
    )


def _add_version(
    db: AsyncSession, *, page: DocPage, version: int, fields: ValidatedFields, actor: Actor
) -> None:
    db.add(
        DocPageVersion(
            page_id=page.id,
            version=version,
            title=fields.title,
            body_md=fields.body_md,
            status=fields.status,
            superseded_by_path=fields.superseded_by_path,
            visibility=fields.visibility,
            spec_labels=list(fields.spec_labels),
            author_id=_actor_id(actor),
            source_ref=None,
            change_note=fields.change_note,
            created_at=_now(),
        )
    )


async def create_page(
    db: AsyncSession,
    *,
    actor: Actor,
    path: str,
    title: str,
    body_md: str,
    status: str | None = None,
    superseded_by: str | None = None,
    spec_labels: list[str] | None = None,
    visibility: str = "team",
    change_note: str | None = None,
) -> DocPage:
    """A lead creates a team page with version 1. Giving a status makes it an ADR (the kind is
    fixed at creation). 409 `doc_path_taken` when any page (any visibility, archived or not)
    holds the path. Only flushes."""
    require_lead(actor)
    check_team_path(path)
    taken = (await db.execute(select(DocPage.id).where(DocPage.path == path))).first()
    if taken is not None:
        raise ConflictError("doc_path_taken", "A page already has this path.")
    kind = "adr" if status else "page"
    fields = await validate_fields(
        db,
        kind=kind,
        page_path=path,
        title=title,
        body_md=body_md,
        status=status,
        superseded_by=superseded_by,
        spec_labels=spec_labels or [],
        visibility=visibility,
        change_note=change_note,
    )
    now = _now()
    page = DocPage(
        path=path,
        title=fields.title,
        source="team",
        kind=kind,
        status=fields.status,
        superseded_by_path=fields.superseded_by_path,
        visibility=fields.visibility,
        spec_labels=list(fields.spec_labels),
        position=0,
        current_version=1,
        revision=1,
        created_at=now,
        updated_at=now,
        created_by=_actor_id(actor),
        updated_by=_actor_id(actor),
    )
    db.add(page)
    await db.flush()
    _add_version(db, page=page, version=1, fields=fields, actor=actor)
    await db.flush()
    await _rebuild_sections(db, page, fields.body_md)
    return page


# ── Search ────────────────────────────────────────────────────────────────────

SEARCH_MIN_CHARS = 2
_PREFIX_MIN_CHARS = 3
SNIPPET_START = "\x02"
SNIPPET_END = "\x03"

# The FTS5 table is not an ORM model (alembic ignores it); a lightweight Core table for the join,
# and its bare name for MATCH and the auxiliary functions, which take the table itself.
_SECTIONS_FTS = table("doc_sections_fts", column("rowid"))
_FTS = literal_column("doc_sections_fts")


@dataclass
class DocHit:
    path: str
    page_title: str
    anchor: str  # "" = the top of the page (text before the first heading)
    heading: str
    snippet: str  # matches between SNIPPET_START and SNIPPET_END
    visibility: str


def _match_expression(q: str) -> str:
    """`fts_escape` (every term quoted, quotes removed inside) plus a trailing `*` on each term of
    3+ characters. Terms without a letter or digit tokenize to nothing, so they are dropped; the
    result is always a valid FTS5 expression or ""."""
    terms = []
    for quoted in search_service.fts_escape(q).split(" "):
        inner = quoted[1:-1]
        if not any(ch.isalnum() for ch in inner):
            continue
        terms.append(f"{quoted}*" if len(inner) >= _PREFIX_MIN_CHARS else quoted)
    return " ".join(terms)


async def search_docs(db: AsyncSession, *, actor: Actor, q: str, limit: int) -> list[DocHit]:
    """Up to `limit` section hits, best first (bm25, heading weight 5, text 1), from pages the
    actor may see and that are not archived. A query under 2 characters finds nothing."""
    q = q.strip()
    if len(q) < SEARCH_MIN_CHARS:
        return []
    match = _match_expression(q)
    if not match:
        return []
    rows = await db.execute(
        select(
            DocPage.path,
            DocPage.title,
            DocSection.anchor,
            DocSection.heading,
            DocPage.visibility,
            func.snippet(_FTS, -1, func.char(2), func.char(3), "…", 12).label("snippet"),
        )
        .select_from(_SECTIONS_FTS)
        .join(DocSection, DocSection.id == _SECTIONS_FTS.c.rowid)
        .join(DocPage, DocPage.id == DocSection.page_id)
        .where(
            _FTS.op("MATCH")(match),
            DocPage.archived_at.is_(None),
            visible_clause(actor),
        )
        .order_by(func.bm25(_FTS, 5.0, 1.0), DocPage.path, DocSection.position)
        .limit(limit)
    )
    return [
        DocHit(
            path=r.path,
            page_title=r.title,
            anchor=r.anchor,
            heading=r.heading,
            snippet=r.snippet or "",
            visibility=r.visibility,
        )
        for r in rows
    ]
