"""/api/v1/docs — the docs tree, page reads and the lead's team-page writes (Phase 5, D-01, D-03,
D-05, D-07, D-08, D-14, D-19, DOCS-01, DOCS-02, DOCS-04).

Thin adapter: every rule (path validation, the visibility filter, link rewriting) lives in
`docs_service`, so MCP gets the same behaviour. A lead-only page is 404 `not_found` for a member,
exactly like a missing path. Every route uses `get_current_user` (the forced-change gate). Writes
are lead-only in the service (`require_lead` before any lookup), commit here, and there is no
delete route: archive is the only removal, and it is reversible.

Route shapes: static paths (`/tree`, `/search`) and the `/pages/by-path/{path:path}` splat
for reads by path; later sub-resources use int ids (`/pages/{page_id:int}/…`), so the greedy
splat can never swallow them (RESEARCH Pitfall 4). The handler names drive the generated hook
names (`useListDocTreeQuery`, `useGetDocPageQuery`); the service module is imported whole so a
handler name never shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.ticket_keys import format_ticket_key
from ...models import User
from ...schemas import (
    DocAuthor,
    DocBacklink,
    DocBacklinksResponse,
    DocCommentCreate,
    DocCommentListResponse,
    DocCommentPatch,
    DocCommentResponse,
    DocCreateRequest,
    DocPageResponse,
    DocRef,
    DocSaveRequest,
    DocSaveResponse,
    DocSearchHit,
    DocSearchResponse,
    DocSectionRef,
    DocTreeResponse,
    DocTreeRow,
    DocVersionListResponse,
    DocVersionResponse,
    DocVersionRow,
)
from ...services import docs_service

router = APIRouter()


def _author(user: User | None) -> DocAuthor | None:
    return DocAuthor(id=user.id, username=user.username, name=user.name) if user else None


def page_to_response(view: docs_service.PageView) -> DocPageResponse:
    page = view.page
    author = view.author
    return DocPageResponse(
        id=page.id,
        path=page.path,
        title=view.title,
        source=page.source,
        kind=page.kind,
        status=page.status,
        visibility=page.visibility,
        superseded_by=(
            DocRef(path=view.superseded_by[0], title=view.superseded_by[1])
            if view.superseded_by
            else None
        ),
        supersedes=[DocRef(path=p, title=t) for p, t in view.supersedes],
        spec_labels=list(page.spec_labels or []),
        body_md=view.body_md,
        sections=[
            DocSectionRef(anchor=h.anchor, heading=h.text, level=h.level) for h in view.sections
        ],
        version=view.version,
        revision=page.revision,
        author=_author(author),
        updated_at=page.updated_at,
        archived=page.archived_at is not None,
        archived_at=page.archived_at,
    )


@router.get("/tree", response_model=DocTreeResponse)
async def list_doc_tree(
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocTreeResponse:
    pages = await docs_service.list_tree(db, actor=current)
    return DocTreeResponse(
        pages=[
            DocTreeRow(
                path=p.path,
                title=p.title,
                source=p.source,
                kind=p.kind,
                status=p.status,
                visibility=p.visibility,
                spec_labels=list(p.spec_labels or []),
                position=p.position,
            )
            for p in pages
        ]
    )


@router.get("/search", response_model=DocSearchResponse)
async def search_docs(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocSearchResponse:
    """Full-text search over doc sections (D-10), only pages the caller may see (D-19), never
    archived ones. Under 2 characters (after trimming) finds nothing."""
    hits = await docs_service.search_docs(db, actor=current, q=q, limit=limit)
    return DocSearchResponse(
        q=q.strip(),
        hits=[
            DocSearchHit(
                path=h.path,
                page_title=h.page_title,
                anchor=h.anchor,
                heading=h.heading,
                snippet=h.snippet,
                visibility=h.visibility,
            )
            for h in hits
        ],
    )


@router.get("/pages/by-path/{path:path}", response_model=DocPageResponse)
async def get_doc_page(
    path: str,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocPageResponse:
    view = await docs_service.get_page(db, actor=current, path=path)
    return page_to_response(view)


# ── Writes: lead only, checked in docs_service before any lookup (D-07) ───────


@router.post("/pages", response_model=DocPageResponse, status_code=201)
async def create_doc_page(
    data: DocCreateRequest,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocPageResponse:
    """A lead creates a team page (version 1). A member is 403 `forbidden`; a taken path is 409
    `doc_path_taken`; a repo root or a malformed path is 422 `invalid_doc_path`."""
    page = await docs_service.create_page(
        db,
        actor=current,
        path=data.path,
        title=data.title,
        body_md=data.body_md,
        status=data.status,
        superseded_by=data.superseded_by,
        spec_labels=data.spec_labels,
        visibility=data.visibility,
        change_note=data.change_note,
    )
    response = page_to_response(await docs_service.get_page(db, actor=current, path=page.path))
    await db.commit()
    return response


@router.put("/pages/{page_id:int}", response_model=DocSaveResponse)
async def save_doc_page(
    page_id: int,
    data: DocSaveRequest,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocSaveResponse:
    """A lead saves a team page with the `revision` they loaded. A content change appends a
    version; a save that changes nothing answers `changed: false` and writes nothing. A stale
    revision is 409 `stale_doc` (the body carries the current `revision`), a repo page 409
    `doc_read_only`; a member is 403 for any id."""
    result = await docs_service.save_page(
        db,
        actor=current,
        page_id=page_id,
        revision=data.revision,
        title=data.title,
        body_md=data.body_md,
        status=data.status,
        superseded_by=data.superseded_by,
        spec_labels=data.spec_labels,
        visibility=data.visibility,
        change_note=data.change_note,
    )
    view = await docs_service.get_page(db, actor=current, path=result.page.path)
    response = DocSaveResponse(changed=result.changed, page=page_to_response(view))
    await db.commit()
    return response


@router.post("/pages/{page_id:int}/archive", response_model=DocPageResponse)
async def archive_doc_page(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocPageResponse:
    """A lead archives a team page (soft and reversible; idempotent). It leaves the tree and
    search; its URL still answers with `archived: true`. A repo page is 409 `doc_read_only`."""
    page = await docs_service.archive_page(db, actor=current, page_id=page_id)
    response = page_to_response(await docs_service.get_page(db, actor=current, path=page.path))
    await db.commit()
    return response


@router.post("/pages/{page_id:int}/unarchive", response_model=DocPageResponse)
async def unarchive_doc_page(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocPageResponse:
    """A lead brings an archived team page back (idempotent)."""
    page = await docs_service.unarchive_page(db, actor=current, page_id=page_id)
    response = page_to_response(await docs_service.get_page(db, actor=current, path=page.path))
    await db.commit()
    return response


@router.get("/pages/{page_id:int}/versions", response_model=DocVersionListResponse)
async def list_doc_versions(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocVersionListResponse:
    """Every version of a page, newest first. Any active user may read them (gate decision A6);
    a page the caller may not see is 404 `not_found`."""
    page, rows = await docs_service.list_versions(db, actor=current, page_id=page_id)
    return DocVersionListResponse(
        page_id=page.id,
        path=page.path,
        title=page.title,
        current_version=page.current_version,
        versions=[
            DocVersionRow(
                version=r.version.version,
                title=r.version.title,
                author=_author(r.author),
                created_at=r.version.created_at,
                change_note=r.version.change_note,
                source_ref=r.version.source_ref,
                status=r.version.status,
                visibility=r.version.visibility,
            )
            for r in rows
        ],
    )


@router.get("/pages/{page_id:int}/versions/{version:int}", response_model=DocVersionResponse)
async def get_doc_version(
    page_id: int,
    version: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocVersionResponse:
    """One version with its own body and sections; a missing version is 404 `not_found`."""
    view = await docs_service.get_version(db, actor=current, page_id=page_id, version=version)
    page, row = view.page, view.version
    return DocVersionResponse(
        page_id=page.id,
        path=page.path,
        source=page.source,
        kind=page.kind,
        version=row.version,
        current_version=page.current_version,
        title=row.title,
        body_md=view.body_md,
        status=row.status,
        superseded_by=(
            DocRef(path=view.superseded_by[0], title=view.superseded_by[1])
            if view.superseded_by
            else None
        ),
        spec_labels=list(row.spec_labels or []),
        visibility=row.visibility,
        sections=[
            DocSectionRef(anchor=h.anchor, heading=h.text, level=h.level) for h in view.sections
        ],
        author=_author(view.author),
        created_at=row.created_at,
        change_note=row.change_note,
        source_ref=row.source_ref,
    )


# ── Comments: any active user on any page they can see (D-06, D-07, D-19) ─────


def _comment(view: docs_service.CommentView) -> DocCommentResponse:
    c, u = view.comment, view.author
    return DocCommentResponse(
        id=c.id,
        page_id=c.page_id,
        author=DocAuthor(id=u.id, username=u.username, name=u.name),
        body_md=c.body_md,
        created_at=c.created_at,
        updated_at=c.updated_at,
        edited=view.edited,
    )


@router.get("/pages/{page_id:int}/comments", response_model=DocCommentListResponse)
async def list_doc_comments(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocCommentListResponse:
    """A page's comments, oldest first. A page the caller may not see is 404 `not_found`."""
    views = await docs_service.list_comments(db, actor=current, page_id=page_id)
    return DocCommentListResponse(items=[_comment(v) for v in views])


