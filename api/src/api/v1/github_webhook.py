"""POST /api/v1/github/webhook: the receiver for the org's GitHub webhook (GH-01, D-08, D-09).

Public by necessity (GitHub cannot log in), so it trusts nothing but the HMAC GitHub computes
with the shared `GITHUB_WEBHOOK_SECRET`, and it is built to be boring to abuse:
- fail closed: with no secret configured every request is 503 `webhook_disabled`, before the
  body is even read;
- bodies are capped at 5 MB, by Content-Length and again while streaming (413);
- the signature (`X-Hub-Signature-256: sha256=<hex>`) is checked with `hmac.compare_digest` over
  the exact raw bytes read, never over re-serialized JSON (RESEARCH Pitfall 1: GitHub signs its
  compact JSON). A forged request costs one HMAC and gets 401 before any parse or DB write, so
  an unauthenticated caller only ever sees 503 / 413 / 401; the content type and the delivery
  headers are checked after the signature;
- a verified delivery is stored once in the `github_deliveries` inbox, keyed by
  `X-GitHub-Delivery` (a redelivery answers `duplicate`), in one short transaction, and answered
  202 straight away. The worker (04-05) does the actual work; nothing here parses PRs;
- no rate limit (no `@limiter.limit`): forged requests are cheap to refuse and GitHub's own
  bursts must never be dropped;
- nothing from the request is logged verbatim: only the validated delivery id and event, or a
  cleaned single-line reason. Never the payload, the signature or the secret;
- the route is hidden from the OpenAPI schema, so it stays out of the generated client.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.errors import (
    InvalidSignatureError,
    PayloadTooLargeError,
    ServiceUnavailableError,
    UnsupportedMediaTypeError,
)
from ...services import github_service
from ...services.github_service import InvalidDeliveryError

router = APIRouter()
logger = logging.getLogger("tracker.github")

MAX_WEBHOOK_BYTES = 5 * 1024 * 1024
_GUID_RE = re.compile(r"^[0-9a-fA-F-]{8,64}$")
_EVENT_RE = re.compile(r"^[a-z_]{1,64}$")
_LOG_MAX = 80


def _clean(value: str | None) -> str:
    """A short single-line string: no control characters can forge extra log lines."""
    if not value:
        return "-"
    return "".join(c if c.isprintable() else "?" for c in value[:_LOG_MAX]) or "-"


async def _read_capped(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError:
            raise InvalidDeliveryError(detail="Bad Content-Length.") from None
        if size > MAX_WEBHOOK_BYTES:
            raise PayloadTooLargeError()
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_WEBHOOK_BYTES:
            raise PayloadTooLargeError()
    return bytes(buf)


def _signature_ok(secret: str, raw: bytes, given: str | None) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    # Compare bytes: compare_digest refuses non-ASCII str, and a header is attacker text.
    return hmac.compare_digest(expected.encode(), (given or "").encode("utf-8", "replace"))


@router.post("/github/webhook", status_code=202, include_in_schema=False)
async def github_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    # `get_db` opens the session lazily: BEGIN IMMEDIATE runs only at `enqueue`, after the HMAC.
    secret = settings.GITHUB_WEBHOOK_SECRET
    if not secret:
        raise ServiceUnavailableError(
            "webhook_disabled", "The GitHub webhook is not configured on this server."
        )

    raw = await _read_capped(request)
    if not _signature_ok(secret, raw, request.headers.get("x-hub-signature-256")):
        logger.warning(
            "github webhook refused: invalid_signature delivery=%s",
            _clean(request.headers.get("x-github-delivery")),
        )
        raise InvalidSignatureError()

    ctype = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if ctype != "application/json":
        raise UnsupportedMediaTypeError(
            detail="Set the webhook's content type to application/json."
        )

    delivery_id = request.headers.get("x-github-delivery", "")
    event = request.headers.get("x-github-event", "")
    if not _GUID_RE.match(delivery_id) or not _EVENT_RE.match(event):
        raise InvalidDeliveryError(detail="Missing or malformed GitHub delivery headers.")

    row = github_service.inbox_row(
        event=event, delivery_id=delivery_id, raw=raw, org=settings.GITHUB_ORG
    )
    stored = await github_service.enqueue(db, row)
    await db.commit()
    # `queued` (the worker will apply it), `ignored` (kept as a payload-less row: ping, an
    # unhandled event, another org) or `duplicate` (that delivery id is already stored).
    kept = "queued" if row["status"] == "pending" else "ignored"
    answer = kept if stored else "duplicate"
    logger.info("github delivery %s event=%s %s", delivery_id, event, answer)
    return JSONResponse({"status": answer}, status_code=202)
