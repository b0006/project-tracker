"""/api/v1/tickets/{ticket_ref}/comments + /api/v1/comments/{id}. Writes go through
`comment_service`; this module looks rows up, commits and shapes responses. `ticket_ref` is
`UL-42`, `ul-42` or `42` (D-05); comment ids stay ints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.errors import NotFoundError
from ...models import Comment, User
from ...schemas import CommentCreate, CommentPatch, CommentResponse
from ...services import comment_service, ticket_service

router = APIRouter()


@router.get("/tickets/{ticket_ref}/comments", response_model=list[CommentResponse])
async def list_comments(
    ticket_ref: str = Path(description="Ticket key like UL-42, or the bare number"),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CommentResponse]:
    ticket = await ticket_service.get_ticket_by_ref(db, ticket_ref)
    rows = (
        (
            await db.execute(
                select(Comment)
                .where(Comment.ticket_id == ticket.id)
                .order_by(Comment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [CommentResponse.model_validate(c) for c in rows]


@router.post(
    "/tickets/{ticket_ref}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_comment(
    data: CommentCreate,
    ticket_ref: str = Path(description="Ticket key like UL-42, or the bare number"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    ticket = await ticket_service.get_ticket_by_ref(db, ticket_ref)
    c = await comment_service.add_comment(
        db, ticket=ticket, author=current_user, body_md=data.body_md
    )
    await db.commit()
    await db.refresh(c)
    return CommentResponse.model_validate(c)


@router.patch("/comments/{comment_id}", response_model=CommentResponse)
async def patch_comment(
    comment_id: int,
    data: CommentPatch,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    c = await db.get(Comment, comment_id)
    if not c:
        raise NotFoundError("not_found", "Comment not found.")
    c = await comment_service.edit_comment(db, comment=c, actor=current_user, body_md=data.body_md)
    await db.commit()
    await db.refresh(c)
    return CommentResponse.model_validate(c)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    c = await db.get(Comment, comment_id)
    if not c:
        raise NotFoundError("not_found", "Comment not found.")
    # Any member may delete in phase 1 (D-36, recorded known gap).
    await comment_service.delete_comment(db, comment=c, actor=current_user)
    await db.commit()
