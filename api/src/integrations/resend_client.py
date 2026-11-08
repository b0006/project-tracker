"""A small Resend client for the mail outbox (AUTH-PL-03, D-14, A4-A6).

It does one thing: `POST https://api.resend.com/emails` for a message the worker has already
claimed. Only the worker calls it, with no database session open (CLAUDE.md network rule).

The key (`RESEND_API_KEY`) travels only in the `Authorization` header. It is never put in a URL,
logged, stored or echoed, and `repr(client)` does not show it. A send never raises for an HTTP
answer: `send` returns a `SendResult` whose `error` is a short code built from the HTTP status
and the provider's error `name` only (`http_503`, `rate_limit_exceeded`,
`daily_quota_exceeded`, `validation_error`, `transport`). Resend's `message` text and the
request are never kept, so nothing of the address, the body or the key reaches `last_error`.

Classification (RESEARCH Pitfall 4): 2xx is `sent` with the JSON `id`; a transport error or a
timeout, any 5xx and 409 `concurrent_idempotent_requests` are `retry`; 429
`rate_limit_exceeded` is `throttled` (our own pacing: the attempt is returned); 429 with a name
ending `_quota_exceeded` is `quota` (wait for 00:00 UTC). Every 401 and 403, and the
configuration names below on any 4xx, are `hold` (HI-01): a missing, revoked or restricted key
or a sender domain that is not verified yet is a fault of the setup, not of the message, so the
row keeps its body and waits until the setup is fixed or the link expires. Every other 4xx is
`permanent`. A body that is not JSON (or has no usable `name`) falls back to the status alone,
so an unnamed 429 retries with backoff (assumption A3).

Use `ResendClient.maybe(settings)`: it yields `None` without a key. This module imports nothing
from the app beyond `settings`.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import httpx

from ..core.config import settings

if TYPE_CHECKING:
    from ..core.config import Settings

API_URL = "https://api.resend.com"
USER_AGENT = "ulbi-tracker"
TIMEOUT_SECONDS = 10.0

# Provider error names look like `rate_limit_exceeded`; anything else is not trusted as a code.
_ERROR_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_PROVIDER_ID_MAX = 100

Outcome = Literal["sent", "retry", "throttled", "quota", "hold", "permanent"]

# Resend's names for a fault in the account setup rather than in the message (HI-01).
_HOLD_NAMES = frozenset(
    {
        "missing_api_key",
        "invalid_api_key",
        "restricted_api_key",
        "invalid_access",
        "invalid_from_address",
    }
)


@dataclass(frozen=True)
class OutboundMessage:
    """Plain values of one claimed outbox row: no ORM object leaves the claim session."""

    id: int
    to_email: str
    subject: str
    body_text: str
    body_html: str | None
    idempotency_key: str

    def __repr__(self) -> str:  # never the address or the body (they hold a live link)
        return f"OutboundMessage(id={self.id})"


@dataclass(frozen=True)
class SendResult:
    outcome: Outcome
    provider_id: str | None
    error: str


def _error_name(response: httpx.Response) -> str | None:
    try:
        data = response.json()
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    name = data.get("name")
    if isinstance(name, str) and _ERROR_NAME_RE.fullmatch(name):
        return name
    return None


def classify(response: httpx.Response) -> SendResult:
    """Turn Resend's answer into an outcome and a short, secret-free error code."""
    status = response.status_code
    if 200 <= status < 300:
        provider_id: str | None = None
        try:
            data = response.json()
        except ValueError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("id"), str):
            provider_id = data["id"][:_PROVIDER_ID_MAX]
        return SendResult("sent", provider_id, "")
    name = _error_name(response)
    code = name or f"http_{status}"
    if status >= 500:
        return SendResult("retry", None, code)
    if status in (401, 403) or (400 <= status < 500 and name in _HOLD_NAMES):
        return SendResult("hold", None, code)
    if status == 429:
        if name is not None and name.endswith("_quota_exceeded"):
            return SendResult("quota", None, code)
        if name == "rate_limit_exceeded":
            return SendResult("throttled", None, code)
        return SendResult("retry", None, code)
    if status == 409 and name == "concurrent_idempotent_requests":
        return SendResult("retry", None, code)
    if 400 <= status < 500:
        return SendResult("permanent", None, code)
    # 1xx / 3xx (redirects are never followed): unexpected, so back off and try again.
    return SendResult("retry", None, code)


class ResendClient:
    """One `httpx.AsyncClient` with the API key. Create it with `maybe(settings)` in app code;
    tests pass an `httpx.MockTransport`."""

    def __init__(self, key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        # httpx logs every request URL at INFO; keep it (and anything it may grow) out of the logs.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        self._http = httpx.AsyncClient(
            base_url=API_URL,
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            follow_redirects=False,
            headers={
                "Authorization": f"Bearer {key}",
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
            },
        )

    def __repr__(self) -> str:
        return "ResendClient()"

    @classmethod
    @asynccontextmanager
    async def maybe(
        cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None
    ) -> AsyncIterator[ResendClient | None]:
        """A client when `RESEND_API_KEY` is set, else `None` (D-14). Closed on exit."""
        key = (settings.RESEND_API_KEY or "").strip()
        if not key:
            yield None
            return
        client = cls(key, transport=transport)
        try:
            yield client
        finally:
            await client.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def send(self, msg: OutboundMessage) -> SendResult:
        body: dict[str, object] = {
            "from": settings.EMAIL_FROM,
            "to": [msg.to_email],
            "subject": msg.subject,
            "text": msg.body_text,
        }
        if msg.body_html is not None:
            body["html"] = msg.body_html
        try:
            response = await self._http.post(
                "/emails", json=body, headers={"Idempotency-Key": msg.idempotency_key}
            )
        except httpx.TimeoutException:
            return SendResult("retry", None, "timeout")
        except httpx.TransportError:
            # Nothing of the httpx exception travels on: it names the request.
            return SendResult("retry", None, "transport")
        return classify(response)
