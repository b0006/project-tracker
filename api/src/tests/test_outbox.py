"""The mail outbox (AUTH-PL-03, D-13, D-14 with A4-A6): a message queued by a service is sent by
the worker through Resend with its stored idempotency key, and the row keeps no link or code.

Every Resend client here runs on `httpx.MockTransport` with a throwaway key: no test reaches
the network. Ticks are driven directly with a pinned clock (ADR 0013).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.resend_client import ResendClient
from src.models import OutboundEmail
from src.services import email_service
from src.worker import loop

from .test_reports import _travel

KEY = "re_test_only_not_real"
NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
URL = "https://ulbi.soadap.com/signin/link#tok-123"
CODE = "042917"

Handler = Callable[[httpx.Request], httpx.Response]


class Recorder:
    """A MockTransport handler that remembers every request it saw."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.handler(request)


def mailer(handler: Handler) -> tuple[ResendClient, Recorder]:
    rec = Recorder(handler)
    return ResendClient(KEY, transport=httpx.MockTransport(rec)), rec


@pytest.fixture
def heartbeat(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "worker.heartbeat"
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(path))
    return path


@pytest.fixture
def resend_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "resend")
    monkeypatch.setattr(settings, "RESEND_API_KEY", KEY)


async def _queue_login(
    *, now: datetime = NOW, to: str = "alice@example.com", expires_at: datetime | None = None
) -> int:
    subject, text, html = email_service.login_link_message(URL, CODE)
    async with SessionLocal() as db:
        row = await email_service.queue(
            db,
            kind="login_link",
            to_email=to,
            subject=subject,
            body_text=text,
            body_html=html,
            expires_at=expires_at if expires_at is not None else now + timedelta(minutes=15),
            now=now,
        )
        await db.commit()
        return row.id


async def _row(row_id: int) -> OutboundEmail:
    async with SessionLocal() as db:
        row = await db.get(OutboundEmail, row_id)
        assert row is not None
        return row


# ── tracer: queue → one tick → Resend → sent, bodies gone ───────────────────────────────────


async def test_a_queued_sign_in_mail_is_sent_by_one_tick_and_leaves_no_body(
    heartbeat, resend_backend
):
    row_id = await _queue_login()
    stored_key = (await _row(row_id)).idempotency_key
    assert stored_key.startswith("outbound-") and len(stored_key) == len("outbound-") + 32

    client, rec = mailer(lambda request: httpx.Response(200, json={"id": "abc"}))
    with _travel(NOW):
        result = await loop.tick(
            now=NOW, session_factory=SessionLocal, client=None, stop=asyncio.Event(), mailer=client
        )
    await client.aclose()
    assert result.ok is True

    assert len(rec.requests) == 1
    req = rec.requests[0]
    assert req.method == "POST"
    assert str(req.url) == "https://api.resend.com/emails"
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert req.headers["User-Agent"] == "ulbi-tracker"
    assert req.headers["Idempotency-Key"] == stored_key
    assert req.headers["Content-Type"] == "application/json"
    body = json.loads(req.content)
    assert body["from"] == "Ulbi Tracker <noreply@ulbi.soadap.com>"
    assert body["to"] == ["alice@example.com"]
    assert body["subject"] == "Your sign-in link for Ulbi Tracker"
    assert URL in body["text"] and CODE in body["text"]
    assert "Or enter this code: 042917" in body["text"]
    assert CODE in body["html"] and "<a href=" in body["html"]

    row = await _row(row_id)
    assert row.status == "sent"
    assert row.provider_id == "abc"
    assert row.sent_at is not None
    assert row.attempts == 1
    assert row.body_text is None and row.body_html is None
