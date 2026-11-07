"""/api/v1/tickets/{ticket_id}/comments + /api/v1/comments/{id}."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import Comment, Ticket, User
from ...schemas import CommentCreate, CommentPatch, CommentResponse
from ...services.event_logger import log_event

router = APIRouter()


@router.get("/tickets/{ticket_id}/comments", response_model=list[CommentResponse])
async def list_comments(
    ticket_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CommentResponse]:
    ticket = await db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    rows = (
        (
            await db.execute(
                select(Comment)
                .where(Comment.ticket_id == ticket_id)
                .order_by(Comment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return [CommentResponse.model_validate(c) for c in rows]


@router.post(
    "/tickets/{ticket_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_comment(
    ticket_id: int,
    data: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    ticket = await db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    c = Comment(ticket_id=ticket_id, author_id=current_user.id, body_md=data.body_md)
    db.add(c)
    await db.flush()
    await log_event(
        db,
        ticket=ticket,
        actor_id=current_user.id,
        kind="COMMENT_ADD",
        payload={"comment_id": c.id, "excerpt": data.body_md[:120]},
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
        raise HTTPException(status_code=404, detail="Comment not found")
    if c.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your comment")
    c.body_md = data.body_md
    ticket = await db.get(Ticket, c.ticket_id)
    await log_event(
        db,
        ticket=ticket,
        actor_id=current_user.id,
        kind="COMMENT_EDIT",
        payload={"comment_id": c.id},
    )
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
        raise HTTPException(status_code=404, detail="Comment not found")
    # Allow any user to delete (single access level).
    ticket = await db.get(Ticket, c.ticket_id)
    await db.delete(c)
    await db.flush()
    if ticket:
        await log_event(
            db,
            ticket=ticket,
            actor_id=current_user.id,
            kind="COMMENT_DELETE",
            payload={"comment_id": comment_id},
        )
    await db.commit()
