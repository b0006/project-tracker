"""POST /api/v1/csp-report: the sink for the SPA's Content-Security-Policy violation reports.

Public by necessity (browsers send reports without credentials), so it is built to be boring to
abuse (SEC-04, D-24, Pitfall 10):
- bodies are capped at 8192 bytes, by Content-Length and again while streaming;
- requests are rate-limited per client address (`CSP_REPORT_RATE_LIMIT`, checked first) and for
  all clients together (`CSP_REPORT_GLOBAL_RATE_LIMIT`), so the sink cannot flood the api's
  rotated logs (WR-07) and one client cannot use up the shared budget on its own (WR-30);
- nothing is stored; at most ONE WARNING line per request on the `tracker.csp` logger: the first
  violation's directive, blocked URI and document *path*, each truncated to 200 characters, plus
  `count=N` when the request held more. The raw body (which can hold script samples and full
  URLs) is never logged;
- the route is hidden from the OpenAPI schema, so it stays out of the generated client.

Accepts the legacy `report-uri` shape (`application/csp-report`, `{"csp-report": {...}}`) and the
Reporting API shape (`application/reports+json`, a list of `{"type", "body": {...}}`).
"""

from __future__ import annotations

import json
import logging
import urllib.parse
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from ...core.config import settings
from .auth import limiter

router = APIRouter()
logger = logging.getLogger("tracker.csp")

MAX_REPORT_BYTES = 8192
_FIELD_MAX = 200
_MAX_REPORTS_PER_REQUEST = 10
_ACCEPTED_TYPES = frozenset(
    {"application/csp-report", "application/reports+json", "application/json"}
)


def _clean(value: Any) -> str:
    """A short single-line string: no control characters can forge extra log lines."""
    if value is None:
        return "-"
    text = value if isinstance(value, str) else str(value)
    text = "".join(c if c.isprintable() else "?" for c in text[:_FIELD_MAX])
    return text or "-"


def _path_only(url: Any) -> str:
    if not isinstance(url, str):
        return _clean(url)
    try:
        return _clean(urllib.parse.urlsplit(url).path)
    except ValueError:
        return "-"


def _violations(payload: Any) -> list[tuple[Any, Any, Any]]:
    """(directive, blocked, document) triples from either report shape; unknown shapes yield none."""
    out: list[tuple[Any, Any, Any]] = []
    if isinstance(payload, dict) and isinstance(payload.get("csp-report"), dict):
        r = payload["csp-report"]
        directive = r.get("effective-directive") or r.get("violated-directive")
        out.append((directive, r.get("blocked-uri"), r.get("document-uri")))
    elif isinstance(payload, list):
        for item in payload[:_MAX_REPORTS_PER_REQUEST]:
            body = item.get("body") if isinstance(item, dict) else None
            if isinstance(body, dict):
                out.append(
                    (
                        body.get("effectiveDirective"),
                        body.get("blockedURL"),
                        body.get("documentURL"),
                    )
                )
    return out


async def _read_capped(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > MAX_REPORT_BYTES:
                raise HTTPException(status_code=413, detail="Report too large")
        except ValueError:
            raise HTTPException(status_code=400, detail="Bad Content-Length") from None
    buf = bytearray()
    async for chunk in request.stream():
        buf.extend(chunk)
        if len(buf) > MAX_REPORT_BYTES:
            raise HTTPException(status_code=413, detail="Report too large")
    return bytes(buf)


def _global_key() -> str:
    """One bucket for every client. slowapi calls a key function without the request when its
    signature has no `request` parameter."""
    return "csp-report-global"


# Order matters (WR-30). slowapi appends static limits bottom-up and evaluates them in that order,
# stopping at the first one that fails, but every limit checked before the failure has already
# been counted. So the per-address limit sits closest to the function and runs FIRST: a client
# over its own budget is refused before it can take a slot from the shared bucket, and draining
# the global 300/hour takes at least five addresses (60/hour each).
@router.post("/csp-report", status_code=204, include_in_schema=False)
@limiter.limit(settings.CSP_REPORT_GLOBAL_RATE_LIMIT, key_func=_global_key)  # evaluated second
@limiter.limit(settings.CSP_REPORT_RATE_LIMIT)  # evaluated first
async def csp_report(request: Request) -> Response:
    ctype = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if ctype not in _ACCEPTED_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported report type")

    raw = await _read_capped(request)
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        logger.warning("csp report: malformed")
        return Response(status_code=204)

    violations = _violations(payload)
    if not violations:
        logger.warning("csp report: malformed")
        return Response(status_code=204)
    directive, blocked, document = violations[0]
    more = f" count={len(violations)}" if len(violations) > 1 else ""
    logger.warning(
        "csp violation directive=%s blocked=%s document=%s%s",
        _clean(directive),
        _clean(blocked),
        _path_only(document),
        more,
    )
    return Response(status_code=204)
