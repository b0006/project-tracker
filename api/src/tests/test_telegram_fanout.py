"""The bell fan-out to Telegram DMs (Phase 6, TG-02, TG-04; D-05, D-06 as amended by A1, D-07,
D-08, D-23, D-26, A2).

Only the notices that need someone become DMs (the Telegram set, with `assigned` only for the
event that made the user an assignee), only for people who may get them (active, not the system
user, linked, DMs on), only while the notice is fresh, and only once each. The watermark moves
past every notice read, so a skipped notice is never read again and a deleted ticket never
hides the next one.

Notices are created only through the tracker's own paths (REST ticket and comment routes, the
GitHub deliveries through the signed receiver and the worker inbox, `jobs.friday_drafts`), and
every fan-out is a real worker tick on the fake Bot API. Time is pinned at 12:00 Moscow time on a
Wednesday.
"""

from __future__ import annotations

import re
import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_format import cut_words
from src.models import ActivityEvent, Notification, OutboundTelegram, TelegramState, User
from src.services import (
    cycle_service,
    meeting_service,
    notification_service,
    telegram_outbox_service,
    user_service,
)
from src.worker import jobs
from src.worker.telegram_outbox import fanout_step

from .github_helpers import (  # noqa: F401  (webhook_secret is a fixture)
    URL,
    signed,
    webhook_secret,
)
from .telegram_helpers import FAKE_TOKEN, FakeBotApi
from .test_github_review_requested import _pr
from .test_github_scenarios import _fixture
from .test_reports import _travel
from .test_telegram_outbox import (  # noqa: F401  (_fresh_process_state is an autouse fixture)
    BASE,
    NOW,
    RETRO_START,
    _fresh_process_state,
    dm_rows,
    link,
    meeting_notice,
    new_meeting,
    occ_link,
    seed_state,
    set_zone,
    tick,
)

MEMBER_CHAT = 5001
BOB_CHAT = 5002
CAROL_CHAT = 5003
ALICE_CHAT = 5004
LEAD_CHAT = 5005
SYSTEM_CHAT = 5006
NOWHERE = 999_999
MEMBER_GH = ("member-gh", 9150)


@pytest.fixture(autouse=True)
def _no_daily_reminder(monkeypatch) -> None:
    """A late tick here runs the worker's whole loop on a weekday after 13:00 Moscow time, so the
    Phase 5.4 `daily_reminder` job would add a bell notice after the fan-out and move the top id
    past the watermark these tests compare. That job has its own tests (test_daily_reminder)."""
    monkeypatch.setattr(settings, "DAILY_REMINDER_ENABLED", False)
    # The same for the Phase 7 `meeting_notify` job: the meeting cases below write their notices
    # through `notify_user` themselves (the job has its own tests, test_meeting_notify and
    # test_meeting_reminders).
    monkeypatch.setattr(settings, "MEETING_NOTIFY_ENABLED", False)


@pytest.fixture(autouse=True)
async def _state(_truncate) -> None:
    """The `telegram_state` row exists before any notice, as migration 0017 seeds it."""
    await seed_state()


# ── Helpers ─────────────────────────────────────────────────────────────────────────────────


async def sign_in(client: AsyncClient, login, user: User) -> dict:
    with _travel(NOW):
        return await login(client, user.username)


async def call(client: AsyncClient, method: str, url: str, auth: dict, body=None, *, at=NOW):
    with _travel(at):
        r = await client.request(method, url, json=body, headers=auth)
    assert r.status_code < 300, r.text
    return r.json() if r.content else None


async def new_ticket(client, auth, *, assignees: list[int], title: str = "work") -> int:
    body = {"title": title, "area": "BACKEND", "assignees": assignees}
    return (await call(client, "POST", "/api/v1/tickets", auth, body))["id"]


async def comment(client, auth, ticket_id: int, body_md: str) -> int:
    url = f"/api/v1/tickets/UL-{ticket_id}/comments"
    return (await call(client, "POST", url, auth, {"body_md": body_md}))["id"]


async def dms() -> list[tuple[int, str]]:
    """(user id, notice reason) of every dm row, in row order."""
    async with SessionLocal() as db:
        rows = await db.execute(
            select(OutboundTelegram.user_id, Notification.reason)
            .join(Notification, Notification.id == OutboundTelegram.notification_id)
            .order_by(OutboundTelegram.id)
        )
        return [(uid, reason) for uid, reason in rows.all()]


async def bell(user_id: int) -> list[tuple[str, str | None]]:
    """(reason, event kind) of the user's bell rows, oldest first."""
    async with SessionLocal() as db:
        rows = await db.execute(
            select(Notification.reason, ActivityEvent.kind)
            .outerjoin(ActivityEvent, ActivityEvent.id == Notification.event_id)
            .where(Notification.user_id == user_id)
            .order_by(Notification.id)
        )
        return [(reason, kind) for reason, kind in rows.all()]


