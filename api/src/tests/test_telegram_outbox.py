"""The Telegram DM sender (Phase 6, TG-02, TG-04; D-05, D-08..D-10): a bell notice that needs
someone reaches their Telegram as one escaped, linked DM on the next worker tick, while the bell
row stays exactly as it was.

Every Telegram client here runs on the fake Bot API (`telegram_helpers`, `httpx.MockTransport`):
no test reaches the network. Time is pinned at 12:00 Moscow time on a Wednesday (outside the
quiet hours that 06-09 adds, and no Friday job in the tick); REST calls and sign-ins run inside
`_travel(...)` so the notices carry that time.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_client import TelegramClient
from src.models import Notification, OutboundTelegram, User
from src.services import (
    meeting_service,
    notification_service,
    telegram_outbox_service,
    telegram_service,
)
from src.services.telegram_outbox_service import quiet_end
from src.worker import loop
from src.worker import telegram as tg_worker
from src.worker import telegram_outbox as tg_outbox

from .github_helpers import TEST_SECRET, URL, signed
from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, tg_client
from .test_github_scenarios import _fixture
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # 12:00 Moscow time, a Wednesday
BASE = "https://tracker.example"
MEMBER_CHAT = 4242
BOB_CHAT = 4343
MSK = ZoneInfo("Europe/Moscow")
NOWHERE = 999_999
HOSTILE = "Fix <script> & \"x\" 'y'"


@pytest.fixture(autouse=True)
def _fresh_process_state(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test is a fresh worker process with a temp heartbeat and a known public URL."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
    monkeypatch.setattr(tg_outbox, "_hold_until", None)
    monkeypatch.setattr(tg_outbox, "_token_warned_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", BASE)


async def seed_state() -> None:
    """Create the `telegram_state` row as migration 0017 does on a real box (watermark at the
    current top notice). Under the `create_all` test schema it would otherwise be created on the
    first fan-out, after the test's notices, and skip them."""
    async with SessionLocal() as db:
        await telegram_service.state(db)
        await db.commit()


