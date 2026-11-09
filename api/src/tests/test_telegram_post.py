"""Posting the team report to the team Telegram chat (Phase 6, TG-03, TG-04; D-10, D-11, D-20,
D-21, D-23; A7, A8, A9, A15, A23).

The lead previews the exact messages, confirms, and the worker posts them in order to the bound
chat (and topic). Every Telegram client runs on the fake Bot API (`telegram_helpers`,
`httpx.MockTransport`): no test reaches the network. Time is pinned at 12:00 Moscow time on a
Wednesday of 2026-W46 (`test_telegram_outbox.NOW`); REST calls run inside `_travel(...)`.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_format import visible_text
from src.models import OutboundTelegram
from src.services import telegram_outbox_service, telegram_service
from src.worker import telegram_outbox as tg_outbox

from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err, ok
from .test_reports import _body, _open, _travel
from .test_reports_team import _submit
from .test_telegram_outbox import (  # noqa: F401  (_fresh_process_state is an autouse fixture)
    NOW,
    _fresh_process_state,
    seed_state,
    tick,
)

TEAM_CHAT = -1001111111111
TOPIC = 55
TITLE = "Еженедельные отчёты"
URL = "/api/v1/reports/team/telegram"


@pytest.fixture(autouse=True)
def _telegram_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """The api side sees a bot token (the worker side gets its fake client from `tick`)."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)


async def bind_team(
    chat_id: int = TEAM_CHAT,
    *,
    thread_id: int | None = None,
    title: str = TITLE,
    bound_by: int | None = None,
) -> None:
    """Bind the team chat as the poll would have."""
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.team_chat_id = chat_id
        row.team_thread_id = thread_id
        row.team_chat_title = title
        row.team_bound_by = bound_by
        row.team_bound_at = NOW
        row.team_last_error = None
        await db.commit()


async def team_rows() -> list[OutboundTelegram]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(OutboundTelegram)
                    .where(OutboundTelegram.kind == "team_report")
                    .order_by(OutboundTelegram.id)
                )
            )
            .scalars()
            .all()
        )


async def post(
    client: AsyncClient, auth: dict, *, confirm: bool = False, at: datetime = NOW, **body
):
    with _travel(at):
        return await client.post(
            URL, json={"cycle": "current", "confirm": confirm, **body}, headers=auth
        )


