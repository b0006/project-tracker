"""/api/v1/attachments — upload + auth-gated stream + delete."""

from __future__ import annotations

import contextlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...models import Attachment, Comment, Ticket, User
from ...schemas import AttachmentResponse
from ...services.attachment_service import save_upload
from ...services.event_logger import log_event

router = APIRouter()


def _to_response(a: Attachment) -> AttachmentResponse:
    return AttachmentResponse(
        id=a.id,
        ticket_id=a.ticket_id,
        comment_id=a.comment_id,
        uploader_id=a.uploader_id,
        filename=a.filename,
        mime_type=a.mime_type,
        size_bytes=a.size_bytes,
        url=f"/api/v1/attachments/{a.id}",
        created_at=a.created_at,
    )


@router.post("", response_model=AttachmentResponse, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    ticket_id: int | None = Form(None),
    comment_id: int | None = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AttachmentResponse:
    # A comment-attached file inherits the comment's ticket for event logging.
    parent_ticket_id = ticket_id
    if comment_id is not None:
        c = await db.get(Comment, comment_id)
        if not c:
            raise HTTPException(status_code=404, detail="Comment not found")
        parent_ticket_id = c.ticket_id

    attachment = await save_upload(
        db,
        uploader=current_user,
        upload=file,
        ticket_id=ticket_id,
        comment_id=comment_id,
    )

    if parent_ticket_id is not None:
        ticket = await db.get(Ticket, parent_ticket_id)
        if ticket is not None:
            await log_event(
                db,
                ticket=ticket,
                actor_id=current_user.id,
                kind="ATTACHMENT_ADD",
                payload={"attachment_id": attachment.id, "filename": attachment.filename},
            )

    await db.commit()
    await db.refresh(attachment)
    return _to_response(attachment)


@router.get("/{attachment_id}")
async def download_attachment(
    attachment_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    a = await db.get(Attachment, attachment_id)
    if not a:
        raise HTTPException(status_code=404, detail="Attachment not found")
    path = Path(a.stored_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="Underlying file missing")
    return FileResponse(path, media_type=a.mime_type, filename=a.filename)


@router.delete("/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_attachment(
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    a = await db.get(Attachment, attachment_id)
    if not a:
        raise HTTPException(status_code=404, detail="Attachment not found")
    parent_ticket_id = a.ticket_id
    filename = a.filename
    if a.comment_id is not None and parent_ticket_id is None:
        c = await db.get(Comment, a.comment_id)
        if c:
            parent_ticket_id = c.ticket_id

    with contextlib.suppress(OSError):
        Path(a.stored_path).unlink(missing_ok=True)

    await db.delete(a)
    await db.flush()

    if parent_ticket_id is not None:
        ticket = await db.get(Ticket, parent_ticket_id)
        if ticket is not None:
            await log_event(
                db,
                ticket=ticket,
                actor_id=current_user.id,
                kind="ATTACHMENT_DELETE",
                payload={"attachment_id": attachment_id, "filename": filename},
            )
    await db.commit()