async def link(user: User, chat_id: int, *, notify: bool = True) -> None:
    """Bind `user`'s Telegram chat as the poll would have."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_{user.username}"
        u.telegram_linked_at = NOW
        u.telegram_notify = notify
        await db.commit()


async def tick(api: FakeBotApi | None, *, now: datetime = NOW) -> loop.TickResult:
    client = None if api is None else tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        if client is not None:
            await client.aclose()


async def dm_rows() -> list[OutboundTelegram]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(OutboundTelegram).order_by(OutboundTelegram.id)))
            .scalars()
            .all()
        )


# ── Meeting notices (Phase 7; shared with test_telegram_fanout and the isolation and secrets
# tests): a meeting through `meeting_service` and a notice as the `meeting_notify` job writes it.

# The weekly Thursday 20:00 Moscow retro: 17:00Z, first on Thursday 2026-11-12.
RETRO_START = datetime(2026, 11, 12, 17, 0, tzinfo=UTC)
RETRO_CALL = 'https://meet.example.com/retro?x=1&y="2"'
RETRO: dict[str, Any] = {
    "title": "Retro <b>&</b>",
    "kind": "retro",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-12T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
    "call_url": RETRO_CALL,
}


async def new_meeting(lead: User, **overrides: Any) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel(NOW):
            meeting = await meeting_service.create_meeting(
                db, actor=actor, data={**RETRO, **overrides}, now=NOW
            )
        await db.commit()
        return meeting.id


async def set_zone(user: User, zone: str | None) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).timezone = zone
        await db.commit()


def occ_link(meeting_id: int, day: str = "2026-11-12") -> str:
    return f"/meetings?occ={meeting_id}:{day}"


async def meeting_notice(
    user: User,
    meeting_id: int | None,
    kind: str,
    *,
    at: datetime,
    start: datetime | None = RETRO_START,
    subject_user_id: int | None = None,
    **payload: Any,
) -> int:
    """One meeting notice as the `meeting_notify` job writes it (07-11, 07-12 payload keys)."""
    body: dict[str, Any] = {
        "scope": "occurrence",
        "occurrence_date": "2026-11-12",
        "start": start.strftime("%Y-%m-%dT%H:%M:%SZ") if start is not None else None,
        "title": RETRO["title"],
        **payload,
    }
    async with SessionLocal() as db:
        with _travel(at):
            note = await notification_service.notify_user(
                db,
                user_id=user.id,
                reason=kind,
                link=occ_link(meeting_id or 0),
                meeting_id=meeting_id,
                subject_user_id=subject_user_id,
                payload=body,
            )
        await db.commit()
        return note.id


async def test_tracer_assignment_becomes_a_dm(client, lead, member, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
        r = await client.post(
            "/api/v1/tickets",
            json={"title": HOSTILE, "area": "BACKEND", "assignees": [member.id]},
            headers=auth,
        )
    assert r.status_code == 201, r.text
    key = f"UL-{r.json()['id']}"
    async with SessionLocal() as db:
        bell_before = [
            (n.id, n.user_id, n.event_id, n.reason, n.link, n.read_at, n.created_at)
            for n in (await db.execute(select(Notification).order_by(Notification.id))).scalars()
        ]

    api = FakeBotApi()
    result = await tick(api)

    assert result.ok is True
    (msg,) = api.sent_to(MEMBER_CHAT)
    assert msg["parse_mode"] == "HTML"
    assert msg["link_preview_options"] == {"is_disabled": True}
    text = msg["text"]
    assert text.startswith("<b>Assigned to you</b>")
    assert f'<a href="{BASE}/tickets/{key}">{key}</a>' in text
    assert "Fix &lt;script&gt; &amp; \"x\" 'y'" in text
    assert "<script>" not in text
    assert text.endswith("— Lead")
    (row,) = await dm_rows()
    assert row.kind == "dm"
    assert row.user_id == member.id
    assert row.dedupe_key == f"n:{row.notification_id}"
    assert row.status == "sent"
    assert row.sent_at == NOW
    assert row.body_html is None
    assert row.attempts == 1
    # The bell is the source and is untouched: the member's `assigned` notice is still there.
    async with SessionLocal() as db:
        bell_after = [
            (n.id, n.user_id, n.event_id, n.reason, n.link, n.read_at, n.created_at)
            for n in (await db.execute(select(Notification).order_by(Notification.id))).scalars()
        ]
    assert bell_after == bell_before
    assert [(b[1], b[3]) for b in bell_after] == [(member.id, "assigned")]
    assert row.notification_id == bell_after[0][0]

    # The next tick sends nothing again.
    await tick(api, now=NOW.replace(second=5))
    assert len(api.sent_to(MEMBER_CHAT)) == 1


# ── Quiet hours and the per-chat interval (D-10, D-11, Pitfalls 17, 18) ──────────────────────


def msk(day: int, hour: int, minute: int = 0, second: int = 0, *, month: int = 11) -> datetime:
    """An instant given in Moscow time, as UTC."""
    return datetime(2026, month, day, hour, minute, second, tzinfo=MSK).astimezone(UTC)


async def _rest(client: AsyncClient, method: str, url: str, auth: dict, body=None, *, at):
    with _travel(at):
        r = await client.request(method, url, json=body, headers=auth)
    assert r.status_code < 300, r.text
    return r.json() if r.content else None


async def _new_ticket(client, auth, *, assignees: list[int], at, title: str = "work") -> int:
    body = {"title": title, "area": "BACKEND", "assignees": assignees}
    return (await _rest(client, "POST", "/api/v1/tickets", auth, body, at=at))["id"]


async def _deliver(client: AsyncClient, fixture: dict, api: FakeBotApi, *, at) -> None:
    raw, headers = signed(fixture, guid=str(uuid.uuid4()))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text
    assert (await tick(api, now=at)).ok is True


async def test_tracer_night_notices_arrive_as_one_morning_digest(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    """Three notices at 23:10 Moscow time wait for 09:00 and leave as one digest; a notice at
    09:00:20 then waits out the 60 s interval."""
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", TEST_SECRET)
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "TELEGRAM_DM_MIN_INTERVAL_SECONDS", 60)
    night = msk(10, 23, 10)  # a Tuesday
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(night):
        auth = await login(client, lead.username)
    api = FakeBotApi()

    t = await _new_ticket(client, auth, assignees=[member.id], at=night)  # assigned
    url = f"/api/v1/tickets/UL-{t}/comments"
    await _rest(client, "POST", url, auth, {"body_md": "@member can you look?"}, at=night)
    keys = {9: t, 10: NOWHERE}
    await _deliver(client, _fixture("pull_request_opened_lowercase_title", keys), api, at=night)
    await _deliver(client, _fixture("check_suite_failure", keys), api, at=night)  # CI failed

    rows = await dm_rows()
    assert len(rows) == 3
    assert {r.status for r in rows} == {"pending"}
    assert {r.not_before for r in rows} == {msk(11, 9)}
    for at in (night, msk(11, 3), msk(11, 8, 59)):
        assert (await tick(api, now=at)).ok is True
        assert api.sent_to(MEMBER_CHAT) == []

    await tick(api, now=msk(11, 9))
    (msg,) = api.sent_to(MEMBER_CHAT)
    text = msg["text"]
    assert text.startswith("<b>Ulbi Tracker · 3 updates</b>")
    assert "<b>Assigned to you</b>" in text
    assert "<b>Mentioned you</b>" in text
    assert "<b>Blocked on you</b>" in text
    assert {r.status for r in await dm_rows()} == {"sent"}

    # A notice at 09:00:20 waits for the interval (one DM a minute) and goes at 09:01:00.
    late = msk(11, 9, 0, 20)
    await _new_ticket(client, auth, assignees=[member.id], at=late, title="later")
    for at in (late, msk(11, 9, 0, 59)):
        await tick(api, now=at)
        assert len(api.sent_to(MEMBER_CHAT)) == 1
    pending = [r for r in await dm_rows() if r.status == "pending"]
    assert [r.not_before for r in pending] == [msk(11, 9, 1)]
    await tick(api, now=msk(11, 9, 1))
    assert len(api.sent_to(MEMBER_CHAT)) == 2
    assert api.sent_to(MEMBER_CHAT)[1]["text"].startswith("<b>Assigned to you</b>")


@pytest.mark.parametrize(
    ("local", "end"),
    [
        ((11, 21, 59), None),
        ((11, 22, 0), (12, 9)),
        ((12, 3, 0), (12, 9)),
        ((12, 8, 59), (12, 9)),
        ((12, 9, 0), None),
        ((12, 12, 0), None),
    ],
    ids=["21:59", "22:00", "03:00", "08:59", "09:00", "12:00"],
)
def test_quiet_end_wraps_midnight_in_moscow_time(local, end):
    day, hour, minute = local
    expected = None if end is None else msk(end[0], end[1])
    assert quiet_end(msk(day, hour, minute), "22-09", MSK) == expected


def test_quiet_end_is_dst_correct_in_berlin():
    berlin = ZoneInfo("Europe/Berlin")
    # The night of the March change (29 March 2026, 02:00 CET becomes 03:00 CEST).
    spring = datetime(2026, 3, 28, 23, 30, tzinfo=berlin)
    end = quiet_end(spring.astimezone(UTC), "22-09", berlin)
    assert end == datetime(2026, 3, 29, 7, tzinfo=UTC)  # 09:00 CEST = UTC+2
    assert end.astimezone(berlin).hour == 9
    # The day before, 09:00 is still CET (UTC+1).
    before = datetime(2026, 3, 27, 23, 30, tzinfo=berlin).astimezone(UTC)
    assert quiet_end(before, "22-09", berlin) == datetime(2026, 3, 28, 8, tzinfo=UTC)
    # And the October change back: 09:00 CET again.
    autumn = datetime(2026, 10, 24, 23, 0, tzinfo=berlin).astimezone(UTC)
    assert quiet_end(autumn, "22-09", berlin) == datetime(2026, 10, 25, 8, tzinfo=UTC)


def test_quiet_end_off_and_a_window_that_does_not_wrap():
    assert quiet_end(msk(11, 23), "", MSK) is None
    assert quiet_end(msk(11, 3), "1-5", MSK) == msk(11, 5)
    assert quiet_end(msk(11, 0, 59), "1-5", MSK) is None
    assert quiet_end(msk(11, 5), "1-5", MSK) is None


async def test_quiet_hours_off_sends_a_night_notice_at_once(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "")
    night = msk(10, 23, 10)
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(night):
        auth = await login(client, lead.username)
    await _new_ticket(client, auth, assignees=[member.id], at=night)
    api = FakeBotApi()
    await tick(api, now=night)
    assert len(api.sent_to(MEMBER_CHAT)) == 1


async def test_quiet_hours_hold_a_22_00_notice_11_hours_and_it_still_goes(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    """`TELEGRAM_DM_MAX_AGE` (6 h) is checked at fan-out only (Pitfall 18): the row held from
    22:00 is 11 h old at 09:00 and is still sent. 21:59 is outside the window."""
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(msk(10, 21, 59)):
        auth = await login(client, lead.username)
    api = FakeBotApi()
    await _new_ticket(client, auth, assignees=[member.id], at=msk(10, 21, 59), title="before")
    await tick(api, now=msk(10, 21, 59))
    assert len(api.sent_to(MEMBER_CHAT)) == 1  # 21:59 is not quiet

    await _new_ticket(client, auth, assignees=[member.id], at=msk(10, 22), title="at ten")
    await tick(api, now=msk(10, 22))
    held = (await dm_rows())[-1]
    assert (held.status, held.not_before) == ("pending", msk(11, 9))
    assert msk(11, 9) - held.created_at == timedelta(hours=11)
    assert timedelta(hours=11) > settings.TELEGRAM_DM_MAX_AGE

    await tick(api, now=msk(11, 9))
    assert len(api.sent_to(MEMBER_CHAT)) == 2
    assert (await dm_rows())[-1].status == "sent"


async def test_interval_and_quiet_hours_are_rechecked_at_claim(
    client, lead, member, bob, login, monkeypatch: pytest.MonkeyPatch
):
    """A row that is due (a retry, or queued before the last DM went out) still waits for the
    interval and for the morning, and the search goes on to the next chat."""
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "TELEGRAM_DM_MIN_INTERVAL_SECONDS", 60)
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
    api = FakeBotApi()
    await _new_ticket(client, auth, assignees=[member.id], at=NOW, title="first")
    await tick(api, now=NOW)
    assert len(api.sent_to(MEMBER_CHAT)) == 1

    # Ten seconds later a notice each for the member and bob; the member's row is forced due.
    soon = NOW + timedelta(seconds=10)
    await _new_ticket(client, auth, assignees=[member.id, bob.id], at=soon, title="second")
    async with SessionLocal() as db:
        await telegram_outbox_service.fanout(db, now=soon, enabled=True)
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.status == "pending")
            .values(not_before=soon)
        )
        await db.commit()
    await tick(api, now=soon)
    assert len(api.sent_to(MEMBER_CHAT)) == 1  # waits for 12:00:00 + 60 s
    assert len(api.sent_to(BOB_CHAT)) == 1  # bob's chat is not held by the member's
    (waiting,) = [r for r in await dm_rows() if r.status == "pending"]
    assert waiting.user_id == member.id
    assert waiting.not_before == NOW + timedelta(seconds=60)

    # Forced due again at 22:30 Moscow time: it now waits for 09:00.
    night = msk(11, 22, 30)
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id == waiting.id)
            .values(not_before=night)
        )
        await db.commit()
    await tick(api, now=night)
    assert len(api.sent_to(MEMBER_CHAT)) == 1
    async with SessionLocal() as db:
        row = await db.get(OutboundTelegram, waiting.id)
        assert (row.status, row.not_before, row.attempts) == ("pending", msk(12, 9), 0)


# ── Meeting DMs: the 15-minute quiet-hours bypass and the start-time expiry (D-22, D-24, A7) ─

# A late retro: Thursday 12 November 23:45 Moscow time (20:45Z), its 15-minute reminder at
# 23:30, inside the 22-09 quiet hours.
LATE_START = msk(12, 23, 45)
LATE_NIGHT = msk(12, 23, 30)


@pytest.fixture
def _night(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "TELEGRAM_DM_MIN_INTERVAL_SECONDS", 60)
    # The notices here are written through `notify_user`; the jobs have their own tests.
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)


async def _bypass(user: User, on: bool) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).meeting_15m_quiet_bypass = on
        await db.commit()


async def _late_reminder(lead: User, member: User, *, lead_time: str = "15m") -> int:
    meeting_id = await new_meeting(lead, start_local="2026-11-12T23:45")
    return await meeting_notice(
        member, meeting_id, "meeting_reminder", at=LATE_NIGHT, start=LATE_START, lead=lead_time
    )


async def _fanout(now: datetime) -> int:
    async with SessionLocal() as db:
        with _travel(now):
            written = await telegram_outbox_service.fanout(db, now=now, enabled=True)
        await db.commit()
    return written


async def _row_of(notification_id: int) -> OutboundTelegram:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(OutboundTelegram).where(OutboundTelegram.notification_id == notification_id)
            )
        ).scalar_one()


async def _force_due(row_id: int, at: datetime) -> None:
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram).where(OutboundTelegram.id == row_id).values(not_before=at)
        )
        await db.commit()


@pytest.mark.usefixtures("_night")
async def test_the_15_minute_reminder_crosses_quiet_hours_and_the_rest_waits_for_morning(
    client, lead, member, login
):
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(LATE_NIGHT):
        auth = await login(client, lead.username)
    await _new_ticket(client, auth, assignees=[member.id], at=LATE_NIGHT, title="night work")
    reminder = await _late_reminder(lead, member)

    assert await _fanout(LATE_NIGHT) == 2
    assigned, bypass = await dm_rows()
    assert (bypass.notification_id, bypass.quiet_bypass) == (reminder, True)
    assert bypass.not_before == LATE_NIGHT  # due at once, no quiet end
    assert bypass.expires_at == LATE_START
    assert (assigned.quiet_bypass, assigned.expires_at) == (False, None)
    assert assigned.not_before == msk(13, 9)
    # The assigned row is due too (a retry, say): the claim still holds it for the morning.
    await _force_due(assigned.id, LATE_NIGHT)

    api = FakeBotApi()
    assert (await tick(api, now=LATE_NIGHT)).ok is True

    (msg,) = api.sent_to(MEMBER_CHAT)  # the reminder alone, not a digest
    assert msg["text"].startswith(
        "<b>Reminder</b> · Retro &lt;b&gt;&amp;&lt;/b&gt; · in 15 minutes"
    )
    assert "Assigned to you" not in msg["text"]
    async with SessionLocal() as db:
        held = await db.get(OutboundTelegram, assigned.id)
        sent = await db.get(OutboundTelegram, bypass.id)
        assert (held.status, held.not_before, held.attempts) == ("pending", msk(13, 9), 0)
        assert sent.status == "sent"

    await tick(api, now=msk(13, 9))
    assert len(api.sent_to(MEMBER_CHAT)) == 2
    assert api.sent_to(MEMBER_CHAT)[1]["text"].startswith("<b>Assigned to you</b>")


@pytest.mark.usefixtures("_night")
async def test_the_interval_still_holds_a_bypass_row(lead, member):
    await seed_state()
    await link(member, MEMBER_CHAT)
    async with SessionLocal() as db:  # a DM went out 30 s ago
        db.add(
            OutboundTelegram(
                kind="dm",
                user_id=member.id,
                dedupe_key="n:earlier",
                status="sent",
                attempts=1,
                not_before=LATE_NIGHT - timedelta(seconds=40),
                created_at=LATE_NIGHT - timedelta(seconds=40),
                sent_at=LATE_NIGHT - timedelta(seconds=30),
            )
        )
        await db.commit()
    reminder = await _late_reminder(lead, member)

    await _fanout(LATE_NIGHT)
    row = await _row_of(reminder)
    assert (row.quiet_bypass, row.not_before) == (True, LATE_NIGHT + timedelta(seconds=30))

    # Forced due now, the claim holds it for the interval only, never to the quiet end.
    await _force_due(row.id, LATE_NIGHT)
    api = FakeBotApi()
    await tick(api, now=LATE_NIGHT)
    assert api.sent_to(MEMBER_CHAT) == []
    held = await _row_of(reminder)
    assert (held.status, held.not_before) == ("pending", LATE_NIGHT + timedelta(seconds=30))

    await tick(api, now=LATE_NIGHT + timedelta(seconds=30))
    assert len(api.sent_to(MEMBER_CHAT)) == 1
    assert (await _row_of(reminder)).status == "sent"


@pytest.mark.usefixtures("_night")
async def test_with_the_bypass_off_the_reminder_waits_for_morning_then_expires(lead, member):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _bypass(member, False)
    reminder = await _late_reminder(lead, member)

    api = FakeBotApi()
    await tick(api, now=LATE_NIGHT)
    row = await _row_of(reminder)
    assert (row.quiet_bypass, row.not_before, row.expires_at) == (False, msk(13, 9), LATE_START)
    assert api.sent_to(MEMBER_CHAT) == []

    await tick(api, now=msk(13, 9))
    assert api.sent_to(MEMBER_CHAT) == []
    row = await _row_of(reminder)
    assert (row.status, row.last_error, row.body_html) == ("failed", "expired", None)


@pytest.mark.usefixtures("_night")
async def test_only_a_15_minute_reminder_bypasses_the_quiet_hours(lead, member):
    await seed_state()
    await link(member, MEMBER_CHAT)
    day_before = await _late_reminder(lead, member, lead_time="24h")
    meeting_id = (await _row_of_notice(day_before)).meeting_id
    created = await meeting_notice(
        member, meeting_id, "meeting_created", at=LATE_NIGHT, start=LATE_START
    )

    await _fanout(LATE_NIGHT)
    for notice in (day_before, created):
        row = await _row_of(notice)
        assert (row.quiet_bypass, row.not_before, row.expires_at) == (
            False,
            msk(13, 9),
            LATE_START,
        )


async def _row_of_notice(notification_id: int) -> Notification:
    async with SessionLocal() as db:
        return await db.get(Notification, notification_id)


async def test_a_pending_meeting_row_expires_at_its_start_and_other_rows_stay(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "")
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)
    await seed_state()
    await link(member, MEMBER_CHAT)
    with _travel(NOW):
        auth = await login(client, lead.username)
    meeting_id = await new_meeting(lead)
    start = NOW + timedelta(minutes=10)
    note = await meeting_notice(member, meeting_id, "meeting_created", at=NOW, start=start)
    await _new_ticket(client, auth, assignees=[member.id], at=NOW, title="work")
    await _fanout(NOW)
    meeting_row = await _row_of(note)
    (other,) = [r for r in await dm_rows() if r.id != meeting_row.id]
    assert (meeting_row.expires_at, other.expires_at) == (start, None)
    # Both wait (an interval hold, say) past the meeting's start.
    async with SessionLocal() as db:
        await db.execute(update(OutboundTelegram).values(not_before=start + timedelta(hours=1)))
        await db.commit()

    async with SessionLocal() as db:
        claim = await telegram_outbox_service.claim_next_dm(db, now=start - timedelta(seconds=1))
        assert claim is None
        await db.commit()
    assert (await _row_of(note)).status == "pending"  # a second before the start

    async with SessionLocal() as db:  # at the start
        assert await telegram_outbox_service.claim_next_dm(db, now=start) is None
        await db.commit()
    expired = await _row_of(note)
    assert (expired.status, expired.last_error, expired.body_html) == ("failed", "expired", None)
    async with SessionLocal() as db:
        kept = await db.get(OutboundTelegram, other.id)
        assert (kept.status, kept.last_error) == ("pending", None)
        assert kept.body_html


# ── Every Bot API answer has its own outcome (D-09, D-12, A7, A8, A13, A25) ─────────────────


async def _queue(client, auth, users: list[User], *, at=NOW) -> None:
    """One `assigned` notice per user, in this order, fanned out into due `dm` rows."""
    for user in users:
        await _new_ticket(client, auth, assignees=[user.id], at=at, title=f"for {user.username}")
    async with SessionLocal() as db:
        await telegram_outbox_service.fanout(db, now=at, enabled=True)
        await db.commit()


async def _rows_of(user: User) -> list[OutboundTelegram]:
    return [r for r in await dm_rows() if r.user_id == user.id]


async def _signed_in(client, login, lead: User) -> dict:
    with _travel(NOW):
        return await login(client, lead.username)


def _sends(api: FakeBotApi) -> int:
    return len(api.bodies("sendMessage"))


async def test_429_holds_the_whole_outbox_for_retry_after(client, lead, member, bob, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(429, "Too Many Requests: retry after 7", retry_after=7))

    await tick(api)
    assert _sends(api) == 1  # the step ended at the 429
    (first,) = await _rows_of(member)
    assert (first.status, first.attempts, first.last_error) == ("pending", 0, "http_429")
    assert first.not_before == NOW + timedelta(seconds=7)
    assert first.body_html is not None
    (other,) = await _rows_of(bob)
    assert (other.status, other.attempts) == ("pending", 0)

    await tick(api, now=NOW + timedelta(seconds=6))
    assert _sends(api) == 1  # held in memory, bob's chat included
    await tick(api, now=NOW + timedelta(seconds=7))
    assert _sends(api) == 3
    assert {r.status for r in await dm_rows()} == {"sent"}


async def test_403_skips_the_rows_unlinks_the_user_and_moves_on(
    client, lead, member, bob, login, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO)
    await seed_state()
    async with SessionLocal() as db:
        (await db.get(User, member.id)).telegram_handle = "member_tg"
        await db.commit()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    async with SessionLocal() as db:
        bell_before = (await db.execute(select(func.count()).select_from(Notification))).scalar()
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(403, "Forbidden: bot was blocked by the user"))

    await tick(api)

    (row,) = await _rows_of(member)
    assert (row.status, row.last_error, row.body_html) == ("skipped", "http_403", None)
    async with SessionLocal() as db:
        user = await db.get(User, member.id)
        assert user.telegram_chat_id is None and user.telegram_username is None
        assert user.telegram_handle == "member_tg"
        bell_after = (await db.execute(select(func.count()).select_from(Notification))).scalar()
    assert bell_after == bell_before  # no bell notice about the unlink
    # The next chat still went out in the same tick.
    assert len(api.sent_to(BOB_CHAT)) == 1
    lines = [r.getMessage() for r in caplog.records if "http_403" in r.getMessage()]
    assert len(lines) == 1 and f"user {member.id}" in lines[0]
    assert "Forbidden" not in caplog.text and str(MEMBER_CHAT) not in caplog.text


async def test_401_holds_5_minutes_keeps_bodies_with_one_warning_an_hour(
    client, lead, member, login, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO)
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    api.answers["sendMessage"].extend(err(401, "Unauthorized") for _ in range(3))

    await tick(api)
    (row,) = await dm_rows()
    assert (row.status, row.attempts, row.last_error) == ("pending", 0, "http_401")
    assert row.body_html is not None
    await tick(api, now=NOW + timedelta(minutes=4, seconds=59))
    assert _sends(api) == 1
    for minutes in (5, 10):
        await tick(api, now=NOW + timedelta(minutes=minutes))
    assert _sends(api) == 3
    rejected = [r for r in caplog.records if "bot token rejected" in r.getMessage()]
    assert [r.levelno for r in rejected] == [logging.WARNING, logging.INFO, logging.INFO]
    assert "Unauthorized" not in caplog.text

    await tick(api, now=NOW + timedelta(minutes=15))
    (row,) = await dm_rows()
    assert (row.status, row.attempts) == ("sent", 1)


async def test_5xx_backoff_30s_2m_10m_30m_then_failed_with_the_body_null(
    client, lead, member, login
):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    api.answers["sendMessage"].extend(err(503, "Service Unavailable") for _ in range(5))

    at = NOW
    waits = []
    for _ in range(4):
        await tick(api, now=at)
        (row,) = await dm_rows()
        assert row.status == "pending" and row.body_html is not None
        waits.append(row.not_before - at)
        at = row.not_before
    assert waits == list(telegram_outbox_service.BACKOFF)
    assert waits == [
        timedelta(seconds=30),
        timedelta(minutes=2),
        timedelta(minutes=10),
        timedelta(minutes=30),
    ]
    await tick(api, now=at)
    (row,) = await dm_rows()
    assert (row.status, row.attempts, row.last_error, row.body_html) == (
        "failed",
        5,
        "http_503",
        None,
    )
    await tick(api, now=at + timedelta(hours=1))
    assert _sends(api) == 5


@pytest.mark.parametrize(
    "answer",
    [
        err(400, "Bad Request: can't parse entities"),
        err(400, "Bad Request: group chat was upgraded", migrate_to_chat_id=-100123),
    ],
    ids=["400", "migrated"],
)
async def test_another_400_fails_at_once_and_is_never_retried(
    client, lead, member, bob, login, answer
):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    api = FakeBotApi()
    api.answers["sendMessage"].append(answer)

    await tick(api)
    (row,) = await _rows_of(member)
    assert (row.status, row.attempts, row.body_html) == ("failed", 1, None)
    assert len(api.sent_to(BOB_CHAT)) == 1  # a fault of that message only: the step goes on
    await tick(api, now=NOW + timedelta(hours=2))
    assert len(api.sent_to(MEMBER_CHAT)) == 1


async def test_a_read_timeout_on_a_dm_is_retried(client, lead, member, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    api.raises["sendMessage"].append(httpx.ReadTimeout)

    await tick(api)
    (row,) = await dm_rows()
    assert (row.status, row.attempts, row.last_error) == ("pending", 1, "read")
    assert row.not_before == NOW + telegram_outbox_service.BACKOFF[0]
    await tick(api, now=row.not_before)
    (row,) = await dm_rows()
    assert (row.status, row.attempts) == ("sent", 2)
    assert len(api.sent_to(MEMBER_CHAT)) == 2  # the rare duplicate, accepted for DMs (A7)


async def _crash_between_claim_and_record(monkeypatch: pytest.MonkeyPatch) -> None:
    async def crashed(*args, **kwargs):  # the worker died after the send, before recording
        return None

    monkeypatch.setattr(telegram_outbox_service, "record_dm", crashed)


async def test_an_expired_lease_goes_back_to_pending_and_is_sent(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    real = telegram_outbox_service.record_dm
    await _crash_between_claim_and_record(monkeypatch)
    await tick(api)
    (row,) = await dm_rows()
    assert (row.status, row.attempts) == ("sending", 1)
    assert row.lease_until == NOW + telegram_outbox_service.CLAIM_LEASE

    monkeypatch.setattr(telegram_outbox_service, "record_dm", real)
    await tick(api, now=NOW + timedelta(seconds=30))  # still leased
    assert _sends(api) == 1
    async with SessionLocal() as db:
        assert await telegram_outbox_service.recover_expired_leases(db, now=NOW) == 0
    await tick(api, now=NOW + telegram_outbox_service.CLAIM_LEASE)
    (row,) = await dm_rows()
    assert (row.status, row.attempts, row.lease_until) == ("sent", 2, None)
    assert _sends(api) == 2


async def test_a_lease_crash_loop_fails_the_row_after_five_attempts(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    await _crash_between_claim_and_record(monkeypatch)
    lease = telegram_outbox_service.CLAIM_LEASE
    for k in range(telegram_outbox_service.MAX_ATTEMPTS):
        await tick(api, now=NOW + k * lease)
    assert _sends(api) == telegram_outbox_service.MAX_ATTEMPTS
    await tick(api, now=NOW + telegram_outbox_service.MAX_ATTEMPTS * lease)
    assert _sends(api) == telegram_outbox_service.MAX_ATTEMPTS  # no sixth send
    (row,) = await dm_rows()
    assert (row.status, row.last_error, row.body_html) == ("failed", "lease_expired", None)


@pytest.mark.parametrize("change", ["unlinked", "dms_off", "deactivated"])
async def test_a_stale_row_is_skipped_and_never_sent(client, lead, member, bob, login, change):
    """Queued before the user unlinked, turned DMs off or was deactivated (Pitfall 19)."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    async with SessionLocal() as db:
        if change == "unlinked":
            await telegram_service.unlink_user(db, user_id=member.id, now=NOW, reason="settings")
        else:
            user = await db.get(User, member.id)
            if change == "dms_off":
                user.telegram_notify = False
            else:
                user.is_active = False
        await db.commit()
    api = FakeBotApi()

    await tick(api)

    assert api.sent_to(MEMBER_CHAT) == []
    (row,) = await _rows_of(member)
    assert (row.status, row.last_error, row.body_html) == ("skipped", "not_eligible", None)
    assert len(api.sent_to(BOB_CHAT)) == 1