async def watermark() -> int:
    async with SessionLocal() as db:
        return (await db.get(TelegramState, 1)).notify_watermark


async def top_notice() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.max(Notification.id)))).scalar_one() or 0


def texts(api: FakeBotApi, chat: int) -> list[str]:
    return [b["text"] for b in api.sent_to(chat)]


async def deliver(client: AsyncClient, fixture: dict, api: FakeBotApi) -> None:
    """Post one signed GitHub delivery and run a tick with Telegram on: the inbox applies it and
    the fan-out sees its notices in the same tick."""
    raw, headers = signed(fixture, guid=str(uuid.uuid4()))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text
    assert (await tick(api)).ok is True


async def bind_github(user: User, login: str, gid: int) -> None:
    async with SessionLocal() as db:
        row = await db.get(User, user.id)
        row.github_login, row.github_user_id = login, gid
        await db.commit()


# ── Assignment (A1) ─────────────────────────────────────────────────────────────────────────


async def test_create_with_the_member_assigned_queues_one_dm(client, lead, member, bob, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    await new_ticket(client, auth, assignees=[member.id, bob.id])  # bob is not linked

    api = FakeBotApi()
    await tick(api)

    assert await dms() == [(member.id, "assigned")]
    assert len(texts(api, MEMBER_CHAT)) == 1
    assert await watermark() == await top_notice()


async def test_assignee_change_dms_only_the_newly_added(client, lead, member, bob, login):
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[])
    await call(client, "PATCH", f"/api/v1/tickets/UL-{t}", auth, {"assignees": [member.id]})
    api = FakeBotApi()
    await tick(api)
    assert await dms() == [(member.id, "assigned")]

    # The member was already in `from`: adding bob DMs bob only, though both bells say assigned.
    await call(client, "PATCH", f"/api/v1/tickets/UL-{t}", auth, {"assignees": [member.id, bob.id]})
    await tick(api, now=NOW + timedelta(seconds=5))

    assert await dms() == [(member.id, "assigned"), (bob.id, "assigned")]
    assert (await bell(member.id))[-1] == ("assigned", "ASSIGNEE_CHANGE")
    assert len(texts(api, MEMBER_CHAT)) == 1
    assert len(texts(api, BOB_CHAT)) == 1


async def test_status_edit_and_plain_comment_on_an_assigned_ticket_stay_bell_only(
    client, lead, member, login
):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[member.id])
    api = FakeBotApi()
    await tick(api)
    assert await dms() == [(member.id, "assigned")]

    await call(client, "PATCH", f"/api/v1/tickets/UL-{t}", auth, {"status": "IN_PROGRESS"})
    await call(client, "PATCH", f"/api/v1/tickets/UL-{t}", auth, {"title": "renamed work"})
    await comment(client, auth, t, "no mention here")
    await tick(api, now=NOW + timedelta(seconds=5))

    later = (await bell(member.id))[1:]
    assert later and all(reason == "assigned" for reason, _ in later)
    assert {kind for _, kind in later} >= {"STATUS_CHANGE", "COMMENT_ADD"}
    assert await dms() == [(member.id, "assigned")]
    assert len(texts(api, MEMBER_CHAT)) == 1
    assert await watermark() == await top_notice()


# ── Mentions (D-08) ─────────────────────────────────────────────────────────────────────────


def _quoted(text: str) -> str:
    match = re.search("“(.*)”", text, re.S)
    assert match, text
    return match.group(1)


async def test_a_mention_carries_the_comment_cut_on_a_word_boundary(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[])
    body = "@member please look at\nthis: " + " ".join(f"word{i:03d}" for i in range(80))
    await comment(client, auth, t, body)

    api = FakeBotApi()
    await tick(api)

    assert await dms() == [(member.id, "mention")]
    (text,) = texts(api, MEMBER_CHAT)
    assert text.startswith("<b>Mentioned you</b>")
    excerpt = _quoted(text)
    flat = " ".join(body.split())
    assert len(excerpt) <= 300
    assert excerpt.endswith("…")
    kept = excerpt[:-1]
    assert flat.startswith(kept)
    assert flat[len(kept)] == " "  # cut between two words, never inside one
    assert len(kept) > 250


async def test_a_deleted_comment_falls_back_to_the_payload_excerpt(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[])
    body = "@member " + "lorem ipsum dolor " * 20
    cid = await comment(client, auth, t, body)
    await call(client, "DELETE", f"/api/v1/comments/{cid}", auth)

    api = FakeBotApi()
    await tick(api)

    assert await dms() == [(member.id, "mention")]
    (text,) = texts(api, MEMBER_CHAT)
    assert _quoted(text) == " ".join(body[:120].split())


