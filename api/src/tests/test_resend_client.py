"""The Resend client (AUTH-PL-03, D-14, RESEARCH Pitfall 4).

Every client here runs on `httpx.MockTransport` with a throwaway key: no test reaches the
network. The tests prove the key travels only in the `Authorization` header and never shows up
in the client's repr or in anything the client returns.
"""

from __future__ import annotations

import json

import httpx
import pytest

from src.core.config import settings
from src.integrations.resend_client import (
    API_URL,
    TIMEOUT_SECONDS,
    USER_AGENT,
    OutboundMessage,
    ResendClient,
    classify,
)

from .test_outbox import KEY, Recorder

MSG = OutboundMessage(
    id=7,
    to_email="bob@example.com",
    subject="Your sign-in link for Ulbi Tracker",
    body_text="text part",
    body_html="<p>html part</p>",
    idempotency_key="outbound-0123456789abcdef0123456789abcdef",
)


async def test_one_send_carries_the_headers_and_the_body():
    rec = Recorder(lambda request: httpx.Response(200, json={"id": "re-1"}))
    client = ResendClient(KEY, transport=httpx.MockTransport(rec))
    try:
        result = await client.send(MSG)
    finally:
        await client.aclose()
    assert (result.outcome, result.provider_id, result.error) == ("sent", "re-1", "")
    assert API_URL == "https://api.resend.com" and TIMEOUT_SECONDS == 10.0
    [req] = rec.requests
    assert req.method == "POST" and req.url.path == "/emails"
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert req.headers["User-Agent"] == USER_AGENT == "ulbi-tracker"
    assert req.headers["Idempotency-Key"] == MSG.idempotency_key
    assert req.headers["Content-Type"] == "application/json"
    assert KEY not in str(req.url)
    assert json.loads(req.content) == {
        "from": "Ulbi Tracker <noreply@tracker.planktonic.app>",
        "to": ["bob@example.com"],
        "subject": "Your sign-in link for Ulbi Tracker",
        "text": "text part",
        "html": "<p>html part</p>",
    }


async def test_repr_never_shows_the_key():
    client = ResendClient(KEY, transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    try:
        assert repr(client) == "ResendClient()"
        assert KEY not in repr(client) and KEY not in str(client)
        assert "bob@example.com" not in repr(MSG) and "text part" not in repr(MSG)
    finally:
        await client.aclose()


# ── classification (RESEARCH Pitfall 4) ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("status", "name", "outcome"),
    [
        (200, None, "sent"),
        (400, "validation_error", "permanent"),
        (401, "missing_api_key", "hold"),
        (401, "restricted_api_key", "hold"),
        (403, "invalid_api_key", "hold"),
        (403, "invalid_permission", "hold"),
        (403, "validation_error", "hold"),  # the sender domain is not verified yet
        (422, "invalid_from_address", "hold"),
        (409, "invalid_idempotent_request", "permanent"),
        (422, "invalid_parameter", "permanent"),
        (409, "concurrent_idempotent_requests", "retry"),
        (429, "rate_limit_exceeded", "throttled"),
        (500, "application_error", "retry"),
        (503, "service_unavailable", "retry"),
        (429, "daily_quota_exceeded", "quota"),
        (429, "monthly_quota_exceeded", "quota"),
    ],
)
async def test_classify_maps_every_answer(status, name, outcome):
    leak = f"bob@example.com {KEY} provider message"

    def handler(request: httpx.Request) -> httpx.Response:
        if status == 200:
            return httpx.Response(200, json={"id": "re-2"})
        return httpx.Response(status, json={"statusCode": status, "name": name, "message": leak})

    client = ResendClient(KEY, transport=httpx.MockTransport(handler))
    try:
        result = await client.send(MSG)
    finally:
        await client.aclose()
    assert result.outcome == outcome
    if outcome == "sent":
        assert (result.provider_id, result.error) == ("re-2", "")
    else:
        assert result.provider_id is None
        assert result.error == name  # the provider's name only, never its message
        assert KEY not in result.error and "bob@" not in result.error


@pytest.mark.parametrize(
    ("status", "content", "outcome", "error"),
    [
        (503, b"<html>bad gateway</html>", "retry", "http_503"),
        (429, b"slow down", "retry", "http_429"),
        (418, b"teapot", "permanent", "http_418"),
        (401, b"unauthorized", "hold", "http_401"),
        (400, b'{"name": "Not A Code With ' + KEY.encode() + b'"}', "permanent", "http_400"),
    ],
)
def test_a_body_that_is_not_usable_json_falls_back_to_the_status(status, content, outcome, error):
    result = classify(httpx.Response(status, content=content))
    assert (result.outcome, result.error) == (outcome, error)


async def test_a_timeout_or_a_transport_error_is_retried():
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout(f"timed out {KEY}", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"refused {KEY}", request=request)

    for handler, code in ((timeout, "timeout"), (refused, "transport")):
        client = ResendClient(KEY, transport=httpx.MockTransport(handler))
        try:
            result = await client.send(MSG)
        finally:
            await client.aclose()
        assert (result.outcome, result.provider_id, result.error) == ("retry", None, code)


async def test_maybe_yields_none_without_a_key(monkeypatch):
    monkeypatch.setattr(settings, "RESEND_API_KEY", "   ")
    async with ResendClient.maybe(settings) as client:
        assert client is None
    monkeypatch.setattr(settings, "RESEND_API_KEY", KEY)
    async with ResendClient.maybe(
        settings, transport=httpx.MockTransport(lambda r: httpx.Response(200))
    ) as client:
        assert isinstance(client, ResendClient)