async def test_one_tick_sends_at_most_sends_per_tick(client, lead, login, mk_user):
    await seed_state()
    users = [await mk_user(f"user{i:02d}", f"User {i}") for i in range(12)]
    for i, user in enumerate(users):
        await link(user, 6000 + i)
    await _queue(client, await _signed_in(client, login, lead), users)
    api = FakeBotApi()

    await tick(api)
    assert settings.TELEGRAM_SENDS_PER_TICK == 10
    assert _sends(api) == 10
    assert sorted(r.status for r in await dm_rows()) == ["pending"] * 2 + ["sent"] * 10
    await tick(api, now=NOW + timedelta(seconds=5))
    assert _sends(api) == 12


class _SlowBotApi(FakeBotApi):
    """Every `sendMessage` "takes" `cost` seconds on the step clock, and may set `stop`."""

    def __init__(self, clock: list[float], cost: float, stop: asyncio.Event | None = None):
        super().__init__()
        self.clock, self.cost, self.stop = clock, cost, stop

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            self.clock[0] += self.cost
            if self.stop is not None:
                self.stop.set()
        return super().__call__(request)


async def test_the_step_deadline_stops_claiming(
    client, lead, login, mk_user, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "TELEGRAM_STEP_DEADLINE_SECONDS", 15.0)
    clock = [0.0]
    monkeypatch.setattr(tg_worker, "_clock", lambda: clock[0])
    await seed_state()
    users = [await mk_user(f"user{i:02d}", f"User {i}") for i in range(5)]
    for i, user in enumerate(users):
        await link(user, 6100 + i)
    await _queue(client, await _signed_in(client, login, lead), users)
    api = _SlowBotApi(clock, cost=2.0)

    await tick(api)
    # outbox HI-01: a unit is claimed only while a whole 10 s send still fits before the 15 s
    # deadline: at 0, 2 and 4 s (11 s left); at 6 s only 9 s are left, so nothing more.
    assert _sends(api) == 3
    statuses = sorted(r.status for r in await dm_rows())
    assert statuses == ["pending"] * 2 + ["sent"] * 3
    assert {r.attempts for r in await dm_rows() if r.status == "pending"} == {0}


