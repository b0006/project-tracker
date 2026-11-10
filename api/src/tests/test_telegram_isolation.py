"""Telegram can never break the tracker (Phase 6, TG-04 SC4; D-05, D-26, D-27).

"If Telegram is unreachable or a user has blocked the bot, every tracker action still succeeds
and the in-app bell still receives every notification." One scenario runs under every failure
mode, and its snapshot (every bell row, every REST status code, whether the GitHub delivery and
the queued mail were processed, and the heartbeat) must equal the snapshot with Telegram off.

The scenario: over REST the lead creates a ticket assigned to the linked member, the member
comments mentioning the lead, the lead moves the ticket to IN_PROGRESS; a signed GitHub delivery
is stored and a mail is queued; the member gets a meeting reminder (Phase 7, D-22, D-33); then
two worker ticks. Every Telegram client runs on the fake Bot
API (`httpx.MockTransport`); no test reaches the network.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_client import TelegramClient
from src.models import ActivityEvent, GithubDelivery, Notification, OutboundEmail, User
from src.services import email_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .github_helpers import TEST_SECRET, URL, signed
from .telegram_helpers import FakeBotApi, err, tg_client
from .test_github_scenarios import _fixture
from .test_reports import _travel
from .test_telegram_outbox import (  # noqa: F401  (_fresh_process_state is an autouse fixture)
    NOW,
    _fresh_process_state,
    link,
    meeting_notice,
    new_meeting,
    seed_state,
)

MEMBER_CHAT = 7001
LEAD_CHAT = 7002
NOWHERE = 999_999
SECRET_TEXT = "boom: https://api.telegram.org/bot123456:leaked/sendMessage"


@pytest.fixture(autouse=True)
def _scenario_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", TEST_SECRET)
    # The development mail backend: the outbox "sends" by logging, so a drained mail shows.
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "console")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    # The scenario writes its meeting notice itself (Phase 7); the job has its own tests.
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)


def _always(code: int, description: str, **parameters) -> Callable[[], httpx.Response]:
    return lambda: err(code, description, **parameters)


def _raiser(name: str):
    async def boom(*args, **kwargs):
        raise RuntimeError(SECRET_TEXT)

    boom.__name__ = name
    return boom


# Each mode: how the fake Bot API answers, or which sub-step raises. "off" has no client.
MODES = [
    "off",
    "fail_all",
    "raise_all",
    "429_everywhere",
    "403_everywhere",
    "poll_raises",
    "fanout_raises",
    "send_raises",
]


def _arm(mode: str, monkeypatch: pytest.MonkeyPatch) -> FakeBotApi | None:
    if mode == "off":
        return None
    api = FakeBotApi()
    if mode == "fail_all":
        api.fail_all = True
    elif mode == "raise_all":
        api.raise_all = True
    elif mode == "429_everywhere":
        api.answer_all = _always(429, "Too Many Requests: retry after 7", retry_after=7)
    elif mode == "403_everywhere":
        api.answer_all = _always(403, "Forbidden: bot was blocked by the user")
    elif mode == "poll_raises":
        monkeypatch.setattr(tg_worker, "_poll", _raiser("_poll"))
    elif mode == "fanout_raises":
        monkeypatch.setattr(tg_worker, "fanout_step", _raiser("fanout_step"))
    elif mode == "send_raises":
        monkeypatch.setattr(tg_worker, "send_step", _raiser("send_step"))
    return api


async def _tick(api: FakeBotApi | None, *, now) -> loop.TickResult:
    client: TelegramClient | None = None if api is None else tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        if client is not None:
            await client.aclose()


async def _scenario(client, login, lead: User, member: User, api: FakeBotApi | None) -> dict:
    """Run the scenario and return its snapshot (ids replaced, so runs compare)."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(lead, LEAD_CHAT)
    codes: list[int] = []
    with _travel(NOW):
        lead_auth = await login(client, lead.username)
        member_auth = await login(client, member.username)
        r = await client.post(
            "/api/v1/tickets",
            json={"title": "Ship it", "area": "BACKEND", "assignees": [member.id]},
            headers=lead_auth,
        )
        codes.append(r.status_code)
        ticket_id = r.json()["id"]
        r = await client.post(
            f"/api/v1/tickets/UL-{ticket_id}/comments",
            json={"body_md": "@lead can you check this?"},
            headers=member_auth,
        )
        codes.append(r.status_code)
        comment_id = r.json()["id"]
        r = await client.patch(
            f"/api/v1/tickets/UL-{ticket_id}", json={"status": "IN_PROGRESS"}, headers=lead_auth
        )
        codes.append(r.status_code)
        raw, headers = signed(
            _fixture("pull_request_opened_lowercase_title", {9: ticket_id, 10: NOWHERE}),
            guid=str(uuid.uuid4()),
        )
        r = await client.post(URL, content=raw, headers=headers)
        codes.append(r.status_code)
    subject, text, html = email_service.verify_email_message("https://tracker.example/x")
    async with SessionLocal() as db:
        mail = await email_service.queue(
            db,
            kind="verify_email",
            to_email="member@example.com",
            subject=subject,
            body_text=text,
            body_html=html,
            expires_at=NOW + timedelta(days=1),
            now=NOW,
        )
        await db.commit()
        mail_id = mail.id
    meeting_id = await new_meeting(lead)
    await meeting_notice(member, meeting_id, "meeting_reminder", at=NOW, lead="24h")

    ticks = [await _tick(api, now=NOW), await _tick(api, now=NOW + timedelta(seconds=5))]

    def norm(value: str | None) -> str | None:
        if value is None:
            return None
        return value.replace(f"UL-{ticket_id}", "UL-T").replace(str(comment_id), "C")

    def link_of(note: Notification) -> str | None:
        if note.meeting_id is not None:
            return note.link.replace(f"occ={meeting_id}:", "occ=M:")
        return norm(note.link)

    async with SessionLocal() as db:
        bell = sorted(
            (user.username, note.reason, kind, link_of(note))
            for note, kind, user in (
                await db.execute(
                    select(Notification, ActivityEvent.kind, User)
                    .outerjoin(ActivityEvent, ActivityEvent.id == Notification.event_id)
                    .join(User, User.id == Notification.user_id)
                )
            ).all()
        )
        deliveries = [d.status for d in (await db.execute(select(GithubDelivery))).scalars()]
        mail_status = (await db.get(OutboundEmail, mail_id)).status
    beat = json.loads(Path(settings.WORKER_HEARTBEAT_PATH).read_text(encoding="utf-8"))
    return {
        "codes": codes,
        "bell": bell,
        "deliveries": deliveries,
        "mail": mail_status,
        "ticks_ok": [t.ok for t in ticks],
        "heartbeat_ok": beat["last_tick_ok"],
    }


