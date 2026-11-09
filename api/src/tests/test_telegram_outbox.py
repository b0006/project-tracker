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
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import Notification, OutboundTelegram, User
from src.services import telegram_outbox_service, telegram_service
from src.services.telegram_outbox_service import quiet_end
from src.worker import loop
from src.worker import telegram as tg_worker

from .github_helpers import TEST_SECRET, URL, signed
from .telegram_helpers import FakeBotApi, tg_client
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
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", BASE)


async def seed_state() -> None:
    """Create the `telegram_state` row as migration 0016 does on a real box (watermark at the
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