def test_the_excerpt_cut_keeps_whole_words_and_never_splits_an_emoji():
    assert cut_words("short text") == "short text"
    assert cut_words("a  b\n\tc") == "a b c"
    cut = cut_words("alpha beta gamma delta", 12)
    assert cut == "alpha beta…"
    emoji = "\U0001f600" * 400
    cut = cut_words(emoji, 300)
    assert cut == "\U0001f600" * 299 + "…"
    assert cut.encode("utf-16-le").decode("utf-16-le") == cut


# ── The GitHub reasons and the Friday reminder (D-07, D-23) ─────────────────────────────────


@pytest.mark.usefixtures("webhook_secret")
async def test_a_review_request_becomes_a_dm_naming_the_pr(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    await bind_github(member, *MEMBER_GH)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[])
    api = FakeBotApi()

    await deliver(client, _pr({1: t, 6: NOWHERE, 7: NOWHERE}, reviewers=[MEMBER_GH]), api)

    assert await dms() == [(member.id, "review_requested")]
    (text,) = texts(api, MEMBER_CHAT)
    assert text.startswith(f'<b>Review requested</b> · <a href="{BASE}/tickets/UL-{t}">')
    assert "(PR #1)" in text
    assert text.endswith("— GitHub")


@pytest.mark.usefixtures("webhook_secret")
async def test_ci_failure_on_the_members_ticket_is_blocked_on_you(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    t = await new_ticket(client, auth, assignees=[member.id])
    api = FakeBotApi()
    keys = {9: t, 10: NOWHERE}

    await deliver(client, _fixture("pull_request_opened_lowercase_title", keys), api)
    await deliver(client, _fixture("check_suite_failure", keys), api)

    reasons = await dms()
    assert reasons == [(member.id, "assigned"), (member.id, "blocked_on_you")]
    # The second DM waits out the per-chat interval (D-10) after the first.
    await tick(api, now=NOW + timedelta(seconds=settings.TELEGRAM_DM_MIN_INTERVAL_SECONDS))
    async with SessionLocal() as db:
        (event,) = [
            e
            for e in (
                await db.execute(select(ActivityEvent).where(ActivityEvent.kind == "GIT_LINK"))
            ).scalars()
            if e.payload_json.get("ci") == "failure"
        ]
    last = texts(api, MEMBER_CHAT)[-1]
    assert last.startswith("<b>Blocked on you</b>")
    assert f"(PR #{event.payload_json['pr']})" in last


async def test_the_friday_reminder_links_the_report(client, lead, member):
    await link(member, MEMBER_CHAT)
    await link(lead, LEAD_CHAT)
    with _travel(NOW):
        async with SessionLocal() as db:
            active = await cycle_service.ensure_current(db)
            await jobs.friday_drafts(db, cycle=active, now=NOW)
            await db.commit()

    api = FakeBotApi()
    await tick(api)

    assert await dms() == [(member.id, "report_reminder")]  # leads are never reminded
    (text,) = texts(api, MEMBER_CHAT)
    assert text == (
        "<b>Friday report</b> · Your weekly report isn't submitted yet. "
        f'<a href="{BASE}/report">Open it</a>'
    )
    assert texts(api, LEAD_CHAT) == []


async def test_watching_and_member_joined_stay_bell_only(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    await link(lead, LEAD_CHAT)
    member_auth = await sign_in(client, login, member)
    lead_auth = await sign_in(client, login, lead)
    t = await new_ticket(client, member_auth, assignees=[])  # the member reports it
    await call(client, "PATCH", f"/api/v1/tickets/UL-{t}", lead_auth, {"status": "IN_PROGRESS"})
    with _travel(NOW):
        async with SessionLocal() as db:
            subject = await db.get(User, member.id)
            assert await notification_service.notify_leads_member_joined(db, subject=subject) == 1
            await db.commit()

    api = FakeBotApi()
    await tick(api)

    assert [r for r, _ in await bell(member.id)] == ["watching"]
    assert [r for r, _ in await bell(lead.id)] == ["member_joined"]
    assert await dms() == []
    assert api.bodies("sendMessage") == []
    assert await watermark() == await top_notice()


# ── Eligibility and freshness (D-05, D-26) ──────────────────────────────────────────────────


async def test_unlinked_muted_deactivated_and_system_users_get_no_rows(
    client, lead, member, bob, carol, alice, login
):
    await link(bob, BOB_CHAT, notify=False)
    await link(alice, ALICE_CHAT)
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
    await link(system, SYSTEM_CHAT)
    auth = await sign_in(client, login, lead)
    # member and carol: never linked; bob: DMs off; alice: deactivated below. The system user
    # can never be assigned or mentioned (REST refuses it), so it is checked by the rule itself.
    await new_ticket(client, auth, assignees=[member.id, bob.id, alice.id, carol.id])
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).is_active = False
        await db.commit()

    api = FakeBotApi()
    await tick(api)

    assert await dms() == []
    assert api.bodies("sendMessage") == []
    assert await watermark() == await top_notice()
    async with SessionLocal() as db:
        assert telegram_outbox_service.may_get_dms(await db.get(User, system.id)) is False


async def test_a_notice_older_than_the_max_age_gets_no_row(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    await new_ticket(client, auth, assignees=[member.id])

    api = FakeBotApi()
    await tick(api, now=NOW + settings.TELEGRAM_DM_MAX_AGE + timedelta(seconds=1))

    assert await dms() == []
    assert api.bodies("sendMessage") == []
    assert await watermark() == await top_notice()


async def test_without_a_token_no_rows_and_the_watermark_keeps_up(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    for _ in range(3):
        await new_ticket(client, auth, assignees=[member.id])

    assert (await tick(None)).ok is True

    assert await dms() == []
    assert await watermark() == await top_notice() > 0
    # Turning Telegram on later never replays those notices.
    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(seconds=5))
    assert await dms() == []
    assert api.bodies("sendMessage") == []


async def test_a_second_fanout_over_the_same_ids_writes_no_duplicate(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    await new_ticket(client, auth, assignees=[member.id])
    before = await watermark()
    api = FakeBotApi()
    await tick(api)
    assert await dms() == [(member.id, "assigned")]

    async with SessionLocal() as db:  # a watermark reset by hand
        (await db.get(TelegramState, 1)).notify_watermark = before
        await db.commit()
    with _travel(NOW):
        written = await fanout_step(SessionLocal, now=NOW, enabled=True)

    assert written == 0
    assert await dms() == [(member.id, "assigned")]
    assert await watermark() == await top_notice()


async def test_a_deleted_top_ticket_never_hides_the_next_notice_no_id_reuse(
    client, lead, member, bob, login
):
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    auth = await sign_in(client, login, lead)
    first = await new_ticket(client, auth, assignees=[member.id])
    api = FakeBotApi()
    await tick(api)
    old_top = await top_notice()
    assert await watermark() == old_top

    await call(client, "DELETE", f"/api/v1/tickets/UL-{first}", auth)  # cascades its notices
    await new_ticket(client, auth, assignees=[bob.id])
    await tick(api, now=NOW + timedelta(seconds=5))

    assert await top_notice() > old_top  # ids are never reused (A2)
    assert (bob.id, "assigned") in await dms()
    assert len(texts(api, BOB_CHAT)) == 1


async def test_a_batch_larger_than_fanout_batch_takes_two_ticks(
    client, lead, member, login, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(telegram_outbox_service, "FANOUT_BATCH", 3)
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    for _ in range(5):
        await new_ticket(client, auth, assignees=[member.id])

    api = FakeBotApi()
    await tick(api)
    assert len(await dms()) == 3
    await tick(api, now=NOW + timedelta(seconds=5))

    async with SessionLocal() as db:
        notices = set((await db.execute(select(Notification.id))).scalars())
    fanned = {r.notification_id for r in await dm_rows()}
    assert fanned == notices and len(notices) == 5
    assert await watermark() == await top_notice()


async def test_no_dm_carries_an_email_or_a_token(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    async with SessionLocal() as db:
        (await db.get(User, lead.id)).email = "lead.secret@example.com"
        (await db.get(User, member.id)).email = "member.secret@example.com"
        await db.commit()
    auth = await sign_in(client, login, lead)
    api_token = (await call(client, "POST", "/api/v1/auth/api-tokens", auth, {"name": "ci"}))[
        "token"
    ]
    t = await new_ticket(client, auth, assignees=[member.id], title="Ship it")
    await comment(client, auth, t, "@member have a look")
    with _travel(NOW):
        async with SessionLocal() as db:
            active = await cycle_service.ensure_current(db)
            await jobs.friday_drafts(db, cycle=active, now=NOW)
            await db.commit()

    api = FakeBotApi()
    await tick(api)

    (text,) = texts(api, MEMBER_CHAT)
    assert "updates" in text  # the three DMs went out as one digest
    for secret in ("lead.secret", "member.secret", "example.com", FAKE_TOKEN, "skut_", api_token):
        assert secret not in text


# ── one bad notice never stops the fan-out (outbox WR-03) ───────────────────────────────────


async def test_a_notice_that_cannot_be_rendered_is_skipped_and_the_rest_flow(
    client, lead, member, bob, login, caplog
):
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    auth = await sign_in(client, login, lead)
    poisoned = await new_ticket(client, auth, assignees=[member.id], title="poisoned")
    await new_ticket(client, auth, assignees=[bob.id], title="fine")
    async with SessionLocal() as db:  # a malformed payload: not a dict
        event = (
            await db.execute(
                select(ActivityEvent).where(
                    ActivityEvent.ticket_id == poisoned, ActivityEvent.kind == "CREATE"
                )
            )
        ).scalar_one()
        event.payload_json = ["not", "a", "dict"]
        await db.commit()

    with caplog.at_level("WARNING", logger="tracker.telegram"):
        assert await fanout_step(SessionLocal, now=NOW, enabled=True) == 1
    assert await dms() == [(bob.id, "assigned")]
    assert await watermark() == await top_notice()  # past the bad notice too
    (line,) = [r.getMessage() for r in caplog.records if "not fanned out" in r.getMessage()]
    assert line.endswith(": AttributeError")
    # The next run starts after it: nothing is retried or wedged.
    assert await fanout_step(SessionLocal, now=NOW, enabled=True) == 0


# ── Meeting notices (Phase 7, CAL-05; D-07, D-22, A21) ──────────────────────────────────────


def test_the_dm_set_holds_exactly_the_five_meeting_reasons():
    assert telegram_outbox_service.MEETING_REASONS == notification_service.MEETING_REASONS
    assert telegram_outbox_service.MEETING_REASONS <= telegram_outbox_service.TELEGRAM_REASONS


async def test_tracer_meeting_reminder_becomes_a_dm_in_the_recipient_zone(lead, member):
    await link(member, MEMBER_CHAT)
    await set_zone(member, "Asia/Yekaterinburg")  # UTC+5: the 20:00 Moscow retro is 22:00 there
    meeting_id = await new_meeting(lead)
    at = RETRO_START - timedelta(minutes=15)  # 19:45 Moscow time, outside the quiet hours
    await meeting_notice(member, meeting_id, "meeting_reminder", at=at, lead="15m")

    api = FakeBotApi()
    assert (await tick(api, now=at)).ok is True

    assert await dms() == [(member.id, "meeting_reminder")]
    (text,) = texts(api, MEMBER_CHAT)
    assert text == (
        "<b>Reminder</b> · Retro &lt;b&gt;&amp;&lt;/b&gt; · in 15 minutes"
        " · Thu 12 Nov 22:00 (your time) · 20:00 MSK"
        ' · <a href="https://meet.example.com/retro?x=1&amp;y=&quot;2&quot;">Join</a>'
        f' · <a href="{BASE}{occ_link(meeting_id)}">Open</a>'
    )
    assert "<b>&</b>" not in text
    (row,) = await dm_rows()
    assert (row.status, row.dedupe_key) == ("sent", f"n:{row.notification_id}")
    assert await watermark() == await top_notice()


async def move_occurrence(lead: User, meeting_id: int, day: str, start_local: str) -> None:
    """Move one occurrence as the lead did before the notice (the claim re-reads it, R1 WR-02)."""
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        with _travel(NOW):
            await meeting_service.set_exception(
                db,
                actor=actor,
                meeting_id=meeting_id,
                date_raw=day,
                action="move",
                start_local=start_local,
                now=NOW,
            )
        await db.commit()


def _only_text(api: FakeBotApi, chat: int) -> str:
    (text,) = texts(api, chat)
    return text


async def test_all_five_meeting_reasons_fan_out_and_only_to_people_who_may_get_dms(
    lead, member, bob, carol, alice
):
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT, notify=False)  # DMs off
    await link(alice, ALICE_CHAT)  # deactivated below
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
    await link(system, SYSTEM_CHAT)
    meeting_id = await new_meeting(lead)
    reasons = sorted(notification_service.MEETING_REASONS)
    for user in (member, bob, carol, alice, system):  # carol: never linked
        for reason in reasons:
            extra = {"lead": "24h"} if reason == "meeting_reminder" else {}
            await meeting_notice(user, meeting_id, reason, at=NOW, **extra)
    async with SessionLocal() as db:
        (await db.get(User, alice.id)).is_active = False
        await db.commit()

    api = FakeBotApi()
    await tick(api)

    assert sorted(await dms()) == sorted((member.id, r) for r in reasons)
    text = _only_text(api, MEMBER_CHAT)  # one digest
    assert text.startswith("<b>Ulbi Tracker · 5 updates</b>")
    for words in ("New meeting", "Meeting moved", "Meeting cancelled", "Reminder"):
        assert f"<b>{words}</b> · Retro &lt;b&gt;&amp;&lt;/b&gt; · Thu 12 Nov 20:00" in text
    assert "<b>Can't make it</b>" in text
    for chat in (BOB_CHAT, ALICE_CHAT, SYSTEM_CHAT):
        assert texts(api, chat) == []
    assert await watermark() == await top_notice()


@pytest.mark.parametrize(
    ("payload", "words"),
    [
        ({"old_start": None, "change": "back_on"}, "Meeting is back on"),
        ({"old_start": None}, "Meeting is back on"),  # written before R1 WR-05
        ({"old_start": "2026-11-11T17:00:00Z", "change": "moved"}, "Meeting moved"),
        # R2 IN-03: a series time change (a new time or a weekly→biweekly switch) moved nothing.
        ({"scope": "series", "old_start": None, "change": "retimed"}, "Meeting time changed"),
        (
            {"scope": "series", "old_start": "2026-11-12T16:00:00Z", "change": "retimed"},
            "Meeting time changed",
        ),
    ],
)
async def test_a_meeting_back_on_after_a_skip_is_never_worded_moved(lead, member, payload, words):
    """R1 WR-05: a `meeting_changed` notice with `change: back_on` (a restore or a move of a
    skipped occurrence) reads "Meeting is back on"; R2 IN-03: `retimed` reads "Meeting time
    changed"."""
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead)
    await meeting_notice(member, meeting_id, "meeting_changed", at=NOW, **payload)

    api = FakeBotApi()
    await tick(api)

    assert _only_text(api, MEMBER_CHAT).startswith(f"<b>{words}</b> · Retro")


async def _queue_only(now) -> None:
    """The fan-out alone (no send): the DM row waits `pending`, as one held for the night."""
    async with SessionLocal() as db:
        await telegram_outbox_service.fanout(db, now=now, enabled=True)
        await db.commit()


async def _as(user: User, fn, /, **kwargs) -> None:
    async with SessionLocal() as db:
        actor = await db.get(User, user.id)
        with _travel(NOW):
            await fn(db, actor=actor, now=NOW, **kwargs)
        await db.commit()


async def _stale_by(change: str, lead: User, member: User, meeting_id: int) -> None:
    day = {"meeting_id": meeting_id, "date_raw": "2026-11-12"}
    if change == "cancel":
        await _as(lead, meeting_service.cancel_meeting, meeting_id=meeting_id)
    elif change == "skip":
        await _as(lead, meeting_service.set_exception, action="skip", **day)
    elif change == "move":
        await _as(
            lead,
            meeting_service.set_exception,
            action="move",
            start_local="2026-11-12T21:30",
            **day,
        )
    elif change == "retime":
        async with SessionLocal() as db:
            from src.models import Meeting

            revision = (await db.get(Meeting, meeting_id)).revision
        await _as(
            lead,
            meeting_service.update_meeting,
            meeting_id=meeting_id,
            changes={"revision": revision, "start_local": "2026-11-12T19:00"},
        )
    elif change == "removed":
        async with SessionLocal() as db:
            from src.models import Meeting

            revision = (await db.get(Meeting, meeting_id)).revision
        await _as(
            lead,
            meeting_service.update_meeting,
            meeting_id=meeting_id,
            changes={"revision": revision, "attendee_ids": [lead.id]},
        )
    elif change == "cant":
        await _as(member, meeting_service.set_rsvp, response="cant", **day)


@pytest.mark.parametrize(
    ("reason", "change"),
    [
        ("meeting_reminder", "cancel"),
        ("meeting_reminder", "skip"),
        ("meeting_reminder", "move"),
        ("meeting_reminder", "retime"),
        ("meeting_reminder", "removed"),
        ("meeting_reminder", "cant"),
        ("meeting_created", "cancel"),
        ("meeting_changed", "move"),
        ("meeting_changed", "removed"),
        ("meeting_rsvp", "skip"),
    ],
)
async def test_a_queued_meeting_dm_that_no_longer_holds_fails_at_claim(
    lead, member, reason, change
):
    """R1 WR-02: a meeting DM is rendered at fan-out and may wait (the quiet hours); the claim
    reads the meeting again and fails the row `meeting_changed`, body nulled, instead of sending
    the old time and a Join link."""
    await link(member, MEMBER_CHAT)
    await link(lead, LEAD_CHAT)
    meeting_id = await new_meeting(lead, audience="selected", attendee_ids=[member.id, lead.id])
    to = lead if reason == "meeting_rsvp" else member
    extra = {"lead": "24h"} if reason == "meeting_reminder" else {}
    if reason == "meeting_rsvp":
        extra = {"response": "cant", "reason": None}
    await meeting_notice(
        to, meeting_id, reason, at=NOW, subject_user_id=member.id, old_start=None, **extra
    )
    await _queue_only(NOW)
    await _stale_by(change, lead, member, meeting_id)

    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(minutes=1))

    assert api.bodies("sendMessage") == []
    (row,) = [r for r in await dm_rows() if r.user_id == to.id]
    assert (row.status, row.last_error, row.body_html) == ("failed", "meeting_changed", None)


async def test_a_queued_meeting_dm_that_still_holds_is_sent(lead, member):
    """R1 WR-02, the control: an answer of going, a cosmetic edit and another occurrence's skip
    change nothing about this reminder."""
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead)
    await meeting_notice(member, meeting_id, "meeting_reminder", at=NOW, lead="24h")
    await _queue_only(NOW)
    await _as(
        member,
        meeting_service.set_rsvp,
        meeting_id=meeting_id,
        date_raw="2026-11-12",
        response="going",
    )
    await _as(
        lead,
        meeting_service.set_exception,
        meeting_id=meeting_id,
        date_raw="2026-11-19",
        action="skip",
    )

    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(minutes=1))

    assert _only_text(api, MEMBER_CHAT).startswith("<b>Reminder</b> · Retro")
    (row,) = await dm_rows()
    assert (row.status, row.last_error) == ("sent", None)


