"""Attachment uploads: store under /data/attachments/ by UUID, stream back auth-gated.

Serving policy (SEC-03, D-20..D-22): the type of an attachment is detected from its magic bytes,
never taken from the client. Only the raster images in `INLINE_ALLOWLIST` are ever served inline;
everything else (SVG, HTML, XML, PDF, ...) downloads as `application/octet-stream` with
`Content-Disposition: attachment`, so no uploaded file can run script on the tracker origin.
Rows written before this rule may carry a client-claimed `mime_type`; `safe_mime` re-sniffs the
stored file at read time, so no data migration is needed and the column is never trusted.
"""

from __future__ import annotations

import contextlib
import re
import urllib.parse
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.errors import BadRequestError
from ..models import Attachment, Comment, Ticket, User
from ..schemas import AttachmentResponse

OCTET_STREAM = "application/octet-stream"

# The only types a browser may render from an attachment URL. SVG is deliberately absent: it is
# an XML document that can carry script.
INLINE_ALLOWLIST = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})

_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)
_SNIFF_BYTES = 16


def sniff_mime(head: bytes) -> str:
    """Detect an allowlisted image type from the first bytes of a file; anything else is binary."""
    for sig, mime in _SIGNATURES:
        if head.startswith(sig):
            return mime
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return OCTET_STREAM


def safe_mime(a: Attachment) -> str:
    """The type to serve for `a`, re-sniffed from the stored file (old rows may carry a lie)."""
    try:
        with open(a.stored_path, "rb") as f:
            return sniff_mime(f.read(_SNIFF_BYTES))
    except OSError:
        return OCTET_STREAM


def content_disposition(kind: str, filename: str) -> str:
    """RFC 6266 header value with an ASCII fallback plus the RFC 5987 UTF-8 `filename*`."""
    # Printable ASCII only, minus quotes and backslashes: nothing can end the quoted string or
    # inject a header line, whatever an old row's filename holds.
    fallback = "".join(c for c in filename if " " <= c <= "~" and c not in '"\\') or "file"
    encoded = urllib.parse.quote(filename, safe="")
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{encoded}"


def attachment_to_response(a: Attachment) -> AttachmentResponse:
    return AttachmentResponse(
        id=a.id,
        ticket_id=a.ticket_id,
        comment_id=a.comment_id,
        uploader_id=a.uploader_id,
        filename=a.filename,
        mime_type=safe_mime(a),
        size_bytes=a.size_bytes,
        url=f"/api/v1/attachments/{a.id}",
        created_at=a.created_at,
    )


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
    ticket_id: int | None = None,
    comment_id: int | None = None,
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
    if comment_id is not None:
        comment = await db.get(Comment, comment_id)
        if not comment:
            raise HTTPException(status_code=404, detail="Comment not found")
        # WR-06: both parents given must agree, or the file would be listed on one ticket and
        # its history logged on another. Checked here so every adapter (REST, a future MCP tool)
        # gets it.
        if ticket_id is not None and ticket_id != comment.ticket_id:
            raise BadRequestError("bad_request", "That comment belongs to another ticket.")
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
        # Sniffed from the bytes; the client's claimed content_type is never stored (D-20).
        mime_type=sniff_mime(data[:_SNIFF_BYTES]),
        size_bytes=size,
    )
    db.add(attachment)
    try:
        await db.flush()
    except BaseException:
        # WR-05: no row, so no file either.
        with contextlib.suppress(OSError):
            stored_path.unlink(missing_ok=True)
        raise
    return attachment
