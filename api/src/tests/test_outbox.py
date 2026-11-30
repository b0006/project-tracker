"""The mail outbox (AUTH-PL-03, D-13, D-14 with A4-A6): a message queued by a service is sent by
the worker through Resend with its stored idempotency key, and the row keeps no link or code.

Every Resend client here runs on `httpx.MockTransport` with a throwaway key: no test reaches
the network. Ticks are driven directly with a pinned clock (ADR 0013).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.integrations.resend_client import ResendClient
from src.models import OutboundEmail
from src.services import email_service
from src.worker import jobs, loop, outbox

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


@pytest.fixture(autouse=True)
def _fresh_budget_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(outbox, "_budget_warned_at", None)
    monkeypatch.setattr(outbox, "_reserve_logged_at", None)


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
    assert body["from"] == "Ulbi Tracker <noreply@tracker.planktonic.app>"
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


# ── helpers for driving the drain directly ──────────────────────────────────────────────────


async def _drain(at: datetime, client: ResendClient | None, factory=SessionLocal) -> int:
    with _travel(at):
        return await outbox.drain_outbox(factory, client=client, now=at, stop=asyncio.Event())


def _answer(status: int, data=None, *, content: bytes | None = None) -> Handler:
    if content is not None:
        return lambda request: httpx.Response(status, content=content)
    return lambda request: httpx.Response(status, json=data)


# ── retries, permanent failures, quota ──────────────────────────────────────────────────────


async def test_a_retryable_failure_backs_off_then_fails_at_five_attempts(resend_backend):
    row_id = await _queue_login(expires_at=NOW + timedelta(hours=2))
    client, rec = mailer(_answer(503, {"name": "service_unavailable", "message": "down"}))
    at = NOW
    waits = []
    for attempt in range(1, 5):
        assert await _drain(at, client) == 0
        row = await _row(row_id)
        assert (row.status, row.attempts, row.last_error) == (
            "pending",
            attempt,
            "service_unavailable",
        )
        waits.append(row.next_attempt_at - at)
        # Not due a second before the backoff ends: nothing is sent.
        assert await _drain(row.next_attempt_at - timedelta(seconds=1), client) == 0
        assert len(rec.requests) == attempt
        at = row.next_attempt_at
    assert waits == [
        timedelta(seconds=30),
        timedelta(minutes=2),
        timedelta(minutes=5),
        timedelta(minutes=15),
    ]
    assert await _drain(at, client) == 0
    await client.aclose()
    row = await _row(row_id)
    assert (row.status, row.attempts) == ("failed", 5)
    assert row.body_text is None and row.body_html is None
    assert len(rec.requests) == 5
    # Every attempt reused the one stored key.
    assert {r.headers["Idempotency-Key"] for r in rec.requests} == {row.idempotency_key}


async def test_a_permanent_failure_fails_at_once_with_the_code_only(resend_backend):
    row_id = await _queue_login()
    leak = f"alice@example.com is invalid for key {KEY}"
    client, rec = mailer(_answer(422, {"name": "invalid_parameter", "message": leak}))
    assert await _drain(NOW, client) == 0
    await client.aclose()
    row = await _row(row_id)
    assert (row.status, row.attempts, row.last_error) == ("failed", 1, "invalid_parameter")
    assert row.body_text is None and row.body_html is None
    assert len(rec.requests) == 1


async def test_a_quota_answer_waits_until_the_next_utc_midnight(resend_backend):
    row_id = await _queue_login(expires_at=NOW + timedelta(days=2))
    client, rec = mailer(_answer(429, {"name": "daily_quota_exceeded", "message": "x"}))
    assert await _drain(NOW, client) == 0
    row = await _row(row_id)
    assert row.status == "pending"
    assert row.next_attempt_at == datetime(2026, 11, 12, 0, 0, tzinfo=UTC)
    assert row.attempts == 0  # the provider's quota is not this message's fault
    assert row.last_error == "daily_quota_exceeded"
    assert await _drain(datetime(2026, 11, 11, 23, 59, tzinfo=UTC), client) == 0
    assert len(rec.requests) == 1
    await client.aclose()


@pytest.mark.parametrize(
    ("status", "name"),
    [(403, "validation_error"), (401, "restricted_api_key"), (403, "invalid_api_key")],
)
async def test_a_refused_key_or_domain_holds_the_queue_with_its_bodies(
    resend_backend, caplog: pytest.LogCaptureFixture, status: int, name: str
):
    # HI-01: a setup fault (a bad key, a domain not verified yet) must not burn the queue.
    first = await _queue_login(expires_at=NOW + timedelta(hours=48))
    second = await _queue_login(to="bob@example.com", expires_at=NOW + timedelta(hours=48))
    client, rec = mailer(_answer(status, {"name": name, "message": "x"}))
    with caplog.at_level("WARNING", logger="tracker.worker"):
        assert await _drain(NOW, client) == 0
    await client.aclose()
    assert len(rec.requests) == 1  # the drain stopped at the first refusal
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1 and "refused the key or the sender domain" in warnings[0].getMessage()
    for row_id in (first, second):
        row = await _row(row_id)
        assert (row.status, row.attempts) == ("pending", 0)
        assert row.body_text is not None and row.body_html is not None
    assert (await _row(first)).last_error == name
    assert (await _row(first)).next_attempt_at == NOW + email_service.HOLD_WAIT

    # The lead fixes the setup: both rows go out once the hold is over.
    client, rec = mailer(_answer(200, {"id": "ok"}))
    assert await _drain(NOW + email_service.HOLD_WAIT, client) == 2
    await client.aclose()
    assert (await _row(first)).status == (await _row(second)).status == "sent"


@pytest.mark.parametrize(
    "answer",
    [
        _answer(503, {"name": "service_unavailable"}),
        _answer(500, content=b"oops"),
        _answer(429, {"name": "daily_quota_exceeded"}),
        _answer(429, {"name": "rate_limit_exceeded"}),
    ],
)
async def test_a_provider_wide_answer_stops_the_tick_after_one_row(resend_backend, answer):
    # WR-03: an outage, the quota or the rate limit is the same for every row; the next rows
    # must not spend their attempts on it.
    first = await _queue_login(expires_at=NOW + timedelta(hours=2))
    second = await _queue_login(to="bob@example.com", expires_at=NOW + timedelta(hours=2))
    client, rec = mailer(answer)
    assert await _drain(NOW, client) == 0
    await client.aclose()
    assert len(rec.requests) == 1
    untouched = await _row(second)
    assert (untouched.status, untouched.attempts, untouched.last_error) == ("pending", 0, None)
    assert (await _row(first)).status == "pending"


async def test_resends_rate_limit_returns_the_attempt_and_waits_seconds(resend_backend):
    row_id = await _queue_login(expires_at=NOW + timedelta(hours=2))
    client, rec = mailer(_answer(429, {"name": "rate_limit_exceeded", "message": "x"}))
    many = email_service.MAX_ATTEMPTS + 2
    for _ in range(many):
        at = (await _row(row_id)).next_attempt_at
        assert await _drain(at, client) == 0
    await client.aclose()
    assert len(rec.requests) == many
    row = await _row(row_id)
    assert (row.status, row.attempts, row.last_error) == ("pending", 0, "rate_limit_exceeded")
    assert row.next_attempt_at - at == email_service.THROTTLE_WAIT


async def test_a_permanent_failure_does_not_stop_the_tick(resend_backend):
    first = await _queue_login()
    second = await _queue_login(to="bob@example.com")
    answers = iter([httpx.Response(422, json={"name": "invalid_parameter"})])
    client, rec = mailer(lambda request: next(answers, httpx.Response(200, json={"id": "ok"})))
    assert await _drain(NOW, client) == 1
    await client.aclose()
    assert len(rec.requests) == 2
    assert ((await _row(first)).status, (await _row(second)).status) == ("failed", "sent")


async def test_a_send_that_hangs_is_cut_off_as_a_whole(
    resend_backend, monkeypatch: pytest.MonkeyPatch
):
    # WR-02: httpx's timeout is per phase; asyncio.timeout bounds the whole send.
    monkeypatch.setattr(outbox, "SEND_TIMEOUT_SECONDS", 0.05)
    row_id = await _queue_login(expires_at=NOW + timedelta(hours=2))

    class Hanging:
        async def send(self, msg):
            await asyncio.sleep(5)

    assert await _drain(NOW, Hanging()) == 0
    row = await _row(row_id)
    assert (row.status, row.attempts, row.last_error) == ("pending", 1, "timeout")
    assert row.next_attempt_at == NOW + email_service.BACKOFF[0]


async def test_no_row_is_claimed_past_the_step_deadline(
    resend_backend, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "OUTBOX_STEP_DEADLINE_SECONDS", 20.0)
    ids = [await _queue_login(to=f"u{i}@example.com") for i in range(3)]
    # The deadline is read once, then before each claim: the first send "takes" 30 s.
    clock = iter([0.0, 0.0, 30.0, 30.0])
    monkeypatch.setattr(outbox, "_clock", lambda: next(clock))
    client, rec = mailer(_answer(200, {"id": "ok"}))
    assert await _drain(NOW, client) == 1
    await client.aclose()
    assert len(rec.requests) == 1
    assert [(await _row(i)).status for i in ids] == ["sent", "pending", "pending"]
    assert (await _row(ids[1])).attempts == 0


async def test_a_crash_between_claim_and_record_resends_with_the_same_key(
    resend_backend, monkeypatch: pytest.MonkeyPatch
):
    row_id = await _queue_login()
    client, rec = mailer(_answer(200, {"id": "first"}))
    real = email_service.record_result

    async def crashed(*args, **kwargs):  # the worker died before recording
        return None

    monkeypatch.setattr(email_service, "record_result", crashed)
    await _drain(NOW, client)
    row = await _row(row_id)
    assert (row.status, row.attempts) == ("pending", 1)
    assert row.next_attempt_at == NOW + email_service.CLAIM_LEASE
    assert row.body_text is not None

    monkeypatch.setattr(email_service, "record_result", real)
    assert await _drain(NOW + timedelta(minutes=1), client) == 0  # still leased
    assert len(rec.requests) == 1
    assert await _drain(NOW + email_service.CLAIM_LEASE, client) == 1
    await client.aclose()
    keys = [r.headers["Idempotency-Key"] for r in rec.requests]
    assert len(keys) == 2 and keys[0] == keys[1] == row.idempotency_key
    row = await _row(row_id)
    assert (row.status, row.attempts, row.provider_id) == ("sent", 2, "first")


async def test_a_crash_loop_stops_resending_after_five_claims(
    resend_backend, monkeypatch: pytest.MonkeyPatch
):
    # WR-06: a worker that dies between the claim and the record every time must not resend
    # forever; the claim-side `too_many_attempts` guard is the only thing that ends it.
    row_id = await _queue_login(expires_at=NOW + timedelta(hours=2))
    client, rec = mailer(_answer(200, {"id": "lost"}))

    async def crashed(*args, **kwargs):
        return None

    monkeypatch.setattr(email_service, "record_result", crashed)
    for k in range(email_service.MAX_ATTEMPTS):
        await _drain(NOW + k * email_service.CLAIM_LEASE, client)
        assert len(rec.requests) == k + 1
    row = await _row(row_id)
    assert (row.status, row.attempts) == ("pending", email_service.MAX_ATTEMPTS)

    await _drain(NOW + email_service.MAX_ATTEMPTS * email_service.CLAIM_LEASE, client)
    await client.aclose()
    assert len(rec.requests) == email_service.MAX_ATTEMPTS  # no sixth send
    assert {r.headers["Idempotency-Key"] for r in rec.requests} == {row.idempotency_key}
    row = await _row(row_id)
    assert (row.status, row.last_error) == ("failed", "too_many_attempts")
    assert row.body_text is None and row.body_html is None


async def test_a_row_without_expiry_is_never_held_forever(resend_backend):
    # IN-07: quota, hold and throttled return the attempt; without an `expires_at` nothing else
    # would ever end the cycle, so past a week such an answer fails the row.
    subject, text, html = email_service.verify_email_message(URL)
    async with SessionLocal() as db:
        row = await email_service.queue(
            db,
            kind="verify_email",
            to_email="alice@example.com",
            subject=subject,
            body_text=text,
            body_html=html,
            expires_at=None,
            now=NOW,
        )
        await db.commit()
        row_id = row.id
    client, _rec = mailer(_answer(429, {"name": "daily_quota_exceeded"}))
    assert await _drain(NOW + timedelta(days=6), client) == 0
    assert (await _row(row_id)).status == "pending"  # not expiring: it waits
    assert await _drain(NOW + timedelta(days=7), client) == 0
    await client.aclose()
    row = await _row(row_id)
    assert (row.status, row.last_error) == ("failed", "daily_quota_exceeded")
    assert row.body_text is None and row.body_html is None


# ── expiry and the daily budget ─────────────────────────────────────────────────────────────


async def test_an_expired_row_is_failed_and_never_sent(resend_backend):
    row_id = await _queue_login(
        now=NOW - timedelta(minutes=20), expires_at=NOW - timedelta(minutes=5)
    )
    client, rec = mailer(_answer(200, {"id": "never"}))
    assert await _drain(NOW, client) == 0
    await client.aclose()
    assert rec.requests == []
    row = await _row(row_id)
    assert (row.status, row.last_error) == ("failed", "expired")
    assert row.body_text is None and row.body_html is None


async def test_nothing_is_sent_once_the_daily_budget_is_used(
    resend_backend, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setattr(settings, "EMAIL_SEND_DAILY_BUDGET", 2)
    async with SessionLocal() as db:
        for i in range(2):
            db.add(
                OutboundEmail(
                    kind="login_link",
                    to_email=f"old{i}@example.com",
                    subject="s",
                    status="sent",
                    attempts=1,
                    idempotency_key=f"outbound-old-{i}",
                    created_at=NOW - timedelta(hours=3),
                    next_attempt_at=NOW - timedelta(hours=3),
                    sent_at=NOW - timedelta(hours=2),
                )
            )
        await db.commit()
    row_id = await _queue_login(expires_at=NOW + timedelta(days=2))
    client, rec = mailer(_answer(200, {"id": "x"}))
    with caplog.at_level("WARNING", logger="tracker.worker"):
        assert await _drain(NOW, client) == 0
    assert rec.requests == []
    assert (await _row(row_id)).status == "pending"
    assert [r for r in caplog.records if "budget" in r.getMessage()] != []

    # IN-04: one WARNING an hour at most while the budget stays spent; INFO in between.
    caplog.clear()
    with caplog.at_level("INFO", logger="tracker.worker"):
        for minutes in (1, 30, 59, 60):
            assert await _drain(NOW + timedelta(minutes=minutes), client) == 0
    levels = [r.levelname for r in caplog.records if "budget" in r.getMessage()]
    assert levels == ["INFO", "INFO", "INFO", "WARNING"]
    # A day later the old sends left the window: the row goes out.
    assert await _drain(NOW + timedelta(hours=23), client) == 1
    await client.aclose()


async def _queue_verify(*, now: datetime = NOW, to: str = "alice@example.com") -> int:
    subject, text, html = email_service.verify_email_message(URL)
    async with SessionLocal() as db:
        row = await email_service.queue(
            db,
            kind="verify_email",
            to_email=to,
            subject=subject,
            body_text=text,
            body_html=html,
            expires_at=now + timedelta(hours=48),
            now=now,
        )
        await db.commit()
        return row.id


async def test_a_sign_in_link_is_sent_before_older_confirmation_mail(resend_backend):
    # WR-01 (round 2): a confirmation flood queued earlier must not hold a 15-minute sign-in
    # link back until it expires unsent. Login links go first, then the oldest due row.
    older = [await _queue_verify(now=NOW - timedelta(minutes=10 - i)) for i in range(3)]
    login_id = await _queue_login()
    client, rec = mailer(_answer(200, {"id": "x"}))
    with _travel(NOW):
        sent = await outbox.drain_outbox(
            SessionLocal, client=client, now=NOW, stop=asyncio.Event(), budget=1
        )
    assert sent == 1
    assert (await _row(login_id)).status == "sent"
    assert [(await _row(i)).status for i in older] == ["pending"] * 3
    assert json.loads(rec.requests[0].content)["subject"] == email_service.LOGIN_LINK_SUBJECT

    # The rest then goes out oldest first.
    with _travel(NOW):
        sent = await outbox.drain_outbox(
            SessionLocal, client=client, now=NOW, stop=asyncio.Event(), budget=1
        )
    assert sent == 1
    await client.aclose()
    assert [(await _row(i)).status for i in older] == ["sent", "pending", "pending"]


async def _sent_rows(count: int, *, at: datetime) -> None:
    async with SessionLocal() as db:
        for i in range(count):
            db.add(
                OutboundEmail(
                    kind="verify_email",
                    to_email=f"old{i}@example.com",
                    subject="s",
                    status="sent",
                    attempts=1,
                    idempotency_key=f"outbound-sent-{i}",
                    created_at=at,
                    next_attempt_at=at,
                    sent_at=at,
                )
            )
        await db.commit()


async def test_the_end_of_the_daily_budget_is_kept_for_sign_in_links(
    resend_backend, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    # WR-01 (round 2): once the day's sends reach the budget minus EMAIL_LOGIN_LINK_RESERVE,
    # confirmation mail waits and only sign-in links go out.
    assert settings.EMAIL_LOGIN_LINK_RESERVE == 20
    monkeypatch.setattr(settings, "EMAIL_SEND_DAILY_BUDGET", 5)
    monkeypatch.setattr(settings, "EMAIL_LOGIN_LINK_RESERVE", 2)
    await _sent_rows(3, at=NOW - timedelta(hours=2))
    verify_id = await _queue_verify(now=NOW - timedelta(minutes=5))
    client, rec = mailer(_answer(200, {"id": "x"}))
    with caplog.at_level("INFO", logger="tracker.worker"):
        assert await _drain(NOW, client) == 0
    assert rec.requests == []
    assert (await _row(verify_id)).status == "pending"
    assert [r for r in caplog.records if "kept for sign-in links" in r.getMessage()] != []

    # A sign-in link still goes out from the reserve, up to the whole budget.
    first = await _queue_login(to="a@example.com")
    second = await _queue_login(to="b@example.com")
    third = await _queue_login(to="c@example.com")
    assert await _drain(NOW, client) == 2
    assert [(await _row(i)).status for i in (first, second, third)] == ["sent", "sent", "pending"]
    assert (await _row(verify_id)).status == "pending"

    # Once the old sends leave the 24 h window, the confirmation goes out too (the third
    # sign-in link expired unsent in the meantime: the whole budget was spent).
    later = NOW + timedelta(hours=22, minutes=1)
    assert await _drain(later, client) == 1
    await client.aclose()
    assert (await _row(verify_id)).status == "sent"
    assert (await _row(third)).status == "failed"


def test_the_sign_in_reserve_must_stay_below_the_budget():
    assert _settings(EMAIL_SEND_DAILY_BUDGET=95, EMAIL_LOGIN_LINK_RESERVE=94)
    with pytest.raises(ValueError, match="EMAIL_LOGIN_LINK_RESERVE"):
        _settings(EMAIL_SEND_DAILY_BUDGET=20, EMAIL_LOGIN_LINK_RESERVE=20)


# ── no session open during the call ─────────────────────────────────────────────────────────


class TrackingFactory:
    """A session factory that counts the sessions currently open."""

    def __init__(self) -> None:
        self.open = 0

    @asynccontextmanager
    async def __call__(self):
        async with SessionLocal() as db:
            self.open += 1
            try:
                yield db
            finally:
                self.open -= 1


async def test_no_session_is_open_while_resend_answers(resend_backend):
    await _queue_login()
    await _queue_login(to="bob@example.com")
    factory = TrackingFactory()
    seen: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(factory.open)
        return httpx.Response(200, json={"id": f"id-{len(seen)}"})

    client, _rec = mailer(handler)
    assert await _drain(NOW, client, factory) == 2
    await client.aclose()
    assert seen == [0, 0]
    assert factory.open == 0


# ── backends ────────────────────────────────────────────────────────────────────────────────


async def test_the_console_backend_logs_the_message_and_marks_it_sent(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", None)
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    assert settings.email_backend == "console"  # the development default
    row_id = await _queue_login()
    with caplog.at_level("INFO", logger="tracker.worker"):
        assert await _drain(NOW, None) == 1
    console = [r.getMessage() for r in caplog.records if "console send" in r.getMessage()]
    assert len(console) == 1
    assert f"row {row_id}" in console[0] and URL in console[0]
    row = await _row(row_id)
    assert (row.status, row.provider_id) == ("sent", "console")
    assert row.body_text is None


async def test_the_disabled_backend_leaves_rows_pending(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "disabled")
    monkeypatch.setattr(settings, "RESEND_API_KEY", KEY)
    row_id = await _queue_login()
    client, rec = mailer(_answer(200, {"id": "x"}))
    assert await _drain(NOW, client) == 0
    await client.aclose()
    assert rec.requests == []
    row = await _row(row_id)
    assert (row.status, row.attempts) == ("pending", 0)


@pytest.mark.parametrize("backend", ["disabled", "resend-without-a-client"])
async def test_expired_pending_rows_are_failed_whatever_the_backend(
    monkeypatch: pytest.MonkeyPatch, backend: str
):
    # WR-01: without a key nothing else ever moves these rows; their bodies hold dead links.
    monkeypatch.setattr(settings, "EMAIL_BACKEND", backend.split("-")[0])
    monkeypatch.setattr(settings, "RESEND_API_KEY", KEY)
    dead = await _queue_login(now=NOW - timedelta(days=3), expires_at=NOW - timedelta(days=1))
    live = await _queue_login(expires_at=NOW + timedelta(hours=1))
    assert await _drain(NOW, None) == 0
    row = await _row(dead)
    assert (row.status, row.last_error, row.next_attempt_at) == ("failed", "expired", NOW)
    assert row.body_text is None and row.body_html is None
    assert (await _row(live)).status == "pending"
    assert (await _row(live)).body_text is not None

    # A failed row is pruned after a week, like every finished one.
    async with SessionLocal() as db:
        await jobs.prune(db, now=NOW + timedelta(days=5))
        await db.commit()
    async with SessionLocal() as db:
        assert await db.get(OutboundEmail, dead) is None
        assert await db.get(OutboundEmail, live) is not None


def _settings(**values) -> Settings:
    base = {"EMAIL_BACKEND": None, "RESEND_API_KEY": "", "JWT_SECRET": "z" * 40}
    return Settings(_env_file=None, **{**base, **values})


def test_the_backend_follows_the_environment():
    assert _settings().email_backend == "console"
    assert _settings(RESEND_API_KEY=KEY).email_backend == "console"
    assert _settings(ENVIRONMENT="production", RESEND_API_KEY=KEY).email_backend == "resend"
    assert _settings(ENVIRONMENT="production").email_backend == "disabled"
    assert _settings(ENVIRONMENT="production", RESEND_API_KEY="  ").email_backend == "disabled"
    assert _settings(EMAIL_BACKEND="resend").email_backend == "disabled"
    assert _settings(EMAIL_BACKEND="resend", RESEND_API_KEY=KEY).email_backend == "resend"
    assert _settings(EMAIL_BACKEND="disabled", RESEND_API_KEY=KEY).email_backend == "disabled"
    assert _settings(EMAIL_BACKEND="").email_backend == "console"  # blank means unset
    assert _settings().EMAIL_SEND_DAILY_BUDGET == 95


# ── the key never leaks ─────────────────────────────────────────────────────────────────────


async def test_the_key_never_reaches_a_log_line_or_last_error(
    resend_backend, caplog: pytest.LogCaptureFixture
):
    first = await _queue_login()
    second = await _queue_login(to="bob@example.com")
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError(f"cannot reach with {KEY}", request=request)
        return httpx.Response(401, json={"name": "missing_api_key", "message": f"bad {KEY}"})

    client = ResendClient(KEY, transport=httpx.MockTransport(handler))
    with caplog.at_level("DEBUG"):
        await _drain(NOW, client)  # the transport error ends this tick (WR-03)
        await _drain(NOW, client)
    await client.aclose()
    assert len(calls) == 2
    assert KEY not in caplog.text
    assert all(KEY not in r.getMessage() for r in caplog.records)
    assert "alice@example.com" not in caplog.text and "bob@example.com" not in caplog.text
    assert (await _row(first)).last_error == "transport"
    assert (await _row(second)).last_error == "missing_api_key"
    for row_id in (first, second):
        assert KEY not in ((await _row(row_id)).last_error or "")


# ── builders and counts ─────────────────────────────────────────────────────────────────────


def test_the_builders_hold_the_d08_lines_and_escape_the_html():
    subject, text, html = email_service.login_link_message('https://x/#a"<b>', "123456")
    assert subject == "Your sign-in link for Ulbi Tracker" and "123456" not in subject
    for part in (text, html):
        assert "Or enter this code: " in part
        assert "The link and the code work once, for 15 minutes." in part
        assert "If you did not ask for this, ignore this email." in part
    assert '"<b>' not in html and "&quot;&lt;b&gt;" in html
    subject, text, html = email_service.verify_email_message("https://x/verify#t<")
    assert subject == "Confirm your email for Ulbi Tracker"
    for part in (text, html):
        assert "Confirm this address for your Ulbi Tracker account:" in part
        assert "The link works once, for 48 hours." in part
        assert "If you did not ask for this, ignore this email." in part
    assert "t<" not in html and "t&lt;" in html


async def test_outbox_counts_report_pending_sent_and_failed_of_the_last_day(resend_backend):
    await _queue_login()
    sent = await _queue_login(to="b@example.com")
    failed = await _queue_login(to="c@example.com")
    async with SessionLocal() as db:
        s = await db.get(OutboundEmail, sent)
        s.status, s.sent_at = "sent", NOW - timedelta(hours=1)
        email_service.fail(await db.get(OutboundEmail, failed), error="x", now=NOW)
        await db.commit()
    async with SessionLocal() as db:
        counts = await email_service.outbox_counts(db, now=NOW)
        later = await email_service.outbox_counts(db, now=NOW + timedelta(hours=25))
    assert counts == email_service.OutboxCounts("resend", 1, 1, 1)
    assert later == email_service.OutboxCounts("resend", 1, 0, 0)
