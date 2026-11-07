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
from ...services.attachment_service import (
    INLINE_ALLOWLIST,
    OCTET_STREAM,
    attachment_to_response,
    content_disposition,
    safe_mime,
    save_upload,
)
from ...services.event_logger import log_event

router = APIRouter()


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

    # WR-05: the file is already on disk. If the event or the commit fails, the row is rolled
    # back, so remove the file too instead of leaving an orphan.
    try:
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
    except BaseException:
        with contextlib.suppress(OSError):
            Path(attachment.stored_path).unlink(missing_ok=True)
        raise
    await db.refresh(attachment)
    return attachment_to_response(attachment)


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

    # Serve by the sniffed type, never by the stored claim (old rows may lie). Only allowlisted
    # raster images render inline; everything else is an opaque download (SEC-03, D-21).
    mime = safe_mime(a)
    inline = mime in INLINE_ALLOWLIST
    headers = {
        # Explicit header: FileResponse only setdefault()s Content-Disposition, so this one wins.
        "Content-Disposition": content_disposition(
            "inline" if inline else "attachment", a.filename
        ),
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'",
        "Cache-Control": "private, no-store",
    }
    # End the transaction before streaming: under BEGIN IMMEDIATE the session holds the SQLite
    # write lock, and the get_db dependency only closes after the whole file is sent (Pitfall 3).
    await db.rollback()
    return FileResponse(path, media_type=mime if inline else OCTET_STREAM, headers=headers)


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

    stored = a.stored_path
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
    # WR-05: unlink only after the commit. If the transaction fails, the row and its file both
    # survive; a failed unlink leaves an orphan file, which is harmless.
    with contextlib.suppress(OSError):
        Path(stored).unlink(missing_ok=True)
