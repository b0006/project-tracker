"""The capped, depth-checked body reader for the lead's file imports (WR-04 of Phase 5.2).

`POST /roadmap/import` and `POST /tz/import` read their body by hand, so a member is refused
before anything is read and a large body is refused before it is held in memory or parsed:
`Content-Length` first, then a running count while streaming. Both imports share this module,
so they refuse the same way: one request cap (`MAX_IMPORT_REQUEST_BYTES`, the 2 MB file cap
plus `ENVELOPE_BYTES` for `{"document": …, "apply": …}`) and one 413 wording
(`request_too_large_detail`); each passes only its error code and file wording. The handler
calls `require_lead` and ends the sign-in read transaction before it calls `read_capped_body`;
the service then measures the document itself against the 2 MB cap, so only the file counts
there.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError

from ...core.errors import PayloadTooLargeError, UnprocessableError
from ...services import roadmap_service

# The real roadmap file nests 5 levels deep; anything far deeper is refused before any
# recursive walk.
IMPORT_JSON_DEPTH = 32
# Room for the `{"document": …, "apply": …}` envelope around the 2 MB file.
ENVELOPE_BYTES = 4096
MAX_IMPORT_REQUEST_BYTES = roadmap_service.MAX_DOCUMENT_BYTES + ENVELOPE_BYTES


def request_too_large_detail(file_cap: str) -> str:
    """The 413 for a request over `MAX_IMPORT_REQUEST_BYTES`. It measures the request as sent
    (pretty-printed or not), so it says so; `file_cap` names the cap, e.g. "roadmap file cap"."""
    cap = roadmap_service.MAX_DOCUMENT_BYTES
    return (
        f"The request is over {MAX_IMPORT_REQUEST_BYTES:,} bytes: the {cap // (1024 * 1024)} MB "
        f"{file_cap} ({cap:,} bytes) plus {ENVELOPE_BYTES // 1024} KB for the request envelope. "
        "Send the file as compact JSON."
    )


async def read_capped_body(request: Request, *, max_bytes: int, too_large_detail: str) -> bytes:
    """The raw request body, or 413 `payload_too_large` once it is over `max_bytes`: a declared
    `Content-Length` over the cap is refused before anything is read, and a running count stops
    a chunked or under-declared upload as soon as it passes the cap."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        raise PayloadTooLargeError("payload_too_large", too_large_detail)
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise PayloadTooLargeError("payload_too_large", too_large_detail)
    return bytes(buf)


def too_deep(value: Any) -> bool:
    """True when `value` nests deeper than `IMPORT_JSON_DEPTH` (an iterative walk)."""
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if depth > IMPORT_JSON_DEPTH:
            return True
        if isinstance(item, dict):
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            stack.extend((v, depth + 1) for v in item)
    return False


def _not_json(code: str, detail: str, message: str) -> UnprocessableError:
    return UnprocessableError(
        code, detail, extra={"errors": [{"path": "document", "message": message}]}
    )


def parse_import_envelope[M: BaseModel](raw: bytes, model: type[M], *, code: str, detail: str) -> M:
    """The request body as `model`: not JSON, or nested too deep, is 422 `code` with `detail` and
    one error at `document`; a body the envelope model refuses (no `document`, an `apply` that is
    not a JSON boolean: both envelopes type it `StrictBool`, so `"yes"` or `1` never applies) is
    422 `invalid_input`, as FastAPI would answer."""
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):  # bad JSON, bad UTF-8, or nesting the parser refuses
        raise _not_json(code, detail, "The request body is not JSON.") from None
    if too_deep(body):
        raise _not_json(code, detail, f"The JSON nests deeper than {IMPORT_JSON_DEPTH} levels.")
    try:
        return model.model_validate(body)
    except ValidationError as e:
        raise RequestValidationError(
            [{**err, "loc": ("body", *err["loc"])} for err in e.errors(include_input=False)]
        ) from None