class _RealSlowBotApi(FakeBotApi):
    """Every `sendMessage` really takes `cost` seconds (an async MockTransport handler); `starts`
    keeps the step clock (`telegram._clock`) at the start of each one."""

    def __init__(self, cost: float):
        super().__init__()
        self.cost = cost
        self.starts: list[float] = []

    async def handle_async(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            self.starts.append(tg_worker._clock())
            await asyncio.sleep(self.cost)
        return self(request)


async def test_the_step_deadline_never_cuts_a_send_in_real_time(
    client, lead, login, mk_user, monkeypatch: pytest.MonkeyPatch
):
    """outbox HI-01 in real time (no fake clock): sends take 0.25 s, the whole-send cap is
    0.3 s. The old hard cut at the deadline cancelled a send mid-flight and left its rows
    `sending`; now the step claims only while a whole send fits, so every claimed digest is
    sent and recorded and nothing is left `sending`.

    R2-IN-05: no wall-clock bound on the run. The sender is called on its own (no poll, no
    fan-out ahead of it) with a 1.5 s budget, so the first claim fits however slow the runner
    is, and no send starts past the deadline on the step clock (the claim checks that a whole
    send fits; the claim's own short transaction comes between that check and the send)."""
    monkeypatch.setattr(tg_outbox, "SEND_TIMEOUT_SECONDS", 0.3)
    await seed_state()
    users = [await mk_user(f"user{i:02d}", f"User {i}") for i in range(8)]
    for i, user in enumerate(users):
        await link(user, 6200 + i)
    await _queue(client, await _signed_in(client, login, lead), users)
    api = _RealSlowBotApi(cost=0.25)
    client_ = TelegramClient(
        FAKE_TOKEN,
        transport=httpx.MockTransport(api.handle_async),
        api_base="https://api.telegram.org",
    )
    deadline = tg_worker._clock() + 1.5
    try:
        with _travel(NOW):
            await tg_outbox.send_step(
                SessionLocal, client=client_, now=NOW, stop=asyncio.Event(), deadline=deadline
            )
    finally:
        await client_.aclose()
    rows = await dm_rows()
    assert [r for r in rows if r.status == "sending"] == []
    sent = [r for r in rows if r.status == "sent"]
    assert len(api.bodies("sendMessage")) == len(sent) >= 1
    assert {r.status for r in rows} <= {"sent", "pending"}
    assert len(sent) < len(users)  # the budget ran out before the outbox did
    assert all(t < deadline for t in api.starts), [deadline - t for t in api.starts]


async def test_a_set_stop_ends_the_send_step_between_units(client, lead, member, bob, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    stop = asyncio.Event()
    api = _SlowBotApi([0.0], cost=0.0, stop=stop)
    tg = tg_client(api)
    try:
        with _travel(NOW):
            sent = await tg_outbox.send_step(
                SessionLocal, client=tg, now=NOW, stop=stop, deadline=tg_worker._clock() + 15
            )
    finally:
        await tg.aclose()
    assert sent == 1
    assert sorted(r.status for r in await dm_rows()) == ["pending", "sent"]


async def test_a_hanging_call_is_cut_at_10_seconds_and_recorded_as_ambiguous(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    assert tg_outbox.SEND_TIMEOUT_SECONDS == 10.0
    monkeypatch.setattr(tg_outbox, "SEND_TIMEOUT_SECONDS", 0.05)
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])

    class Hanging:
        async def call(self, method, payload, **kwargs):
            await asyncio.sleep(5)

    with _travel(NOW):
        sent = await tg_outbox.send_step(
            SessionLocal,
            client=Hanging(),
            now=NOW,
            stop=asyncio.Event(),
            deadline=tg_worker._clock() + 15,
        )
    assert sent == 0
    (row,) = await dm_rows()
    # outbox WR-01: the whole-call cut is ambiguous (the request was probably written); a DM is
    # still retried after the backoff.
    assert (row.status, row.attempts, row.last_error) == ("pending", 1, "timeout")
    assert row.not_before == NOW + telegram_outbox_service.BACKOFF[0]


async def test_sent_at_and_the_interval_use_the_real_time_not_the_tick_start(
    client, lead, member, login
):
    """outbox WR-06: the tick's `now` is taken before the inbox and the mail outbox; when they
    were slow the DM really goes out 45 s later, and `sent_at` (so the one-a-minute interval)
    counts from then."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    tg = tg_client(api)
    late = NOW + timedelta(seconds=45)
    try:
        with _travel(late):  # the wall clock, 45 s after the tick started
            await tg_outbox.fanout_step(SessionLocal, now=NOW, enabled=True)
            sent = await tg_outbox.send_step(
                SessionLocal, client=tg, now=NOW, stop=asyncio.Event(), deadline=1e12
            )
    finally:
        await tg.aclose()
    assert sent == 1
    (row,) = await dm_rows()
    assert row.sent_at == late
    async with SessionLocal() as db:
        due = await telegram_outbox_service.dm_not_before(db, user_id=member.id, now=NOW)
    assert due == late + timedelta(seconds=settings.TELEGRAM_DM_MIN_INTERVAL_SECONDS)


# ── review round 1 DM infos (outbox IN-01, IN-05, IN-08) ─────────────────────


async def test_a_400_chat_not_found_unlinks_like_a_403(client, lead, member, login):
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(400, "Bad Request: chat not found"))
    await tick(api)
    (row,) = await dm_rows()
    assert (row.status, row.last_error, row.body_html) == ("skipped", "chat_not_found", None)
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id is None


async def test_a_403_after_the_user_relinked_keeps_the_rows_for_the_new_chat(
    client, lead, member, login
):
    """outbox IN-01: the digest went to the old chat; the user linked a new one meanwhile, so
    the notices wait for it (the attempt returned) and the new link is kept."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    async with SessionLocal() as db:
        claim = await telegram_outbox_service.claim_next_dm(db, now=NOW)
        await db.commit()
    await link(member, BOB_CHAT)  # relinked to another chat before the record
    async with SessionLocal() as db:
        await telegram_outbox_service.record_dm(
            db, claim, tg_outbox.TgResult("forbidden", "http_403"), now=NOW
        )
        await db.commit()
    (row,) = await dm_rows()
    assert (row.status, row.attempts) == ("pending", 0)
    assert row.body_html
    async with SessionLocal() as db:
        assert (await db.get(User, member.id)).telegram_chat_id == BOB_CHAT
    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(seconds=5))
    assert len(api.sent_to(BOB_CHAT)) == 1