async def test_tracer_preview_then_post_reaches_the_topic(client, alice, bob, lead, login):
    await seed_state()
    await bind_team(thread_id=TOPIC, bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        await _submit(client, await login(client, bob.username))
        auth = await login(client, lead.username)
        team = (await client.get("/api/v1/reports/team", headers=auth)).json()

    r = await post(client, auth)
    assert r.status_code == 200, r.text
    preview = r.json()
    assert preview["applied"] is False
    assert preview["cycle_key"] == "2026-W46"
    assert preview["chat_title"] == TITLE
    assert (preview["submitted"], preview["expected"]) == (2, 2)
    assert preview["posted"] is None
    assert preview["queued"] == 0
    (part,) = preview["parts"]
    assert part["text"] == team["team_text"]
    assert part["chars"] == len(team["team_text"].encode("utf-16-le")) // 2
    assert "chat_id" not in r.text and str(TEAM_CHAT) not in r.text
    assert await team_rows() == []  # the preview writes nothing

    r = await post(client, auth, confirm=True)
    assert r.status_code == 200, r.text
    done = r.json()
    assert (done["applied"], done["queued"], done["chat_title"]) == (True, 1, TITLE)
    assert done["posted"]["posted_by"] == lead.name

    api = FakeBotApi()
    result = await tick(api, now=NOW + timedelta(seconds=5))

    assert result.ok is True
    (msg,) = api.sent_to(TEAM_CHAT)
    assert msg["parse_mode"] == "HTML"
    assert msg["message_thread_id"] == TOPIC
    assert msg["link_preview_options"] == {"is_disabled": True}
    assert visible_text(msg["text"]) == part["text"]
    assert msg["text"].startswith("<b>Еженедельный отчёт · 2026-W46")
    (row,) = await team_rows()
    assert row.status == "sent"
    assert row.body_html is None
    assert (row.part, row.parts, row.posted_by, row.cycle_key) == (1, 1, lead.id, "2026-W46")
    assert row.dedupe_key == row.post_key + ":1"
    assert row.post_key.startswith("r:2026-W46:") and len(row.post_key) == len("r:2026-W46:") + 64


# ── refusals, ordering and failures (Task 3) ─────────────────────────────────

THREE_PARTS_BUDGET = 500  # the lowest TELEGRAM_TEXT_BUDGET allowed: one member block per part
NEW_CHAT = -1002222222222
OTHER_CHAT = -1003333333333
T0 = NOW + timedelta(seconds=5)
# No `UL-n` key: a submit refuses keys of tickets that do not exist.
LONG_DONE = "\n".join(f"- пункт {j} " + "задача " * 6 for j in range(1, 6))


async def _three_members(client, login, members) -> None:
    for user in members:
        with _travel(NOW):
            auth = await login(client, user.username)
            report = await _open(client, auth)
            r = await client.post(
                f"/api/v1/reports/{report['id']}/submit",
                json=_body(report, done=LONG_DONE, problems="Нет", confirm=True),
                headers=auth,
            )
        assert r.status_code == 200, r.text


@pytest.fixture
async def three_parts(client, alice, bob, carol, lead, login, monkeypatch) -> dict:
    """A bound team chat, three submitted members and a budget that gives three parts; returns
    the lead's auth headers."""
    monkeypatch.setattr(settings, "TELEGRAM_TEXT_BUDGET", THREE_PARTS_BUDGET)
    await seed_state()
    await bind_team(bound_by=lead.id)
    await _three_members(client, login, [alice, bob, carol])
    with _travel(NOW):
        auth = await login(client, lead.username)
    r = await post(client, auth)
    assert r.status_code == 200, r.text
    assert len(r.json()["parts"]) == 3
    return auth


async def _state():
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        await db.commit()
        return row


async def _statuses() -> list[tuple[int, str, str | None]]:
    return [(r.part, r.status, r.last_error) for r in await team_rows()]


async def test_confirm_twice_is_already_posted_and_the_preview_says_so(client, alice, lead, login):
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    assert (await post(client, auth, confirm=True)).status_code == 200

    r = await post(client, auth, confirm=True, at=NOW + timedelta(minutes=1))
    assert r.status_code == 409, r.text
    body = r.json()
    assert body["code"] == "already_posted"
    assert body["posted_by"] == lead.name
    assert datetime.fromisoformat(body["posted_at"]) == NOW
    assert lead.name in body["detail"]
    assert len(await team_rows()) == 1  # nothing queued twice

    preview = (await post(client, auth, at=NOW + timedelta(minutes=2))).json()
    assert preview["posted"]["posted_by"] == lead.name
    assert datetime.fromisoformat(preview["posted"]["posted_at"]) == NOW


async def test_a_new_submission_changes_the_text_and_may_be_posted_again(
    client, alice, bob, lead, login
):
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    assert (await post(client, auth, confirm=True)).status_code == 200
    with _travel(NOW):
        await _submit(client, await login(client, bob.username))

    preview = (await post(client, auth)).json()
    assert preview["posted"] is None
    assert (preview["submitted"], preview["expected"]) == (2, 2)
    r = await post(client, auth, confirm=True)
    assert r.status_code == 200, r.text
    assert r.json()["queued"] == 1
    rows = await team_rows()
    assert len(rows) == 2
    assert rows[0].post_key != rows[1].post_key
    assert rows[0].cycle_key == rows[1].cycle_key == "2026-W46"


async def test_refusals_come_in_order_and_a_member_is_refused_first(
    client, alice, lead, member, login, monkeypatch
):
    await seed_state()
    with _travel(NOW):
        member_auth = await login(client, member.username)
        auth = await login(client, lead.username)

    # A member is 403 before anything is checked: Telegram on, no chat, nothing submitted.
    r = await post(client, member_auth, confirm=True)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    r = await post(client, member_auth, confirm=True)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")
    r = await post(client, auth, confirm=True)
    assert (r.status_code, r.json()["code"]) == (503, "telegram_unavailable")

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    r = await post(client, auth, confirm=True)
    assert (r.status_code, r.json()["code"]) == (409, "team_chat_not_bound")

    await bind_team(bound_by=lead.id)
    r = await post(client, auth, confirm=True)
    assert (r.status_code, r.json()["code"]) == (422, "nothing_to_post")
    r = await post(client, auth)
    assert (r.status_code, r.json()["code"]) == (422, "nothing_to_post")
    assert await team_rows() == []


async def test_three_parts_go_in_order_at_least_three_seconds_apart(three_parts, client):
    r = await post(client, three_parts, confirm=True)
    assert r.json()["queued"] == 3
    api = FakeBotApi()

    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(seconds=2))  # inside the 3 s gap: nothing
    assert [m["text"][:5] for m in api.sent_to(TEAM_CHAT)] == ["<b>Еж"]
    await tick(api, now=T0 + timedelta(seconds=3))
    await tick(api, now=T0 + timedelta(seconds=3))  # the same instant again: still one
    await tick(api, now=T0 + timedelta(seconds=6))
    texts = [m["text"] for m in api.sent_to(TEAM_CHAT)]
    assert len(texts) == 3
    assert texts[1].startswith("(2/3)\n") and texts[2].startswith("(3/3)\n")
    assert [visible_text(t) for t in texts] == [p["text"] for p in r.json()["parts"]]
    assert await _statuses() == [(1, "sent", None), (2, "sent", None), (3, "sent", None)]