# The snapshot with Telegram off (TG-04: every failure mode must equal it).
EXPECTED = {
    "codes": [201, 201, 200, 202],
    "deliveries": ["done"],
    "mail": "sent",
    "ticks_ok": [True, True],
    "heartbeat_ok": True,
}
# (username, reason, event kind, link): the GitHub delivery moved the ticket too.
EXPECTED_BELL = [
    ("lead", "mention", "COMMENT_ADD", None),
    ("lead", "watching", "STATUS_CHANGE", None),
    ("member", "assigned", "CREATE", None),
    ("member", "assigned", "STATUS_CHANGE", None),
    ("member", "assigned", "STATUS_CHANGE", None),
    ("member", "meeting_reminder", None, "/meetings?occ=M:2026-11-12"),
]


@pytest.mark.parametrize("mode", MODES)
async def test_telegram_failing_changes_nothing_a_tracker_user_sees(
    client, lead, member, login, mode: str, monkeypatch: pytest.MonkeyPatch
):
    api = _arm(mode, monkeypatch)
    snap = await _scenario(client, login, lead, member, api)
    bell = snap.pop("bell")
    assert snap == EXPECTED
    assert bell == EXPECTED_BELL
    if mode in ("fail_all", "raise_all", "429_everywhere", "403_everywhere", "fanout_raises"):
        assert api is not None and api.calls  # Telegram was really tried and really failed


async def test_without_a_token_the_worker_makes_no_http_request(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    """Load-test mode (Pitfall 20): no `TELEGRAM_BOT_TOKEN`, no client, no request at all."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    async with TelegramClient.maybe(settings) as tg:
        assert tg is None
    requests: list[str] = []
    real_send = httpx.AsyncClient.send

    async def counting_send(self, request, *args, **kwargs):
        if request.url.host != "test":  # the REST test client talks to the app in process
            requests.append(str(request.url.host))
        return await real_send(self, request, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "send", counting_send)
    snap = await _scenario(client, login, lead, member, None)
    snap.pop("bell")
    assert snap == EXPECTED
    assert requests == []


async def test_a_failing_telegram_step_logs_the_sub_step_and_a_class_name_only(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    for logger in ("markdown_it", "aiosqlite"):
        logging.getLogger(logger).setLevel(logging.INFO)
    api = FakeBotApi()
    api.raise_all = True
    monkeypatch.setattr(tg_worker, "fanout_step", _raiser("fanout_step"))

    snap = await _scenario(client, login, lead, member, api)

    assert snap["ticks_ok"] == [True, True]
    failed = [r.getMessage() for r in caplog.records if "telegram fanout failed" in r.getMessage()]
    assert failed == ["telegram fanout failed: RuntimeError"] * 2
    telegram = [r for r in caplog.records if "telegram" in r.getMessage().lower()]
    assert telegram
    assert all(r.exc_info is None and r.exc_text is None for r in telegram)
    assert SECRET_TEXT not in caplog.text
    assert "connection refused" not in caplog.text  # the ConnectError text of raise_all
    assert "Traceback" not in caplog.text
