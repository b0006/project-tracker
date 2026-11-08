"""The Resend client (AUTH-PL-03, D-14, RESEARCH Pitfall 4).

Every client here runs on `httpx.MockTransport` with a throwaway key: no test reaches the
network. The tests prove the key travels only in the `Authorization` header and never shows up
in the client's repr or in anything the client returns.
"""

from __future__ import annotations

import json

import httpx

from src.integrations.resend_client import (
    API_URL,
    TIMEOUT_SECONDS,
    USER_AGENT,
    OutboundMessage,
    ResendClient,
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
        "from": "Ulbi Tracker <noreply@ulbi.soadap.com>",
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