async def test_a_part_that_must_retry_holds_the_parts_after_it(three_parts, client):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"] += [ok({"message_id": 1}), err(502, "Bad Gateway")]

    await tick(api, now=T0)  # part 1 sent
    await tick(api, now=T0 + timedelta(seconds=5))  # part 2: 502, back off 30 s
    assert await _statuses() == [
        (1, "sent", None),
        (2, "pending", "http_502"),
        (3, "pending", None),
    ]
    for s in (10, 20, 30):
        await tick(api, now=T0 + timedelta(seconds=s))  # part 3 never jumps the queue
    assert len(api.sent_to(TEAM_CHAT)) == 2
    await tick(api, now=T0 + timedelta(seconds=36))
    await tick(api, now=T0 + timedelta(seconds=40))
    texts = [m["text"] for m in api.sent_to(TEAM_CHAT)]
    assert [t[:6] for t in texts[2:]] == ["(2/3)\n", "(3/3)\n"]
    assert [s for _, s, _ in await _statuses()] == ["sent", "sent", "sent"]


async def test_a_team_post_at_night_is_sent_at_once(client, alice, lead, login):
    night = datetime(2026, 11, 11, 20, 30, tzinfo=UTC)  # 23:30 Moscow time, quiet hours
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(night):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    assert (await post(client, auth, confirm=True, at=night)).status_code == 200
    api = FakeBotApi()
    await tick(api, now=night)
    assert len(api.sent_to(TEAM_CHAT)) == 1
    assert await _statuses() == [(1, "sent", None)]


async def test_403_on_part_2_fails_the_rest_breaks_the_chat_and_a_repost_requeues(
    three_parts, client
):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"] += [
        ok({"message_id": 1}),
        err(403, "Forbidden: bot was kicked from the supergroup chat"),
    ]
    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(seconds=5))
    assert await _statuses() == [
        (1, "sent", None),
        (2, "failed", "http_403"),
        (3, "failed", "previous_part_failed"),
    ]
    assert all(r.body_html is None for r in await team_rows())
    with _travel(T0):
        chat = (await client.get("/api/v1/telegram/team-chat", headers=three_parts)).json()
    assert (chat["broken"], chat["last_error"]) == (True, "http_403")

    # The preview no longer says posted; the confirm re-queues the failed parts (A15).
    preview = (await post(client, three_parts, at=T0 + timedelta(minutes=1))).json()
    assert preview["posted"] is None
    r = await post(client, three_parts, confirm=True, at=T0 + timedelta(minutes=1))
    assert r.status_code == 200, r.text
    assert r.json()["queued"] == 2
    assert await _statuses() == [(1, "sent", None), (2, "pending", None), (3, "pending", None)]
    rows = await team_rows()
    assert [r.attempts for r in rows[1:]] == [0, 0]
    assert all(r.body_html for r in rows[1:])

    # Nothing goes while the chat is broken; after the lead binds it again, parts 2 and 3 do.
    later = T0 + timedelta(minutes=2)
    await tick(api, now=later)
    assert len(api.sent_to(TEAM_CHAT)) == 2
    await bind_team(OTHER_CHAT)
    await tick(api, now=later + timedelta(seconds=5))
    await tick(api, now=later + timedelta(seconds=10))
    assert [m["text"][:6] for m in api.sent_to(OTHER_CHAT)] == ["(2/3)\n", "(3/3)\n"]
    assert [s for _, s, _ in await _statuses()] == ["sent", "sent", "sent"]