@router.post("/pages/{page_id:int}/comments", response_model=DocCommentResponse, status_code=201)
async def add_doc_comment(
    page_id: int,
    data: DocCommentCreate,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocCommentResponse:
    """Comment on a page (repo or team, archived too). It notifies nobody (D-06). A blank body is
    422 `invalid_comment`; a page the caller may not see is 404 `not_found`."""
    view = await docs_service.add_comment(db, actor=current, page_id=page_id, body_md=data.body_md)
    response = _comment(view)
    await db.commit()
    return response


@router.patch("/comments/{comment_id:int}", response_model=DocCommentResponse)
async def edit_doc_comment(
    comment_id: int,
    data: DocCommentPatch,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocCommentResponse:
    """The author edits their comment; anyone else (a lead included) is 403 `forbidden`. A deleted
    comment, or one on a page the caller may not see, is 404 `not_found`."""
    view = await docs_service.edit_comment(
        db, actor=current, comment_id=comment_id, body_md=data.body_md
    )
    response = _comment(view)
    await db.commit()
    return response


@router.delete("/comments/{comment_id:int}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_doc_comment(
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> None:
    """The author or a lead deletes a comment (soft; it never appears again). Anyone else is 403
    `forbidden`; a deleted or hidden comment is 404 `not_found`."""
    await docs_service.delete_comment(db, actor=current, comment_id=comment_id)
    await db.commit()


@router.get("/pages/{page_id:int}/linked-from", response_model=DocBacklinksResponse)
async def list_doc_backlinks(
    page_id: int,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(get_current_user),
) -> DocBacklinksResponse:
    """The tickets whose description or comments link to this page (D-09), newest first, at most
    20. A page the caller may not see is 404 `not_found`."""
    tickets = await docs_service.list_backlinks(db, actor=current, page_id=page_id)
    return DocBacklinksResponse(
        items=[DocBacklink(id=t.id, key=format_ticket_key(t.id), title=t.title) for t in tickets]
    )