@pytest.mark.parametrize(
    ("reason", "change", "sent"),
    [
        # The four R2 probe cases: the next call skipped or moved, the series fact still holds.
        ("meeting_created", "skip", True),
        ("meeting_created", "move", True),
        ("meeting_changed", "skip", True),
        ("meeting_changed", "move", True),
        # A series notice is stale only when the series is cancelled or the reader taken off.
        ("meeting_created", "cancel", False),
        ("meeting_created", "removed", False),
        ("meeting_changed", "cancel", False),
        ("meeting_changed", "removed", False),
    ],
)
async def test_a_queued_series_dm_is_rechecked_against_the_series_not_its_next_call(
    lead, member, reason, change, sent
):
    """R2 WR-02: an invite (`meeting_created`) or a series time change (`meeting_changed`, scope
    `series`) names the first occurrence not yet started only as "the next call". A skip or a
    move of that occurrence has its own notice and never fails the invite or the new time."""
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead, audience="selected", attendee_ids=[member.id, lead.id])
    extra = (
        {"change": "retimed", "old_start": "2026-11-12T16:00:00Z"}
        if reason == "meeting_changed"
        else {"old_start": None}
    )
    await meeting_notice(member, meeting_id, reason, at=NOW, scope="series", **extra)
    await _queue_only(NOW)
    await _stale_by(change, lead, member, meeting_id)

    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(minutes=1))

    (row,) = [r for r in await dm_rows() if r.user_id == member.id]
    if sent:
        assert (row.status, row.last_error) == ("sent", None)
        assert "Retro" in _only_text(api, MEMBER_CHAT)
    else:
        assert api.bodies("sendMessage") == []
        assert (row.status, row.last_error, row.body_html) == ("failed", "meeting_changed", None)