async def test_a_supergroup_upgrade_moves_the_binding_and_sends_the_part_at_once(
    three_parts, client
):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"].append(
        err(
            400,
            "Bad Request: group chat was upgraded to a supergroup chat",
            migrate_to_chat_id=NEW_CHAT,
        )
    )
    await tick(api, now=T0)
    assert len(api.sent_to(TEAM_CHAT)) == 1  # the refused try
    (sent,) = api.sent_to(NEW_CHAT)  # the same tick, to the new id
    assert sent["text"].startswith("<b>Еженедельный отчёт")
    state_row = await _state()
    assert (state_row.team_chat_id, state_row.team_last_error) == (NEW_CHAT, None)
    rows = await team_rows()
    assert (rows[0].status, rows[0].attempts) == ("sent", 1)


async def test_a_read_timeout_fails_the_posting_as_unknown_outcome_with_no_retry(
    three_parts, client
):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.raises["sendMessage"].append(httpx.ReadTimeout)
    await tick(api, now=T0)
    assert await _statuses() == [
        (1, "failed", "unknown_outcome"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]
    for s in (5, 60, 3600):
        await tick(api, now=T0 + timedelta(seconds=s))
    assert len(api.bodies("sendMessage")) == 1  # never sent again on its own
    assert (await _state()).team_last_error is None  # the chat is fine; the lead decides
    preview = (await post(client, three_parts, at=T0 + timedelta(hours=1))).json()
    assert preview["posted"] is None  # so the lead may post it again


async def test_a_whole_send_cut_on_a_part_is_unknown_outcome_not_a_resend(
    three_parts, client, monkeypatch: pytest.MonkeyPatch
):
    """outbox WR-01: connect + write + read can pass the 10 s whole-call cap while each phase
    stays under httpx's own limit; by then the part was written, so it is never resent."""
    monkeypatch.setattr(tg_outbox, "SEND_TIMEOUT_SECONDS", 0.05)
    await post(client, three_parts, confirm=True)

    class Hanging:
        async def call(self, method, payload, **kwargs):
            await asyncio.sleep(5)

    with _travel(T0):
        await tg_outbox.send_step(
            SessionLocal, client=Hanging(), now=T0, stop=asyncio.Event(), deadline=1e12
        )
    assert await _statuses() == [
        (1, "failed", "unknown_outcome"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]


async def test_a_team_part_whose_lease_expired_fails_as_unknown_outcome(three_parts, client):
    await post(client, three_parts, confirm=True)
    async with SessionLocal() as db:  # a worker claimed part 1 and died before recording
        claim = await telegram_outbox_service.claim_next_team_part(db, now=T0)
        await db.commit()
    assert claim is not None and claim.part == 1
    api = FakeBotApi()
    await tick(api, now=T0 + telegram_outbox_service.CLAIM_LEASE + timedelta(seconds=1))
    assert await _statuses() == [
        (1, "failed", "unknown_outcome"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]
    assert api.sent_to(TEAM_CHAT) == []


async def test_a_429_on_a_part_holds_the_whole_outbox_and_returns_the_attempt(three_parts, client):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(429, "Too Many Requests: retry after 7", retry_after=7))
    await tick(api, now=T0)
    assert tg_outbox._hold_until == T0 + timedelta(seconds=7)
    rows = await team_rows()
    assert (rows[0].status, rows[0].attempts, rows[0].last_error) == ("pending", 0, "http_429")
    await tick(api, now=T0 + timedelta(seconds=5))  # held
    assert len(api.bodies("sendMessage")) == 1
    await tick(api, now=T0 + timedelta(seconds=8))
    assert len(api.sent_to(TEAM_CHAT)) == 2
    assert (await team_rows())[0].status == "sent"


async def test_a_permanent_400_fails_the_part_and_the_rest(three_parts, client):
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(400, "Bad Request: can't parse entities"))
    await tick(api, now=T0)
    assert await _statuses() == [
        (1, "failed", "http_400"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]
    assert (await _state()).team_last_error is None


async def test_the_chat_is_read_at_claim_time(client, alice, lead, login):
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    assert (await post(client, auth, confirm=True)).status_code == 200
    await bind_team(OTHER_CHAT, thread_id=7, title="New chat")  # the lead rebinds before the send
    api = FakeBotApi()
    await tick(api, now=T0)
    assert api.sent_to(TEAM_CHAT) == []
    (msg,) = api.sent_to(OTHER_CHAT)
    assert msg["message_thread_id"] == 7
