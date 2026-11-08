"""/api/v1/docs — the docs tree and page reads (Phase 5, D-01, D-03, D-07, D-08, D-19, DOCS-01).

Thin adapter: every rule (path validation, the visibility filter, link rewriting) lives in
`docs_service`, so MCP gets the same behaviour. A lead-only page is 404 `not_found` for a member,
exactly like a missing path. Both routes use `get_current_user` (the forced-change gate).

Route shapes: static paths (`/tree`, `/search`) and the `/pages/by-path/{path:path}` splat
for reads by path; later sub-resources use int ids (`/pages/{page_id:int}/…`), so the greedy
splat can never swallow them (RESEARCH Pitfall 4). The handler names drive the generated hook
names (`useListDocTreeQuery`, `useGetDocPageQuery`); the service module is imported whole so a
handler name never shadows a service function.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import User
from ...schemas import (
    DocAuthor,
    DocPageResponse,
    DocRef,
    DocSearchHit,
    DocSearchResponse,
    DocSectionRef,
    DocTreeResponse,
    DocTreeRow,
)
from ...services import docs_service

router = APIRouter()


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
        author=(
            DocAuthor(id=author.id, username=author.username, name=author.name) if author else None
        ),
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
