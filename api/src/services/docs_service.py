"""Team docs: the repo sync and the page reads (Phase 5, D-01..D-04, D-07, D-08, D-19, DOCS-01).

The docs rules shared by REST, MCP, the CLI and the worker. Rules:
- functions only `flush()`; the REST handler, MCP tool, CLI command or worker job owns `commit()`;
- authorization lives here (ADR 0010), because MCP has no router;
- visibility (D-19): `visible_clause(actor)` is THE one visibility filter. Every read query in this
  module and in every later plan (tree, page, versions, comments, search, doc links, linked-from,
  spec progress, MCP) puts it in its WHERE, so a lead-only page is simply not found for a member:
  404 `not_found`, never 403, so its existence does not leak;
- repo pages (`source = 'repo'`) come only from `sync_repo_docs`; the sync never reads or writes a
  team or generated page. It appends a version only when the content changed, and it always
  rebuilds the page's sections;
- generated pages (`source = 'generated'`, Phase 11, D-04, D-11, D-12) come only from
  `write_generated_page`, called by the worker's schema refresh and the dev CLI; they live under
  the reserved root `generated/` (the database schema page is `generated/db-schema`), are always
  team-visible, authorless (shown as "Generator") with the commit sha in `source_ref`, and every
  other write path refuses them (409 `doc_read_only`, `GENERATED_READ_ONLY_DETAIL`). They are
  read, searched, commented on and versioned like any other page;
- only team pages are writable through the page writes (`_check_writable`): a repo or generated
  page is 409 `doc_read_only`, after `require_lead` (403 first) and the lookup;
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
- search (D-10) runs FTS5 over two indexes with the ticket search's `fts_escape`: the unstemmed
  `doc_sections_fts` with a prefix `*` on every term of 3+ characters (gate decision A4: Russian
  inflections and partly typed words match) and the porter `doc_sections_stem_fts` with whole
  words (English inflections, R2 WR-02); a term matches in either. The MATCHes,
  `archived_at IS NULL` and `visible_clause(actor)` sit in one query, so a hidden or archived
  section never reaches ranking or snippets. Snippets mark matches with U+0002/U+0003,
  which section text never contains (C0 controls are stripped when sections are built).
- ticket doc links (D-09) are resolved on read, never stored: `resolve_doc_links` scans the
  description, then the comments oldest first, for `/docs/<path>#<anchor>` (relative, or absolute
  on `settings.PUBLIC_UI_URL` or a former origin in `PUBLIC_UI_FORMER_URLS`), and resolves at most `DOC_LINK_LIMIT` of them in two queries
  with `visible_clause(actor)`, so a member sees a lead-only target exactly like a missing one.
  Archived pages still resolve (their URL works). "Linked from" (`list_backlinks`) is the reverse:
  a bounded LIKE finds candidate tickets, and the same regex confirms each one links exactly this
  path, so `/docs/product/login` never matches `/docs/product/login-flow`;
- conventions (D-13): `CONVENTION_TOPICS` maps a topic (and `CONVENTION_ALIASES`) to ordered
  `conventions/` sections, never tracker ADRs; `get_conventions` returns their spans, and an
  unknown topic falls back to `search_docs` (so to `visible_clause`) for suggestions;
- comments (D-06, D-07): any active user except the github system user comments on any page they
  can see (repo or team, archived too); authors edit their own, authors or a lead delete (soft:
  `deleted_at`). A comment on a page hidden from the actor is 404 like the page. Doc comments
  never call `log_event` and never write a `Notification` (D-06: no notifications for docs).
"""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from sqlalchemy import (
    case,
    column,
    delete,
    func,
    literal_column,
    or_,
    select,
    table,
    true,
    union,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from ..core import doc_outline
from ..core.config import settings
from ..core.errors import ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from ..models import Comment, DocComment, DocPage, DocPageVersion, DocSection, Ticket, User
from ..schemas.comment import COMMENT_MAX_CHARS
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
    """The bundle under the docs root is incomplete, unreadable or has a bad ADR front matter; the
    sync refuses it before any write."""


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
    try:
        for file in sorted(doc_outline.read_bundle(root), key=lambda f: f.relpath):
            digest.update(file.relpath.encode("utf-8") + b"\0")
            digest.update(file.raw.encode("utf-8") + b"\0")
    except (OSError, UnicodeDecodeError):
        # IN-01: an unreadable or non-UTF-8 file must not make the worker's due check raise on
        # every tick (no claim, no attempt cap, no `failed` row). It gets its own period, keyed
        # on the files' stat signature, so the run happens once, fails in `sync_repo_docs` with
        # the reason and is recorded like any broken bundle; a fixed file changes the key.
        key = f"unreadable-{hashlib.sha256(repr(signature).encode()).hexdigest()[:_BUNDLE_KEY_LEN]}"
        _bundle_key_memo[root] = (signature, key)
        return key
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
    if meta.superseded_by_number and superseded_by is None:
        # IN-07: a dangling "superseded by NNNN" would store `superseded` with no link.
        raise DocsBundleError(
            f"{file.relpath}: superseded by {meta.superseded_by_number}, but no ADR has that "
            "number; nothing was changed"
        )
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
    try:
        files = doc_outline.read_bundle(root)
    except (OSError, UnicodeDecodeError) as e:
        # IN-06: one error type for every broken bundle, so the CLI and the worker report it.
        raise DocsBundleError(
            f"the docs bundle under {root} cannot be read ({e}); nothing was changed"
        ) from e
    present = {f.relpath for f in files}
    missing = [relpath for relpath in doc_outline.FIXED_BUNDLE if relpath not in present]
    if missing:
        raise DocsBundleError(
            f"the docs bundle under {root} is missing {', '.join(missing)}; nothing was changed"
        )
    # "superseded by NNNN" names the ADR whose filename starts with NNNN- (D-03). Parse every file
    # before the first write, so a bad ADR status fails the sync with nothing changed.
    adr_paths: dict[str, str] = {}
    for f in files:
        if not doc_outline.is_adr_relpath(f.relpath):
            continue
        number = f.relpath.rpartition("/")[2][:4]
        if number in adr_paths:
            # IN-07: two ADRs with one number (parallel PRs) would make "superseded by NNNN" point
            # at whichever came last.
            raise DocsBundleError(
                f"two ADR files share the number {number} ({adr_paths[number]}, {f.path}); "
                "nothing was changed"
            )
        adr_paths[number] = f.path
    try:
        contents = [_repo_content(f, adr_paths) for f in files]
    except ValueError as e:  # `adr_meta`: an unknown ADR status or a missing title (IN-06)
        raise DocsBundleError(f"{e}; nothing was changed") from e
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


# ── Generated pages (Phase 11, D-04, D-11, D-12) ──────────────────────────────

GENERATED_SOURCE = "generated"
GENERATED_READ_ONLY_DETAIL = (
    "This page is generated from the product's database schema. Change the schema in its "
    "repository; the tracker refreshes this page."
)
GENERATED_BODY_MAX = 1_000_000  # characters; the source file is already capped at 512 KB


async def write_generated_page(
    db: AsyncSession,
    *,
    path: str,
    title: str,
    body_md: str,
    source_ref: str | None,
    now: datetime,
) -> Literal["created", "updated", "unchanged"]:
    """The one writer of generated pages (the worker's schema refresh and the dev CLI call it).

    Creates the page (source `generated`, visibility `team`, kind `page`, no author, version 1
    with `source_ref`, e.g. the commit sha, or None for the dev CLI's local file) or appends a version only when the title or the body
    changed; an archived generated page is unarchived (one revision bump). The sections are
    rebuilt through `_rebuild_sections` on every write; an equal title and body write nothing
    (`unchanged`). A path outside `generated/` is a programming error (ValueError); a team or repo
    page at the path is 409 `doc_path_taken` (never overwritten); a body over
    `GENERATED_BODY_MAX` is 422 `doc_too_long`. Only flushes."""
    if (
        not doc_outline.is_valid_path(path)
        or path.split("/", 1)[0] != doc_outline.GENERATED_ROOT
        or "/" not in path
    ):
        raise ValueError(f"a generated page lives under {doc_outline.GENERATED_ROOT}/: {path!r}")
    if len(body_md) > GENERATED_BODY_MAX:
        raise UnprocessableError(
            "doc_too_long", f"A generated page body is at most {GENERATED_BODY_MAX:,} characters."
        )
    title = title[:TITLE_MAX]
    source_ref = source_ref[:64] if source_ref else None
    page = (await db.execute(select(DocPage).where(DocPage.path == path))).scalar_one_or_none()
    if page is not None and page.source != GENERATED_SOURCE:
        raise ConflictError("doc_path_taken", "A page already has this path.")
    if page is None:
        page = DocPage(
            path=path,
            title=title,
            source=GENERATED_SOURCE,
            kind="page",
            status=None,
            superseded_by_path=None,
            visibility="team",
            spec_labels=[],
            position=0,
            current_version=0,
            revision=1,
            created_at=now,
            updated_at=now,
            created_by=None,
            updated_by=None,
        )
        db.add(page)
        await db.flush()
        changed = True
        outcome: Literal["created", "updated", "unchanged"] = "created"
    else:
        # A generated page is inserted together with its version 1 and versions are append-only
        # (0013's triggers), so an existing one always has its current version.
        current = await _current_version(db, page)
        assert current is not None
        changed = (current.title, current.body_md) != (title, body_md)
        outcome = "updated" if changed else "unchanged"
    if changed:
        db.add(
            DocPageVersion(
                page_id=page.id,
                version=page.current_version + 1,
                title=title,
                body_md=body_md,
                status=None,
                superseded_by_path=None,
                visibility="team",
                spec_labels=[],
                author_id=None,
                source_ref=source_ref,
                change_note=None,
                created_at=now,
            )
        )
        page.current_version += 1
        if outcome == "updated":
            page.revision += 1
        page.title = title
        page.updated_at = now
        page.updated_by = None
    if page.archived_at is not None:
        # Back from an archive (a downgrade parks the page archived): one revision bump.
        page.archived_at = None
        if not changed:
            page.revision += 1
            page.updated_at = now
        outcome = "updated" if outcome == "unchanged" else outcome
    if outcome == "unchanged":
        return outcome
    await db.flush()
    await _rebuild_sections(db, page, body_md)
    return outcome


async def rebuild_team_sections(db: AsyncSession) -> int:
    """Rebuild the derived sections of every team and generated page from its current version
    (the docs_sync job and the docs-sync CLI run this, so an outline-code change re-derives their
    anchors, Pitfall 6; repo pages are rebuilt by the sync itself). Versions are never touched.
    Returns the number of pages rebuilt."""
    pages = (
        (await db.execute(select(DocPage).where(DocPage.source.in_(("team", GENERATED_SOURCE)))))
        .scalars()
        .all()
    )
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


async def get_page(db: AsyncSession, *, actor: Actor, path: str, link_base: str = "") -> PageView:
    """The current version of a page the actor may see (archived pages included). Repo bodies get
    their links between repo docs rewritten to `{link_base}/docs/...`: `""` (relative) for REST,
    `settings.PUBLIC_UI_URL` for MCP, whose clients have no page to resolve a relative link."""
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
        body = doc_outline.rewrite_links(relpath, body, base=link_base)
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

DOC_BODY_MAX = 200_000  # characters (gate decision "Size cap")
ADR_STATUSES = ("proposed", "accepted", "superseded")
SPEC_LABEL_RE = re.compile(r"^spec:[a-z0-9-]+$")
MAX_SPEC_LABELS = 10
VISIBILITIES = ("team", "lead")
CHANGE_NOTE_MAX = 200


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


def _reserved_roots_text() -> str:
    roots = [r + "/" for r in doc_outline.RESERVED_ROOTS]
    return f"{', '.join(roots[:-1])} and {roots[-1]}"


def check_team_path(path: str) -> None:
    """A team page path: the D-03 path rule, and never under a reserved root (a team page can
    never impersonate a repo or generated page, D-12). `project/`, `lead/`, `product/` and every
    other root are open."""
    check_path(path)
    if path.split("/", 1)[0] in doc_outline.RESERVED_ROOTS:
        raise UnprocessableError(
            "invalid_doc_path",
            f"The roots {_reserved_roots_text()} are reserved for repo and generated docs; "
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
    """The rules every team-page write shares (REST create/save and MCP `save_doc`, D-14):
    title 1-200 characters after trimming (`invalid_doc_title`); body at most `DOC_BODY_MAX`
    (`doc_too_long`); an ADR needs a status in `ADR_STATUSES`, a plain page has none, and
    `superseded` needs `superseded_by` = the path of another existing ADR page, repo or team
    (`invalid_doc_status`; it is dropped for any other status); spec labels match `SPEC_LABEL_RE`,
    deduplicated in order, at most `MAX_SPEC_LABELS` (`invalid_spec_labels`); visibility in
    `VISIBILITIES` (`invalid_doc_visibility`); a change note at most 200 characters after trimming,
    blank = none (`invalid_change_note`)."""
    title = title.strip()
    if not 1 <= len(title) <= TITLE_MAX:
        raise UnprocessableError(
            "invalid_doc_title", f"A page title is 1 to {TITLE_MAX} characters."
        )
    if len(body_md) > DOC_BODY_MAX:
        raise UnprocessableError(
            "doc_too_long", f"A page body is at most {DOC_BODY_MAX:,} characters."
        )
    status_error = UnprocessableError(
        "invalid_doc_status",
        "ADRs need a status: proposed, accepted or superseded. A superseded ADR needs the ADR "
        "that replaces it.",
    )
    if kind == "adr":
        if status not in ADR_STATUSES:
            raise status_error
    elif status is not None:
        raise UnprocessableError(
            "invalid_doc_status", "Only an ADR has a status; a plain page has none."
        )
    if status == "superseded":
        if (
            not superseded_by
            or superseded_by == page_path
            or not doc_outline.is_valid_path(superseded_by)
        ):
            raise status_error
        target = (
            await db.execute(select(DocPage.kind).where(DocPage.path == superseded_by))
        ).scalar_one_or_none()
        if target != "adr":
            raise UnprocessableError(
                "invalid_doc_status",
                # The path is not echoed: errors reach MCP clients outside the untrusted markers.
                "superseded_by is not an ADR page. A superseded ADR needs the ADR that replaces it.",
            )
    else:
        superseded_by = None
    labels = list(dict.fromkeys(spec_labels))
    if len(labels) > MAX_SPEC_LABELS or not all(
        isinstance(label, str) and SPEC_LABEL_RE.fullmatch(label) for label in labels
    ):
        raise UnprocessableError(
            "invalid_spec_labels",
            f"Spec labels look like spec:login, up to {MAX_SPEC_LABELS} per page.",
        )
    if visibility not in VISIBILITIES:
        raise UnprocessableError(
            "invalid_doc_visibility", "Visibility is team (everyone) or lead (leads only)."
        )
    note = (change_note or "").strip() or None
    if note is not None and len(note) > CHANGE_NOTE_MAX:
        raise UnprocessableError(
            "invalid_change_note", f"A change note is at most {CHANGE_NOTE_MAX} characters."
        )
    return ValidatedFields(
        title=title,
        body_md=body_md,
        status=status,
        superseded_by_path=superseded_by,
        spec_labels=labels,
        visibility=visibility,
        change_note=note,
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


VERSIONED_FIELDS = (
    "title",
    "body_md",
    "status",
    "superseded_by_path",
    "spec_labels",
    "visibility",
)


def changed_fields(current: DocPageVersion | None, fields: ValidatedFields) -> list[str]:
    """The versioned fields `fields` would change against the current version, in a fixed order
    (the change note alone is never a change). REST saves and the MCP `save_doc` preview share
    it."""
    if current is None:
        return list(VERSIONED_FIELDS)
    return [
        name
        for name in VERSIONED_FIELDS
        if (list(getattr(current, name) or []) if name == "spec_labels" else getattr(current, name))
        != getattr(fields, name)
    ]


@dataclass
class SaveResult:
    page: DocPage
    changed: bool


async def _visible_page_by_id(db: AsyncSession, actor: Actor, page_id: int) -> DocPage:
    page = (
        await db.execute(select(DocPage).where(DocPage.id == page_id, visible_clause(actor)))
    ).scalar_one_or_none()
    if page is None:
        # Missing and hidden look the same (D-19), exactly like a read by path.
        raise NotFoundError("not_found", NOT_FOUND_DETAIL)
    return page


READ_ONLY_DETAIL = "This page is maintained in the repo. Change it with a pull request."
STALE_DETAIL = "Someone else saved this page. Reload to see their version."


def _check_writable(page: DocPage) -> None:
    """Only team pages are written by people: a repo page changes with a pull request, a
    generated page with the product's schema (D-04)."""
    if page.source == GENERATED_SOURCE:
        raise ConflictError("doc_read_only", GENERATED_READ_ONLY_DETAIL)
    if page.source != "team":
        raise ConflictError("doc_read_only", READ_ONLY_DETAIL)


def _keep_or(value: str | None, current: str | None) -> str | None:
    """`None` keeps the current value; `""` clears it."""
    if value is None:
        return current
    return value or None


async def _merged_fields(
    db: AsyncSession,
    *,
    page: DocPage,
    current: DocPageVersion | None,
    title: str | None,
    body_md: str | None,
    status: str | None,
    superseded_by: str | None,
    spec_labels: list[str] | None,
    visibility: str | None,
    change_note: str | None,
) -> ValidatedFields:
    """A save's fields merged over the page (`None` keeps, `""` clears status / superseded_by)
    and validated: the one merge `save_page` and the MCP `save_doc` preview share."""
    merged_status = _keep_or(status, page.status)
    return await validate_fields(
        db,
        kind=page.kind,
        page_path=page.path,
        title=title if title is not None else page.title,
        body_md=body_md if body_md is not None else (current.body_md if current else ""),
        status=merged_status,
        superseded_by=(
            _keep_or(superseded_by, page.superseded_by_path)
            if merged_status == "superseded"
            else None
        ),
        spec_labels=spec_labels if spec_labels is not None else list(page.spec_labels or []),
        visibility=visibility if visibility is not None else page.visibility,
        change_note=change_note,
    )


async def save_page(
    db: AsyncSession,
    *,
    actor: Actor,
    page_id: int,
    revision: int,
    title: str | None = None,
    body_md: str | None = None,
    status: str | None = None,
    superseded_by: str | None = None,
    spec_labels: list[str] | None = None,
    visibility: str | None = None,
    change_note: str | None = None,
) -> SaveResult:
    """A lead saves a team page with the `revision` they loaded. Every omitted (`None`) field
    keeps its current value; `""` clears `status` / `superseded_by`; `superseded_by` is cleared
    whenever the resulting status is not `superseded`. A content change appends a version (author,
    note) and bumps `current_version` and `revision`; a save that changes nothing writes nothing
    (`changed=False`). Order (RESEARCH Pattern 1): lead → 404 → `doc_read_only` → `stale_doc` →
    validation → no-change. Only flushes."""
    require_lead(actor)
    page = await _visible_page_by_id(db, actor, page_id)
    _check_writable(page)
    if revision != page.revision:
        raise ConflictError("stale_doc", STALE_DETAIL, extra={"revision": page.revision})
    current = await _current_version(db, page)
    fields = await _merged_fields(
        db,
        page=page,
        current=current,
        title=title,
        body_md=body_md,
        status=status,
        superseded_by=superseded_by,
        spec_labels=spec_labels,
        visibility=visibility,
        change_note=change_note,
    )
    if not changed_fields(current, fields):
        return SaveResult(page=page, changed=False)
    now = _now()
    page.current_version += 1
    _add_version(db, page=page, version=page.current_version, fields=fields, actor=actor)
    page.revision += 1
    page.updated_at = now
    page.updated_by = _actor_id(actor)
    page.title = fields.title
    page.status = fields.status
    page.superseded_by_path = fields.superseded_by_path
    page.spec_labels = list(fields.spec_labels)
    page.visibility = fields.visibility
    await db.flush()
    await _rebuild_sections(db, page, fields.body_md)
    return SaveResult(page=page, changed=True)


# ── MCP save_doc: preview, then confirm (D-11, D-14) ──────────────────────────


def diff_summary(old_body: str, new_body: str) -> str:
    """The line count of a body change, like `+12 \u22123 lines` (a real minus sign) (a unified diff without context)."""
    lines = list(difflib.unified_diff(old_body.splitlines(), new_body.splitlines(), n=0))
    added = removed = 0
    for line in lines[2:]:  # the first two lines are the ---/+++ file headers
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return f"+{added} \u2212{removed} lines"


@dataclass
class SavePreview:
    action: str  # create | edit | none (nothing would change, nothing is written)
    path: str
    changed: list[str]  # the versioned fields that would change (every field on create)
    diff: str  # `diff_summary` of the body
    revision: int | None  # the page's current revision (None on create); an edit needs it
    page: DocPage | None = None


@dataclass
class SaveOutcome:
    preview: SavePreview
    page: DocPage


def _create_fields(
    title: str | None,
    body_md: str | None,
    status: str | None,
    superseded_by: str | None,
    spec_labels: list[str] | None,
    visibility: str | None,
) -> dict:
    return {
        "title": title or "",
        "body_md": body_md or "",
        "status": status or None,
        "superseded_by": superseded_by or None,
        "spec_labels": spec_labels or [],
        "visibility": visibility or "team",
    }


async def preview_save(
    db: AsyncSession,
    *,
    actor: Actor,
    path: str,
    title: str | None = None,
    body_md: str | None = None,
    status: str | None = None,
    spec_labels: list[str] | None = None,
    superseded_by: str | None = None,
    visibility: str | None = None,
    change_note: str | None = None,
) -> SavePreview:
    """What `save_doc` would do, writing nothing. Order: lead first (a member is `forbidden` on
    any path, existing or not), the path rule, then an existing page (any visibility: the actor
    is a lead) is an edit: `doc_read_only` for a repo page, else the save's fields merged and
    validated exactly like `save_page`. A new path is a create under the team-path rule: a title
    is required, the body defaults to empty and giving a status makes an ADR. Only reads."""
    require_lead(actor)
    check_path(path)
    page = (
        await db.execute(select(DocPage).where(DocPage.path == path, visible_clause(actor)))
    ).scalar_one_or_none()
    if page is not None:
        _check_writable(page)
        current = await _current_version(db, page)
        fields = await _merged_fields(
            db,
            page=page,
            current=current,
            title=title,
            body_md=body_md,
            status=status,
            superseded_by=superseded_by,
            spec_labels=spec_labels,
            visibility=visibility,
            change_note=change_note,
        )
        changed = changed_fields(current, fields)
        return SavePreview(
            action="edit" if changed else "none",
            path=path,
            changed=changed,
            diff=diff_summary(current.body_md if current else "", fields.body_md),
            revision=page.revision,
            page=page,
        )
    check_team_path(path)
    values = _create_fields(title, body_md, status, superseded_by, spec_labels, visibility)
    fields = await validate_fields(
        db,
        kind="adr" if values["status"] else "page",
        page_path=path,
        change_note=change_note,
        **values,
    )
    return SavePreview(
        action="create",
        path=path,
        changed=changed_fields(None, fields),
        diff=diff_summary("", fields.body_md),
        revision=None,
    )


async def confirm_save(
    db: AsyncSession,
    *,
    actor: Actor,
    path: str,
    revision: int | None = None,
    title: str | None = None,
    body_md: str | None = None,
    status: str | None = None,
    spec_labels: list[str] | None = None,
    superseded_by: str | None = None,
    visibility: str | None = None,
    change_note: str | None = None,
) -> SaveOutcome:
    """`save_doc` with `confirm=true`: the preview again (every rule), then the write through the
    same `create_page` / `save_page` as REST. An edit needs `revision` (422 `revision_required`)
    and a stale one is 409 `stale_doc`; `none` writes nothing. Only flushes."""
    preview = await preview_save(
        db,
        actor=actor,
        path=path,
        title=title,
        body_md=body_md,
        status=status,
        spec_labels=spec_labels,
        superseded_by=superseded_by,
        visibility=visibility,
        change_note=change_note,
    )
    if preview.action == "create":
        values = _create_fields(title, body_md, status, superseded_by, spec_labels, visibility)
        page = await create_page(db, actor=actor, path=path, change_note=change_note, **values)
        return SaveOutcome(preview=preview, page=page)
    assert preview.page is not None
    if preview.action == "none":
        return SaveOutcome(preview=preview, page=preview.page)
    if revision is None:
        raise UnprocessableError(
            "revision_required",
            f"Editing a page needs the revision you previewed (the current one is "
            f"{preview.page.revision}): call save_doc without confirm, show the preview, then "
            "confirm with its revision.",
            extra={"revision": preview.page.revision},
        )
    result = await save_page(
        db,
        actor=actor,
        page_id=preview.page.id,
        revision=revision,
        title=title,
        body_md=body_md,
        status=status,
        superseded_by=superseded_by,
        spec_labels=spec_labels,
        visibility=visibility,
        change_note=change_note,
    )
    return SaveOutcome(preview=preview, page=result.page)


async def _set_archived(db: AsyncSession, *, actor: Actor, page_id: int, archived: bool) -> DocPage:
    require_lead(actor)
    page = await _visible_page_by_id(db, actor, page_id)
    _check_writable(page)
    if (page.archived_at is not None) == archived:
        return page  # already in that state: idempotent, nothing written
    now = _now()
    page.archived_at = now if archived else None
    page.revision += 1
    page.updated_at = now
    page.updated_by = _actor_id(actor)
    await db.flush()
    return page


async def archive_page(db: AsyncSession, *, actor: Actor, page_id: int) -> DocPage:
    """A lead archives a team page (soft, reversible, D-05): it leaves the tree and search, its
    URL still answers with `archived: true`. Already archived: a no-op. No version is written
    (archive is not a content change). Only flushes."""
    return await _set_archived(db, actor=actor, page_id=page_id, archived=True)


async def unarchive_page(db: AsyncSession, *, actor: Actor, page_id: int) -> DocPage:
    """The reverse of `archive_page`; a no-op on a page that is not archived."""
    return await _set_archived(db, actor=actor, page_id=page_id, archived=False)


# ── Versions (any active user may read them, gate decision A6) ────────────────


@dataclass(frozen=True)
class VersionMeta:
    """A history row without its body (WR-05): the list shows metadata only, so it never loads
    `body_md` (up to `DOC_BODY_MAX` characters per version)."""

    version: int
    title: str
    author_id: int | None
    created_at: datetime
    change_note: str | None
    source_ref: str | None
    status: str | None
    visibility: str


@dataclass
class VersionRow:
    version: VersionMeta
    author: User | None


@dataclass
class VersionView:
    page: DocPage
    version: DocPageVersion
    body_md: str  # repo pages: links rewritten on read, like `get_page`
    sections: list[doc_outline.Heading]
    author: User | None
    superseded_by: tuple[str, str] | None  # (path, title), through `visible_clause`


async def _authors(db: AsyncSession, ids: set[int]) -> dict[int, User]:
    if not ids:
        return {}
    rows = await db.execute(select(User).where(User.id.in_(ids)))
    return {u.id: u for u in rows.scalars()}


def version_visible_clause(actor: Actor) -> ColumnElement[bool]:
    """`visible_clause` for one version (D-19, CR-01): every version carries the visibility it was
    saved with, so a page switched from `lead` to `team` keeps its lead-only history hidden from
    members. Leads and the CLI see every version; everyone else only `visibility = 'team'` ones.
    Version reads use both clauses: the page's (current visibility) and this one."""
    if isinstance(actor, SystemActor) or is_lead(actor):
        return true()
    return DocPageVersion.visibility == "team"


async def list_versions(
    db: AsyncSession, *, actor: Actor, page_id: int
) -> tuple[DocPage, list[VersionRow]]:
    """Every version of a page the actor may see, newest first, as metadata only (no bodies). A
    hidden page is 404; a version saved while the page was lead-only is left out for members
    (with its title and change note)."""
    page = await _visible_page_by_id(db, actor, page_id)
    versions = [
        VersionMeta(**row._asdict())
        for row in await db.execute(
            select(
                DocPageVersion.version,
                DocPageVersion.title,
                DocPageVersion.author_id,
                DocPageVersion.created_at,
                DocPageVersion.change_note,
                DocPageVersion.source_ref,
                DocPageVersion.status,
                DocPageVersion.visibility,
            )
            .where(DocPageVersion.page_id == page.id, version_visible_clause(actor))
            .order_by(DocPageVersion.version.desc())
        )
    ]
    authors = await _authors(db, {v.author_id for v in versions if v.author_id is not None})
    return page, [
        VersionRow(version=v, author=authors.get(v.author_id) if v.author_id else None)
        for v in versions
    ]


async def get_version(db: AsyncSession, *, actor: Actor, page_id: int, version: int) -> VersionView:
    """One version with its own body and sections. A hidden page, a missing version and, for a
    member, a version saved while the page was lead-only are all the same 404 (D-19, CR-01)."""
    page = await _visible_page_by_id(db, actor, page_id)
    row = (
        await db.execute(
            select(DocPageVersion).where(
                DocPageVersion.page_id == page.id,
                DocPageVersion.version == version,
                version_visible_clause(actor),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("not_found", "Version not found.")
    body = row.body_md
    sections = [h for h in doc_outline.outline(body) if h.level <= 4]
    relpath = doc_outline.repo_relpath(page.path) if page.source == "repo" else None
    if relpath is not None:
        body = doc_outline.rewrite_links(relpath, body, base="")
    author = await db.get(User, row.author_id) if row.author_id is not None else None
    superseded_by = None
    if row.superseded_by_path:
        target = (
            await db.execute(
                select(DocPage.path, DocPage.title).where(
                    DocPage.path == row.superseded_by_path, visible_clause(actor)
                )
            )
        ).first()
        if target is not None:
            superseded_by = (target.path, target.title)
    return VersionView(
        page=page,
        version=row,
        body_md=body,
        sections=sections,
        author=author,
        superseded_by=superseded_by,
    )


# ── Search ────────────────────────────────────────────────────────────────────

SEARCH_MIN_CHARS = 2
_PREFIX_MIN_CHARS = 3
SNIPPET_START = "\x02"
SNIPPET_END = "\x03"

# The FTS5 tables are not ORM models (alembic ignores them); lightweight Core tables for the
# joins, and their bare names for MATCH and the auxiliary functions, which take the table itself.
# Two derived indexes over the same doc_sections content (migration 0014, R2 WR-02):
# `doc_sections_fts` is unstemmed (the prefix query: partly typed words, Russian inflections) and
# `doc_sections_stem_fts` stems with porter (the whole-word query: `conventions` finds
# "convention", `deployed` finds "deploys").
_SECTIONS_FTS = table("doc_sections_fts", column("rowid"))
_FTS = literal_column("doc_sections_fts")
_STEM_FTS = table("doc_sections_stem_fts", column("rowid"))
_STEM = literal_column("doc_sections_stem_fts")


@dataclass
class DocHit:
    path: str
    page_title: str
    anchor: str  # "" = the top of the page (text before the first heading)
    heading: str
    snippet: str  # matches between SNIPPET_START and SNIPPET_END
    visibility: str


@dataclass(frozen=True)
class _MatchTerms:
    prefix: list[str]  # for doc_sections_fts: `"term"*` (3+ characters) or `"term"`
    whole: list[str]  # for doc_sections_stem_fts: `"term"` (porter stems both sides)


def _match_terms(q: str) -> _MatchTerms:
    """`fts_escape` (every term quoted, quotes removed inside); the prefix form adds a trailing
    `*` to each term of 3+ characters. Terms without a letter or digit tokenize to nothing, so
    they are dropped; every entry is a valid FTS5 expression."""
    prefix, whole = [], []
    for quoted in search_service.fts_escape(q).split(" "):
        inner = quoted[1:-1]
        if not any(ch.isalnum() for ch in inner):
            continue
        prefix.append(f"{quoted}*" if len(inner) >= _PREFIX_MIN_CHARS else quoted)
        whole.append(quoted)
    return _MatchTerms(prefix=prefix, whole=whole)


async def search_docs(db: AsyncSession, *, actor: Actor, q: str, limit: int) -> list[DocHit]:
    """Up to `limit` section hits, best first, from pages the actor may see and that are not
    archived. A query under 2 characters finds nothing.

    Every term must match the section in either index: its prefix in `doc_sections_fts` or the
    whole word, stemmed, in `doc_sections_stem_fts` (R2 WR-02), so `conventi`, `conventions` and
    `отчёт` all find what they should. A section is one row however it matched. The rank is the
    better of the two indexes' bm25 scores (heading weight 5, text 1) over the terms ORed, and the
    snippet comes from the index that gave it. The MATCHes, `archived_at IS NULL` and
    `visible_clause(actor)` sit in one query, so a hidden or archived section never reaches
    ranking or snippets."""
    q = q.strip()
    if len(q) < SEARCH_MIN_CHARS:
        return []
    terms = _match_terms(q)
    if not terms.prefix:
        return []
    # Ranks and snippets, one CTE per index (an auxiliary function needs its own MATCH query).
    # MATERIALIZED keeps SQLite from flattening them into the outer query, where bm25() and
    # snippet() would lose their full-text context.
    pre = (
        select(
            _SECTIONS_FTS.c.rowid.label("id"),
            func.bm25(_FTS, 5.0, 1.0).label("rank"),
            func.snippet(_FTS, -1, func.char(2), func.char(3), "…", 12).label("snippet"),
        )
        .where(_FTS.op("MATCH")(" OR ".join(terms.prefix)))
        .cte("docs_prefix_hits")
        .prefix_with("MATERIALIZED")
    )
    stem = (
        select(
            _STEM_FTS.c.rowid.label("id"),
            func.bm25(_STEM, 5.0, 1.0).label("rank"),
            func.snippet(_STEM, -1, func.char(2), func.char(3), "…", 12).label("snippet"),
        )
        .where(_STEM.op("MATCH")(" OR ".join(terms.whole)))
        .cte("docs_stem_hits")
        .prefix_with("MATERIALIZED")
    )
    # bm25 is negative (lower is better); a missing index scores 0, worse than any match.
    pre_rank = func.coalesce(pre.c.rank, 0.0)
    stem_rank = func.coalesce(stem.c.rank, 0.0)
    rank = func.min(pre_rank, stem_rank)
    snippet = case(
        (pre_rank <= stem_rank, func.coalesce(pre.c.snippet, stem.c.snippet)),
        else_=func.coalesce(stem.c.snippet, pre.c.snippet),
    )
    # Every term, in either index (AND across terms, OR across the two indexes).
    per_term = [
        DocSection.id.in_(
            union(
                select(_SECTIONS_FTS.c.rowid).where(_FTS.op("MATCH")(p)),
                select(_STEM_FTS.c.rowid).where(_STEM.op("MATCH")(w)),
            )
        )
        for p, w in zip(terms.prefix, terms.whole, strict=True)
    ]
    rows = await db.execute(
        select(
            DocPage.path,
            DocPage.title,
            DocSection.anchor,
            DocSection.heading,
            DocPage.visibility,
            snippet.label("snippet"),
        )
        .select_from(DocSection)
        .join(DocPage, DocPage.id == DocSection.page_id)
        .outerjoin(pre, pre.c.id == DocSection.id)
        .outerjoin(stem, stem.c.id == DocSection.id)
        .where(
            *per_term,
            or_(pre.c.id.is_not(None), stem.c.id.is_not(None)),
            DocPage.archived_at.is_(None),
            visible_clause(actor),
        )
        .order_by(rank, DocPage.path, DocSection.position)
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


# ── Conventions by topic (D-13) ───────────────────────────────────────────────

_F = "conventions/frontend"
_B = "conventions/backend-and-infra"

# The team's pattern library by topic: each topic is an ordered list of (path, anchor) sections.
# Only `conventions/` pages, never the tracker's ADRs: those record the tracker's own deviations,
# and a model coding the product would follow the wrong rule. `test_mcp_docs.py` fails when a
# mapped anchor stops existing after a sync, so a heading edit cannot silently empty a topic.
CONVENTION_TOPICS: dict[str, list[tuple[str, str]]] = {
    "fsd": [(_F, "2-fsd-structure")],
    "api-layer": [(_F, "3-api-layer-rtk-query"), (_B, "54-openapi--frontend-types-febe-contract")],
    "migrations": [
        (_B, "43-migrations-workflow-alembic"),
        (_B, "41-schema-conventions-team-standard"),
    ],
    "testing": [(_F, "10-testing"), (_B, "71-testing")],
    "errors": [(_B, "52-error-handling-and-response-envelope"), (_F, "37-error-handling")],
    "auth": [
        (_B, "51-auth-pattern"),
        (_F, "35-token-storage"),
        (_F, "36-refresh-single-flight-with-three-outcomes"),
        (_F, "54-guards"),
    ],
    "background-jobs": [
        (_B, "61-background-jobs"),
        (_B, "62-transactional-outbox-emailsmswebhooks-out"),
    ],
    "forms": [(_F, "9-forms-antd")],
    "routing": [(_F, "5-routing")],
    "state": [(_F, "4-state-management")],
    "theming": [(_F, "7-theming-antd-6")],
    "deploy": [
        (_B, "8-infra-docker-compose-dev--prod"),
        (_B, "9-reverse-proxy-and-tls-caddy"),
        (_B, "10-secrets-deploy-to-a-single-vps-backups-monitoring"),
    ],
    "adr": [(_B, "11-architecture-decision-records")],
    "lint": [(_F, "11-lint-format-hooks-commits-ci"), (_B, "72-lint-and-types")],
    "git": [(_F, "114-commits-rule"), (_F, "115-branching-rule")],
    "backend-layout": [(_B, "2-project--directory-layout")],
    "anti-patterns": [
        (_F, "13-anti-patterns-seen-in-the-projects-do-not-repeat"),
        (_B, "12-anti-patterns-observed-avoid"),
    ],
}
CONVENTION_ALIASES: dict[str, str] = {
    "feature-sliced": "fsd",
    "structure": "fsd",
    "layers": "fsd",
    "rtk-query": "api-layer",
    "rtk": "api-layer",
    "api": "api-layer",
    "codegen": "api-layer",
    "alembic": "migrations",
    "migration": "migrations",
    "tests": "testing",
    "test": "testing",
    "error-handling": "errors",
    "authentication": "auth",
    "tokens": "auth",
    "jobs": "background-jobs",
    "worker": "background-jobs",
    "outbox": "background-jobs",
    "router": "routing",
    "routes": "routing",
    "redux": "state",
    "store": "state",
    "theme": "theming",
    "antd": "theming",
    "infra": "deploy",
    "docker": "deploy",
    "caddy": "deploy",
    "adrs": "adr",
    "decisions": "adr",
    "format": "lint",
    "pre-commit": "lint",
    "commits": "git",
    "branching": "git",
    "project-layout": "backend-layout",
}
CONVENTION_SUGGESTIONS = 3


@dataclass(frozen=True)
class ConventionRule:
    path: str
    anchor: str
    heading: str
    text: str  # the section span (heading to the next heading of the same or a higher level)


@dataclass
class Conventions:
    topic: str | None  # None: an unknown topic (no rules; `suggestions` from docs search)
    rules: list[ConventionRule]
    suggestions: list[DocHit]


def convention_topic(topic: str) -> str | None:
    """`topic` case-insensitively, through the aliases; None when it is not a mapped topic."""
    key = topic.strip().lower()
    key = CONVENTION_ALIASES.get(key, key)
    return key if key in CONVENTION_TOPICS else None


async def get_conventions(
    db: AsyncSession, *, actor: Actor, topic: str, link_base: str = ""
) -> Conventions:
    """The team's rules for `topic` (D-13): each mapped section's span from the page's current
    version, in the map's order, with repo links rewritten to `{link_base}/docs/...`. An unknown
    topic is not an error: no rules, and the top `CONVENTION_SUGGESTIONS` docs search hits for the
    words asked (through `visible_clause`, like every docs read). Pages are read through
    `visible_clause` too; a mapped section missing from its page is skipped (the anchor test in
    `test_mcp_docs.py` keeps that from happening silently)."""
    key = convention_topic(topic)
    if key is None:
        hits = await search_docs(db, actor=actor, q=topic, limit=CONVENTION_SUGGESTIONS)
        return Conventions(topic=None, rules=[], suggestions=hits)
    pairs = CONVENTION_TOPICS[key]
    pages = {
        p.path: p
        for p in (
            await db.execute(
                select(DocPage).where(
                    DocPage.path.in_({path for path, _ in pairs}),
                    DocPage.archived_at.is_(None),
                    visible_clause(actor),
                )
            )
        ).scalars()
    }
    bodies: dict[str, str] = {}
    for path, page in pages.items():
        version = await _current_version(db, page)
        body = version.body_md if version else ""
        relpath = doc_outline.repo_relpath(path) if page.source == "repo" else None
        if relpath is not None:
            body = doc_outline.rewrite_links(relpath, body, base=link_base)
        bodies[path] = body
    rules: list[ConventionRule] = []
    for path, anchor in pairs:
        body = bodies.get(path)
        span = doc_outline.section_span(body, anchor) if body is not None else None
        if body is None or span is None:
            continue
        heading = next(h.text for h in doc_outline.outline(body) if h.anchor == anchor)
        rules.append(ConventionRule(path=path, anchor=anchor, heading=heading, text=span))
    return Conventions(topic=key, rules=rules, suggestions=[])


# ── Ticket doc links (D-09, D-19) ─────────────────────────────────────────────

DOC_LINK_LIMIT = 20
# The longest anchor kept from a link. A stored anchor is at most `doc_outline.SLUG_MAX` code
# points plus a duplicate suffix (`-1`, `-2`, …; 20 covers any count), so a longer fragment can
# never name a section, and the cut keeps member-written junk short (05 review MCP WR-01, R2
# IN-02: a link to a long heading now resolves, since its anchor is cut where the outline cuts).
DOC_LINK_ANCHOR_MAX = doc_outline.SLUG_MAX + 20
# Characters that end an anchor: whitespace, the closers of markdown links / autolinks /
# brackets, quotes and a backtick.
_ANCHOR_CHARS = r"[^\s)>\]\"'`]"
# Sentence punctuation right after a link (`see /docs/x#y.`) is never part of a slug: the slugger
# drops punctuation (`doc_outline.slug`), so it is trimmed from the anchor.
_ANCHOR_TRAILING = ".,;:!?"


def _ui_origins() -> tuple[str, ...]:
    """`PUBLIC_UI_URL` first, then the former origins in `PUBLIC_UI_FORMER_URLS` (absolute doc
    links written before a domain move still count)."""
    former = [u.strip() for u in settings.PUBLIC_UI_FORMER_URLS.split(",") if u.strip()]
    return (settings.PUBLIC_UI_URL, *former)


@lru_cache(maxsize=4)
def _doc_link_re(public_ui_url: str | tuple[str, ...]) -> re.Pattern[str]:
    """One linear regex (the segment repeats are bounded and `/`-separated): a boundary (start, whitespace, `(`, `<`, `[`),
    one of the optional configured UI origins, `/docs/`, 1-4 path segments not followed by another
    segment or a word character (an optional trailing `/` is fine), then an optional fragment."""
    urls = (public_ui_url,) if isinstance(public_ui_url, str) else public_ui_url
    host = "|".join(re.escape(u.rstrip("/")) for u in urls if u.rstrip("/"))
    return re.compile(
        rf"(?:^|(?<=[\s(<\[]))(?:{host})?/docs/"
        r"(?P<path>[a-z0-9-]+(?:/[a-z0-9-]+){0,3})/?(?![\w/-])"
        rf"(?:#(?P<anchor>{_ANCHOR_CHARS}*))?"
    )


@dataclass(frozen=True)
class DocLinkRef:
    path: str
    anchor: str | None


@dataclass(frozen=True)
class ResolvedDocLink:
    path: str
    anchor: str | None
    page_title: str | None  # null when the page is missing or hidden from the actor (D-19)
    section_heading: str | None  # null when there is no anchor or the section is missing
    exists: bool


def extract_doc_links(texts: list[str], *, limit: int = DOC_LINK_LIMIT) -> list[DocLinkRef]:
    """Doc links in `texts`, in first-appearance order, deduplicated by (path, anchor), at most
    `limit`. The anchor is percent-decoded (the UI copies Cyrillic anchors encoded) and cut to
    `DOC_LINK_ANCHOR_MAX` characters; an empty fragment is no anchor. The anchor is member-written
    text: MCP wraps it with `untrusted()`."""
    pattern = _doc_link_re(_ui_origins())
    seen: set[tuple[str, str | None]] = set()
    out: list[DocLinkRef] = []
    for text in texts:
        if not text or "/docs/" not in text:
            continue
        for m in pattern.finditer(text):
            raw = m.group("anchor")
            anchor = unquote(raw).rstrip(_ANCHOR_TRAILING)[:DOC_LINK_ANCHOR_MAX] if raw else ""
            key = (m.group("path"), anchor or None)
            if key in seen:
                continue
            seen.add(key)
            out.append(DocLinkRef(path=key[0], anchor=key[1]))
            if len(out) >= limit:
                return out
    return out


async def resolve_doc_links(
    db: AsyncSession, *, actor: Actor, ticket: Ticket
) -> list[ResolvedDocLink]:
    """The ticket's doc links (D-09): description first, then comments oldest first. `exists` is
    true when the page is found (archived counts) and, with an anchor, the anchor is one of its
    sections. Pages are read with `visible_clause(actor)`, so a lead-only page is missing for a
    member, with no title (D-19). Two queries at most after the comments: pages, sections."""
    comments = (
        await db.execute(
            select(Comment.body_md)
            .where(Comment.ticket_id == ticket.id)
            .order_by(Comment.created_at, Comment.id)
        )
    ).scalars()
    refs = extract_doc_links([ticket.body_md or "", *comments])
    if not refs:
        return []

    pages = {
        p.path: p
        for p in (
            await db.execute(
                select(DocPage.id, DocPage.path, DocPage.title).where(
                    DocPage.path.in_({r.path for r in refs}), visible_clause(actor)
                )
            )
        )
    }
    anchors = {r.anchor for r in refs if r.anchor is not None and r.path in pages}
    headings: dict[tuple[int, str], str] = {}
    if anchors:
        rows = await db.execute(
            select(DocSection.page_id, DocSection.anchor, DocSection.heading).where(
                DocSection.page_id.in_({p.id for p in pages.values()}),
                DocSection.anchor.in_(anchors),
            )
        )
        headings = {(r.page_id, r.anchor): r.heading for r in rows}

    out: list[ResolvedDocLink] = []
    for ref in refs:
        page = pages.get(ref.path)
        key = (page.id, ref.anchor) if page is not None and ref.anchor is not None else None
        out.append(
            ResolvedDocLink(
                path=ref.path,
                anchor=ref.anchor,
                page_title=page.title if page is not None else None,
                section_heading=headings.get(key) if key is not None else None,
                exists=page is not None and (ref.anchor is None or key in headings),
            )
        )
    return out


def _links_to(texts: list[str], path: str) -> bool:
    """True when one of `texts` holds a doc link to exactly `path` (any anchor): the same regex as
    `extract_doc_links`, with no dedupe limit, so a ticket full of other links still counts."""
    pattern = _doc_link_re(_ui_origins())
    return any(
        m.group("path") == path
        for text in texts
        if text and "/docs/" in text
        for m in pattern.finditer(text)
    )


@dataclass(frozen=True)
class Backlink:
    id: int
    title: str


# WR-04: candidates are read in batches of `limit * _BACKLINK_BATCH_FACTOR` rows (id, title and
# body only, never the ORM entity with its selectin assignees), and at most `_BACKLINK_SCAN_MAX`
# candidates are confirmed per request, so a common prefix (`/docs/product` matching every
# `/docs/product/...` link) never loads every ticket.
_BACKLINK_BATCH_FACTOR = 5
_BACKLINK_SCAN_MAX = 500


async def list_backlinks(
    db: AsyncSession, *, actor: Actor, page_id: int, limit: int = DOC_LINK_LIMIT
) -> list[Backlink]:
    """The tickets whose description or a comment links to this page (D-09 "Linked from"), newest
    first (ticket `updated_at`, then id), at most `limit`. A page hidden from the actor is 404
    (D-19). Candidates come from a LIKE on `/docs/<path>`; the stored path is `[a-z0-9-/]` only,
    so it holds no LIKE wildcard, and it is bound as a parameter. Each candidate is confirmed by
    the doc-link regex, which drops longer paths, other hosts, inline code and capitals. The
    candidate query has a SQL LIMIT and selects only `id, title, body_md` (WR-04); a ticket's
    comments are read only when its description does not confirm the link."""
    page = await _visible_page_by_id(db, actor, page_id)
    needle = f"%/docs/{page.path}%"
    commented = set(
        (
            await db.execute(
                select(Comment.ticket_id).where(Comment.body_md.like(needle)).distinct()
            )
        ).scalars()
    )
    batch = max(limit, 1) * _BACKLINK_BATCH_FACTOR
    out: list[Backlink] = []
    offset = 0
    while len(out) < limit and offset < _BACKLINK_SCAN_MAX:
        rows = (
            await db.execute(
                select(Ticket.id, Ticket.title, Ticket.body_md)
                .where(or_(Ticket.body_md.like(needle), Ticket.id.in_(commented)))
                .order_by(Ticket.updated_at.desc(), Ticket.id.desc())
                .limit(batch)
                .offset(offset)
            )
        ).all()
        for row in rows:
            texts = [row.body_md or ""]
            if not _links_to(texts, page.path) and row.id in commented:
                texts = list(
                    (
                        await db.execute(
                            select(Comment.body_md).where(
                                Comment.ticket_id == row.id, Comment.body_md.like(needle)
                            )
                        )
                    ).scalars()
                )
            if _links_to(texts, page.path):
                out.append(Backlink(id=row.id, title=row.title))
                if len(out) >= limit:
                    break
        if len(rows) < batch:
            break
        offset += batch
    return out


# ── Comments (D-06, D-07, D-19) ───────────────────────────────────────────────

COMMENT_NOT_FOUND_DETAIL = "Comment not found."


@dataclass
class CommentView:
    comment: DocComment
    author: User

    @property
    def edited(self) -> bool:
        return self.comment.updated_at > self.comment.created_at


def _comment_body(body_md: str) -> str:
    body = (body_md or "").strip()
    if not body or len(body) > COMMENT_MAX_CHARS:
        raise UnprocessableError(
            "invalid_comment", f"A comment is 1 to {COMMENT_MAX_CHARS:,} characters."
        )
    return body


def comment_visible_clause(actor: Actor) -> ColumnElement[bool]:
    """`visible_clause` for one comment (D-19, R2 WR-05): a comment written while its page was
    lead-only (`lead_only`) stays hidden from members after the page becomes `team`, exactly like
    the versions saved then. Comment reads use both clauses."""
    if isinstance(actor, SystemActor) or is_lead(actor):
        return true()
    return DocComment.lead_only.is_(False)


async def list_comments(db: AsyncSession, *, actor: Actor, page_id: int) -> list[CommentView]:
    """A page's comments, oldest first, never the deleted ones. A hidden page is 404 (D-19); a
    member never sees the comments written while the page was lead-only."""
    page = await _visible_page_by_id(db, actor, page_id)
    rows = await db.execute(
        select(DocComment, User)
        .join(User, User.id == DocComment.author_id)
        .where(
            DocComment.page_id == page.id,
            DocComment.deleted_at.is_(None),
            comment_visible_clause(actor),
        )
        .order_by(DocComment.created_at, DocComment.id)
    )
    return [CommentView(comment=c, author=u) for c, u in rows.tuples()]


async def add_comment(db: AsyncSession, *, actor: Actor, page_id: int, body_md: str) -> CommentView:
    """Any active user comments on a page they can see (D-06). The github system user and the CLI
    operator never comment (403, D-07); a missing or hidden page is 404 (D-19); a blank or
    oversized body is 422 `invalid_comment`. No event, no notification. Only flushes. A comment
    on a lead-only page is `lead_only` for good (R2 WR-05)."""
    if isinstance(actor, SystemActor) or actor.is_system:
        raise ForbiddenError("forbidden", "This account can't comment.")
    page = await _visible_page_by_id(db, actor, page_id)
    body = _comment_body(body_md)
    now = _now()
    comment = DocComment(
        page_id=page.id,
        author_id=actor.id,
        body_md=body,
        created_at=now,
        updated_at=now,
        lead_only=page.visibility == "lead",
    )
    db.add(comment)
    await db.flush()
    return CommentView(comment=comment, author=actor)


async def _visible_comment(db: AsyncSession, actor: Actor, comment_id: int) -> DocComment:
    """A live comment on a page the actor may see; a deleted one, a missing one, one on a hidden
    page and, for a member, one written while the page was lead-only all look the same (404,
    D-19, R2 WR-05)."""
    comment = (
        await db.execute(
            select(DocComment)
            .join(DocPage, DocPage.id == DocComment.page_id)
            .where(
                DocComment.id == comment_id,
                DocComment.deleted_at.is_(None),
                visible_clause(actor),
                comment_visible_clause(actor),
            )
        )
    ).scalar_one_or_none()
    if comment is None:
        raise NotFoundError("not_found", COMMENT_NOT_FOUND_DETAIL)
    return comment


async def edit_comment(
    db: AsyncSession, *, actor: Actor, comment_id: int, body_md: str
) -> CommentView:
    """Only the author edits their comment (403 otherwise, a lead included: D-06 gives leads
    delete only). Same body rules as `add_comment`. No event, no notification. Only flushes."""
    comment = await _visible_comment(db, actor, comment_id)
    if isinstance(actor, SystemActor) or comment.author_id != actor.id:
        raise ForbiddenError("forbidden", "Only the author can edit this comment.")
    comment.body_md = _comment_body(body_md)
    comment.updated_at = _now()
    await db.flush()
    return CommentView(comment=comment, author=actor)


async def delete_comment(db: AsyncSession, *, actor: Actor, comment_id: int) -> None:
    """The author or a lead deletes a comment (soft: `deleted_at`, the row stays). Anyone else is
    403. A deleted comment is 404 from then on. No event, no notification. Only flushes."""
    comment = await _visible_comment(db, actor, comment_id)
    moderator = isinstance(actor, SystemActor) or is_lead(actor)
    if not moderator and comment.author_id != actor.id:
        raise ForbiddenError("forbidden", "Only the author or a lead can delete this comment.")
    comment.deleted_at = _now()
    await db.flush()