async def test_a_dm_is_retried_after_one_ambiguous_answer_only(client, lead, member, login):
    """outbox IN-05: a second ambiguous answer in a row fails the digest `unknown_outcome`
    rather than risk a third copy in the chat."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    api = FakeBotApi()
    api.raises["sendMessage"] += [httpx.ReadTimeout, httpx.ReadTimeout]
    await tick(api)
    (row,) = await dm_rows()
    assert (row.status, row.last_error) == ("pending", "read")
    await tick(api, now=row.not_before)
    (row,) = await dm_rows()
    assert (row.status, row.last_error, row.body_html) == ("failed", "unknown_outcome", None)
    await tick(api, now=row.not_before + timedelta(hours=1))
    assert len(api.sent_to(MEMBER_CHAT)) == 2


async def test_turning_telegram_back_on_sends_no_old_dm(client, lead, member, login):
    """deploy WR-03: rows that waited while Telegram was off (no client: only the fan-out ran)
    fail `expired` once they have been due longer than TELEGRAM_DM_MAX_AGE."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member])
    await tick(None, now=NOW + timedelta(hours=1))  # Telegram off: nothing is sent
    api = FakeBotApi()
    await tick(api, now=NOW + settings.TELEGRAM_DM_MAX_AGE + timedelta(minutes=1))
    assert api.sent_to(MEMBER_CHAT) == []
    (row,) = await dm_rows()
    assert (row.status, row.last_error, row.body_html) == ("failed", "expired", None)


async def test_a_digest_that_fails_to_render_fails_its_rows_and_the_next_chat_goes(
    client, lead, member, bob, login, monkeypatch: pytest.MonkeyPatch
):
    """review round 2 R2-IN-07: the digest is built inside the send guard. A render that raises
    fails that user's rows `render` (bodies nulled) instead of leaving them `sending`, and the
    step goes on to the next chat."""
    await seed_state()
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    await _queue(client, await _signed_in(client, login, lead), [member, bob])
    real_digest = tg_outbox.digest
    calls = []

    def flaky_digest(bodies, **kwargs):
        calls.append(len(bodies))
        if len(calls) == 1:
            raise ValueError("boom")
        return real_digest(bodies, **kwargs)

    monkeypatch.setattr(tg_outbox, "digest", flaky_digest)
    api = FakeBotApi()
    await tick(api)
    (row,) = await _rows_of(member)
    assert (row.status, row.last_error, row.body_html) == ("failed", "render", None)
    (other,) = await _rows_of(bob)
    assert other.status == "sent"
    assert api.sent_to(MEMBER_CHAT) == [] and len(api.sent_to(BOB_CHAT)) == 1