@pytest.mark.parametrize(
    ("reason", "moved_to", "claim_at", "sent"),
    [
        # Moved earlier (Wed 14:00 Moscow, 11:00Z) and already started at the claim: failed.
        ("meeting_created", "2026-11-11T14:00", NOW + timedelta(hours=2, minutes=30), False),
        ("meeting_changed", "2026-11-11T14:00", NOW + timedelta(hours=2, minutes=30), False),
        # Moved earlier but not started yet at the claim: still sent.
        ("meeting_created", "2026-11-11T14:00", NOW + timedelta(hours=1), True),
        # Moved later: sent (R2 WR-02).
        ("meeting_created", "2026-11-12T21:30", NOW + timedelta(hours=2, minutes=30), True),
    ],
)
async def test_a_series_dm_whose_named_call_already_started_is_dropped(
    lead, member, reason, moved_to, claim_at, sent
):
    """R3 WR-04: a series notice held in the outbox names "the next call"; moved earlier and
    already under way (or over) at the claim, the DM would print a past time and a Join, so it
    fails `meeting_changed`. The move has its own notice."""
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead, audience="selected", attendee_ids=[member.id, lead.id])
    extra = (
        {"change": "retimed", "old_start": "2026-11-12T16:00:00Z"}
        if reason == "meeting_changed"
        else {"old_start": None}
    )
    await meeting_notice(member, meeting_id, reason, at=NOW, scope="series", **extra)
    await _queue_only(NOW)
    await move_occurrence(lead, meeting_id, "2026-11-12", moved_to)

    api = FakeBotApi()
    await tick(api, now=claim_at)

    (row,) = [r for r in await dm_rows() if r.user_id == member.id]
    if sent:
        assert (row.status, row.last_error) == ("sent", None)
    else:
        assert api.bodies("sendMessage") == []
        assert (row.status, row.last_error, row.body_html) == ("failed", "meeting_changed", None)


