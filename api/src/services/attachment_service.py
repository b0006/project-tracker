"""Attachment uploads: store under /data/attachments/ by UUID, stream back auth-gated."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..models import Attachment, Ticket, User

# Strip any path separators and non-basic chars from the original filename before storing.
# (The real path is UUID-named; we only keep the original for the Content-Disposition header.)
_SAFE_FILENAME = re.compile(r"[^\w.\-]+")


def _sanitize_filename(name: str) -> str:
    return _SAFE_FILENAME.sub("_", Path(name).name)[:250] or "file"


async def save_upload(
    db: AsyncSession,
    *,
    uploader: User,
    upload: UploadFile,
    ticket_id: Optional[int] = None,
    comment_id: Optional[int] = None,
) -> Attachment:
    if ticket_id is None and comment_id is None:
        raise HTTPException(status_code=400, detail="ticket_id or comment_id is required")

    data = await upload.read()
    size = len(data)
    if size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload")
    if size > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_BYTES} bytes",
        )

    # Validate referenced parents exist (comment's ticket is resolved by caller when building event)
    if ticket_id is not None:
        ticket = await db.get(Ticket, ticket_id)
        if not ticket:
            raise HTTPException(status_code=404, detail="Ticket not found")

    # Write to disk under a UUID-named file; the original filename is metadata only.
    Path(settings.ATTACHMENTS_DIR).mkdir(parents=True, exist_ok=True)
    suffix = Path(upload.filename or "").suffix[:10]
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    stored_path = Path(settings.ATTACHMENTS_DIR) / stored_name
    stored_path.write_bytes(data)

    attachment = Attachment(
        ticket_id=ticket_id,
        comment_id=comment_id,
        uploader_id=uploader.id,
        filename=_sanitize_filename(upload.filename or "file"),
        stored_path=str(stored_path),
        mime_type=upload.content_type or "application/octet-stream",
        size_bytes=size,
    )
    db.add(attachment)
    await db.flush()
    return attachment