async def test_a_meeting_notice_older_than_the_max_age_gets_no_row(lead, member):
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead)
    await meeting_notice(member, meeting_id, "meeting_created", at=NOW)

    api = FakeBotApi()
    await tick(api, now=NOW + settings.TELEGRAM_DM_MAX_AGE + timedelta(seconds=1))

    assert await dms() == []
    assert api.bodies("sendMessage") == []
    assert await watermark() == await top_notice()


async def test_a_moved_occurrence_reads_its_new_time(lead, member):
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead)
    new_start = RETRO_START + timedelta(hours=1, minutes=30)  # 21:30 Moscow time
    await move_occurrence(lead, meeting_id, "2026-11-12", "2026-11-12T21:30")  # R1 WR-02: real
    await meeting_notice(
        member,
        meeting_id,
        "meeting_changed",
        at=NOW,
        start=new_start,
        old_start="2026-11-12T17:00:00Z",
    )

    api = FakeBotApi()
    await tick(api)

    text = _only_text(api, MEMBER_CHAT)
    assert text.startswith(
        "<b>Meeting moved</b> · Retro &lt;b&gt;&amp;&lt;/b&gt; · Thu 12 Nov 21:30"
    )
    assert "20:00" not in text
    assert ">Join</a>" in text


async def test_someone_taken_off_a_meeting_reads_no_longer_invited_and_gets_no_join(
    lead, member, bob
):
    await link(member, MEMBER_CHAT)
    await link(bob, BOB_CHAT)
    # A selected meeting the member is no longer on: they cannot see it any more, so the line
    # keeps the notice's title snapshot and never carries the call link.
    hidden = await new_meeting(lead, audience="selected", attendee_ids=[bob.id])
    team = await new_meeting(lead, title="Weekly sync")
    removed = {"scope": "removed", "lost_dates": ["2026-11-12", "2026-11-19"]}
    await meeting_notice(member, hidden, "meeting_cancelled", at=NOW, **removed, title="Old retro")
    await meeting_notice(bob, team, "meeting_cancelled", at=NOW, **removed)

    api = FakeBotApi()
    await tick(api)

    for chat, title in ((MEMBER_CHAT, "Old retro"), (BOB_CHAT, "Weekly sync")):
        text = _only_text(api, chat)
        assert text.startswith(f"<b>Meeting cancelled</b> · {title} · Thu 12 Nov 20:00")
        assert text.endswith("\nYou're no longer invited")
        assert "Join" not in text and "meet.example.com" not in text


async def test_an_rsvp_alert_names_who_cannot_make_it_and_why(lead, member, mk_user):
    await link(lead, LEAD_CHAT)
    olya = await mk_user("olya", "Olya")
    meeting_id = await new_meeting(lead)
    await meeting_notice(
        lead,
        meeting_id,
        "meeting_rsvp",
        at=NOW,
        subject_user_id=olya.id,
        response="cant",
        reason="At work until 21:00",
    )
    await meeting_notice(
        lead,
        meeting_id,
        "meeting_rsvp",
        at=NOW,
        subject_user_id=member.id,
        response="cant",
        reason=None,
    )

    api = FakeBotApi()
    await tick(api)

    text = _only_text(api, LEAD_CHAT)
    assert "<b>Can't make it</b> · Retro &lt;b&gt;&amp;&lt;/b&gt; · Thu 12 Nov 20:00" in text
    assert "\nOlya: At work until 21:00" in text
    assert "\nMember\n" in text or text.endswith("\nMember")
    assert "Join" not in text


async def test_a_notice_whose_meeting_is_gone_has_no_title_and_no_link(member):
    await link(member, MEMBER_CHAT)
    await set_zone(member, "Asia/Yekaterinburg")
    await meeting_notice(member, None, "meeting_created", at=NOW)

    api = FakeBotApi()
    await tick(api)

    assert _only_text(api, MEMBER_CHAT) == ("<b>New meeting</b> · A meeting · Thu 12 Nov 22:00")


async def test_a_meeting_notice_whose_start_has_passed_gets_no_row(lead, member):
    await link(member, MEMBER_CHAT)
    meeting_id = await new_meeting(lead)
    await meeting_notice(member, meeting_id, "meeting_created", at=NOW, start=NOW)
    await meeting_notice(
        member, meeting_id, "meeting_changed", at=NOW, start=NOW - timedelta(minutes=1)
    )
    later = await meeting_notice(
        member, meeting_id, "meeting_cancelled", at=NOW, start=NOW + timedelta(minutes=1)
    )

    api = FakeBotApi()
    await tick(api)

    (row,) = await dm_rows()
    assert (row.notification_id, row.expires_at) == (later, NOW + timedelta(minutes=1))
    assert await watermark() == await top_notice()


async def test_a_ticket_dm_row_has_no_expiry_and_no_bypass(client, lead, member, login):
    await link(member, MEMBER_CHAT)
    auth = await sign_in(client, login, lead)
    await new_ticket(client, auth, assignees=[member.id])

    await tick(FakeBotApi())

    (row,) = await dm_rows()
    assert (row.expires_at, row.quiet_bypass) == (None, False)
