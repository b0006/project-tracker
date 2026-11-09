"""Posting the team report to the team Telegram chat (Phase 6, TG-03, TG-04; D-10, D-11, D-20,
D-21, D-23; A7, A8, A9, A15, A23).

The lead previews the exact messages, confirms, and the worker posts them in order to the bound
chat (and topic). Every Telegram client runs on the fake Bot API (`telegram_helpers`,
`httpx.MockTransport`): no test reaches the network. Time is pinned at 12:00 Moscow time on a
Wednesday of 2026-W46 (`test_telegram_outbox.NOW`); REST calls run inside `_travel(...)`.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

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
    """Bind the team chat as the poll would have: the old binding ends (its waiting parts fail
    `chat_changed`) and the binding generation moves on (outbox HI-02)."""
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        await telegram_service._end_binding(db, row)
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
    """POST the team report. A confirm without an explicit `text_sha256` or `binding_gen` first
    previews (at the same time) and sends that preview's fingerprint and binding generation
    back, as the UI does (outbox WR-05, review round 2 WR-01)."""
    with _travel(at):
        if confirm and ("text_sha256" not in body or "binding_gen" not in body):
            preview = await client.post(URL, json={"cycle": "current"}, headers=auth)
            if preview.status_code == 200:
                body.setdefault("text_sha256", preview.json()["text_sha256"])
                body.setdefault("binding_gen", preview.json()["binding_gen"])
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
    # r:<binding gen>:<cycle>:<sha256 of the text> (outbox HI-02); the first bind is gen 1.
    assert row.post_key == f"r:1:2026-W46:{preview['text_sha256']}"
    assert (row.binding_gen, row.chat_title) == (1, TITLE)
    assert preview["text_sha256"] == hashlib.sha256(team["team_text"].encode()).hexdigest()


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


def _labels(messages: list[dict]) -> list[str]:
    """`k/N` of each part sent: part 1 opens with the header, the others with `(k/N)`."""
    out = []
    for m in messages:
        text = m["text"]
        out.append(text[1 : text.index(")")] if text.startswith("(") else "1/3")
    return out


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
    # The chat title is the group's own text: only in the extras, never in the detail
    # (review round 2 WR-03).
    assert body["chat_title"] == TITLE and TITLE not in body["detail"]
    assert body["detail"].startswith("This exact report is already in the team chat")
    assert body["unknown_parts"] == []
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


async def test_403_on_part_2_breaks_the_chat_and_a_repost_after_a_rebind_sends_every_part(
    three_parts, client
):
    """outbox HI-02: after a 403 the chat is broken, a confirm is 409 `team_chat_broken`, and
    once the lead binds a chat again the same text is a new posting there: all three parts go
    to the new chat, never only the parts the old chat missed."""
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
    rows = await team_rows()
    assert rows[0].body_html is None  # sent
    assert all(r.body_html for r in rows[1:])  # kept for a re-post (WR-04)
    with _travel(T0):
        chat = (await client.get("/api/v1/telegram/team-chat", headers=three_parts)).json()
    assert (chat["broken"], chat["last_error"]) == (True, "http_403")

    # While the chat is broken the preview works but a confirm is refused, nothing written.
    preview = (await post(client, three_parts, at=T0 + timedelta(minutes=1))).json()
    assert preview["posted"] is None
    r = await post(client, three_parts, confirm=True, at=T0 + timedelta(minutes=1))
    assert (r.status_code, r.json()["code"]) == (409, "team_chat_broken")
    assert [s for _, s, _ in await _statuses()] == ["sent", "failed", "failed"]

    # The lead binds another chat: the same text is a new posting there, all three parts.
    await bind_team(OTHER_CHAT, title="Другой чат")
    later = T0 + timedelta(minutes=2)
    preview = (await post(client, three_parts, at=later)).json()
    assert (preview["posted"], preview["chat_title"]) == (None, "Другой чат")
    r = await post(client, three_parts, confirm=True, at=later)
    assert r.status_code == 200, r.text
    assert r.json()["queued"] == 3
    for s in (0, 5, 10):
        await tick(api, now=later + timedelta(seconds=s))
    assert _labels(api.sent_to(OTHER_CHAT)) == ["1/3", "2/3", "3/3"]
    assert len(api.sent_to(TEAM_CHAT)) == 2  # the old chat got nothing more
    done = (await post(client, three_parts, at=later + timedelta(minutes=1))).json()
    assert done["posted"]["chat_title"] == "Другой чат"


async def test_a_repost_of_the_same_binding_resends_only_the_parts_that_surely_failed(
    three_parts, client, monkeypatch: pytest.MonkeyPatch
):
    """outbox WR-04, WR-08: a 5xx run on part 2 fails 2 and 3; a re-post on the same binding
    sends 2 and 3 again with the bodies stored at the first confirm (a changed text budget does
    not re-split them), and 1 is not sent again."""
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    api.answers["sendMessage"] += [ok({"message_id": 1}), err(400, "Bad Request: oops")]
    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(seconds=5))
    assert await _statuses() == [
        (1, "sent", None),
        (2, "failed", "http_400"),
        (3, "failed", "previous_part_failed"),
    ]
    stored = [r.body_html for r in (await team_rows())[1:]]
    # The budget changes before the re-post: the stored split is kept all the same.
    monkeypatch.setattr(settings, "TELEGRAM_TEXT_BUDGET", 4000)
    later = T0 + timedelta(minutes=1)
    r = await post(client, three_parts, confirm=True, at=later)
    assert r.status_code == 200, r.text
    assert (r.json()["queued"], r.json()["unknown_parts"]) == (2, [])
    rows = await team_rows()
    assert [r.body_html for r in rows[1:]] == stored
    assert (rows[1].parts, rows[2].parts) == (3, 3)
    for s in (0, 5):
        await tick(api, now=later + timedelta(seconds=s))
    assert _labels(api.sent_to(TEAM_CHAT)) == ["1/3", "2/3", "2/3", "3/3"]
    assert [s for _, s, _ in await _statuses()] == ["sent", "sent", "sent"]


async def test_a_part_with_an_unknown_outcome_is_listed_and_never_resent(three_parts, client):
    """outbox WR-08: part 2 timed out after it was written (it may be in the chat). A re-post
    sends only part 3, which surely never left; part 2 stays `unknown_outcome` and is listed."""
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    await tick(api, now=T0)
    api.raises["sendMessage"].append(httpx.ReadTimeout)
    await tick(api, now=T0 + timedelta(seconds=5))
    assert await _statuses() == [
        (1, "sent", None),
        (2, "failed", "unknown_outcome"),
        (3, "failed", "previous_part_failed"),
    ]
    later = T0 + timedelta(minutes=1)
    preview = (await post(client, three_parts, at=later)).json()
    assert (preview["posted"], preview["unknown_parts"]) == (None, [2])
    r = await post(client, three_parts, confirm=True, at=later)
    assert r.status_code == 200, r.text
    assert (r.json()["queued"], r.json()["unknown_parts"]) == (1, [2])
    await tick(api, now=later)
    # The timed-out part 2 went out once (it may be in the chat); only part 3 follows.
    assert _labels(api.sent_to(TEAM_CHAT)) == ["1/3", "2/3", "3/3"]
    assert await _statuses() == [
        (1, "sent", None),
        (2, "failed", "unknown_outcome"),
        (3, "sent", None),
    ]
    # Now nothing surely failed: the posting counts as posted, a confirm is already_posted.
    again = await post(client, three_parts, confirm=True, at=later + timedelta(minutes=1))
    assert (again.status_code, again.json()["code"]) == (409, "already_posted")
    assert again.json()["chat_title"] == TITLE
    # R2-IN-06: part 2 may be missing, so the refusal does not state the posting as fact.
    assert again.json()["unknown_parts"] == [2]
    detail = again.json()["detail"]
    assert "may already be in the team chat" in detail and "part 2" in detail
    assert "connect the team chat again" in detail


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


async def test_a_rebind_fails_the_queued_parts_and_sends_nothing_to_either_chat(
    client, alice, lead, login
):
    """outbox HI-02 (replaces "the chat is read at claim time"): parts confirmed for one binding
    never go to the next one. The rebind fails them `chat_changed`, the preview no longer says
    posted, and the old text can be posted to the new chat as a new posting."""
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    assert (await post(client, auth, confirm=True)).status_code == 200
    await bind_team(OTHER_CHAT, thread_id=7, title="New chat")  # the lead rebinds before the send
    api = FakeBotApi()
    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(minutes=5))
    assert api.sent_to(TEAM_CHAT) == []
    assert api.sent_to(OTHER_CHAT) == []
    assert await _statuses() == [(1, "failed", "chat_changed")]
    preview = (await post(client, auth, at=T0 + timedelta(minutes=6))).json()
    assert (preview["posted"], preview["chat_title"]) == (None, "New chat")


async def test_an_unbind_and_a_removed_bot_fail_the_waiting_parts_at_once(three_parts, client):
    await post(client, three_parts, confirm=True)
    async with SessionLocal() as db:  # the bot is removed from the chat before any send
        await telegram_service._on_my_chat_member(
            db,
            telegram_service.TgChatMemberUpdated.model_validate(
                {
                    "chat": {"id": TEAM_CHAT, "type": "supergroup", "title": TITLE},
                    "new_chat_member": {"status": "kicked"},
                }
            ),
            now=T0,
        )
        await db.commit()
    assert [(s, e) for _, s, e in await _statuses()] == [("failed", "bot_removed")] * 3
    preview = (await post(client, three_parts, at=T0)).json()
    assert preview["posted"] is None

    await bind_team(bound_by=None)  # bound again: a new posting
    assert (await post(client, three_parts, confirm=True, at=T0)).status_code == 200
    with _travel(T0):
        r = await client.delete("/api/v1/telegram/team-chat", headers=three_parts)
    assert r.status_code == 204
    statuses = await _statuses()
    assert [e for _, s, e in statuses if s == "failed"].count("chat_changed") == 3
    api = FakeBotApi()
    await tick(api, now=T0 + timedelta(seconds=5))
    assert api.bodies("sendMessage") == []


# ── review round 1: the preview's fingerprint, one posting at a time, bounded moves ────────


async def test_a_confirm_needs_the_previews_fingerprint_and_refuses_a_changed_report(
    client, alice, bob, lead, login
):
    """outbox WR-05, ui WR-03: the confirm posts only the text the lead previewed."""
    await seed_state()
    await bind_team(bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    preview = (await post(client, auth)).json()
    old_sha = preview["text_sha256"]

    r = await post(client, auth, confirm=True, text_sha256=None)
    assert (r.status_code, r.json()["code"]) == (422, "text_sha256_required")

    with _travel(NOW):  # a teammate submits between the preview and the confirm
        await _submit(client, await login(client, bob.username))
    r = await post(client, auth, confirm=True, text_sha256=old_sha)
    assert (r.status_code, r.json()["code"]) == (409, "report_changed")
    fresh = r.json()["text_sha256"]
    assert fresh != old_sha
    assert await team_rows() == []  # nothing queued

    r = await post(client, auth, confirm=True, text_sha256=fresh)
    assert r.status_code == 200, r.text
    assert r.json()["queued"] == 1


async def test_a_confirm_needs_the_previews_binding_and_refuses_a_chat_bound_since(
    client, alice, lead, login
):
    """review round 2 WR-01: the preview shows chat A; another chat is bound before the
    confirm. The confirm with the preview's `text_sha256` and `binding_gen` is 409
    `team_chat_changed`, nothing is queued and nothing reaches either chat; a confirm without
    `binding_gen` is 422 `binding_gen_required`."""
    await seed_state()
    await bind_team(title="Team A", bound_by=lead.id)
    with _travel(NOW):
        await _submit(client, await login(client, alice.username))
        auth = await login(client, lead.username)
    preview = (await post(client, auth)).json()
    assert preview["chat_title"] == "Team A"
    assert preview["binding_gen"] == (await _state()).team_binding_gen

    r = await post(client, auth, confirm=True, text_sha256=preview["text_sha256"], binding_gen=None)
    assert (r.status_code, r.json()["code"]) == (422, "binding_gen_required")

    await bind_team(OTHER_CHAT, title="Wide course group", bound_by=lead.id)
    r = await post(
        client,
        auth,
        confirm=True,
        text_sha256=preview["text_sha256"],
        binding_gen=preview["binding_gen"],
    )
    assert (r.status_code, r.json()["code"]) == (409, "team_chat_changed")
    assert r.json()["binding_gen"] == preview["binding_gen"] + 1
    assert "Wide course group" not in r.json()["detail"]
    assert await team_rows() == []
    api = FakeBotApi()
    await tick(api, now=NOW + timedelta(seconds=5))
    assert api.sent_to(TEAM_CHAT) == [] and api.sent_to(OTHER_CHAT) == []

    # The same chat bound again (a new topic, say) is a new binding too.
    fresh = (await post(client, auth)).json()
    assert fresh["chat_title"] == "Wide course group"
    await bind_team(OTHER_CHAT, title="Wide course group", bound_by=lead.id)
    r = await post(
        client,
        auth,
        confirm=True,
        text_sha256=fresh["text_sha256"],
        binding_gen=fresh["binding_gen"],
    )
    assert (r.status_code, r.json()["code"]) == (409, "team_chat_changed")

    again = (await post(client, auth)).json()
    r = await post(
        client,
        auth,
        confirm=True,
        text_sha256=again["text_sha256"],
        binding_gen=again["binding_gen"],
    )
    assert r.status_code == 200, r.text
    assert (r.json()["queued"], r.json()["binding_gen"]) == (1, again["binding_gen"])
    await tick(api, now=NOW + timedelta(seconds=10))
    assert len(api.sent_to(OTHER_CHAT)) == 1 and api.sent_to(TEAM_CHAT) == []


async def test_two_postings_never_interleave_in_the_chat(three_parts, client, carol, login):
    """outbox WR-02: while posting P1 waits on a retry for part 2, a newer posting P2 does not
    start; it goes only after P1 is done."""
    await post(client, three_parts, confirm=True)  # P1: three parts
    api = FakeBotApi()
    api.answers["sendMessage"] += [ok({"message_id": 1}), err(502, "Bad Gateway")]
    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(seconds=5))  # part 2: 502, back off 30 s
    # Carol revises her report: a new text, posting P2.
    with _travel(NOW):
        auth = await login(client, carol.username)
        report = await _open(client, auth)
        r = await client.post(
            f"/api/v1/reports/{report['id']}/submit",
            json=_body(report, done="- коротко", problems="Нет", confirm=True),
            headers=auth,
        )
        assert r.status_code == 200, r.text
    r = await post(client, three_parts, confirm=True, at=T0 + timedelta(seconds=6))
    assert r.status_code == 200, r.text
    for s in (10, 15, 20):  # P1's part 2 is still in its backoff: P2 must not start
        await tick(api, now=T0 + timedelta(seconds=s))
    assert _labels(api.sent_to(TEAM_CHAT)) == ["1/3", "2/3"]
    for s in (40, 45, 50, 55, 60, 65):
        await tick(api, now=T0 + timedelta(seconds=s))
    keys = [r.post_key for r in await team_rows() if r.status == "sent"]
    first_p2 = next(i for i, k in enumerate(keys) if k != keys[0])
    assert all(k == keys[0] for k in keys[:first_p2]) and len(keys[:first_p2]) == 3


async def test_a_repost_of_an_older_posting_waits_for_a_newer_one_in_flight(three_parts, client):
    """review round 2 WR-02: P1's part 2 failed (400), so 2 and 3 surely never arrived. A newer
    posting P2 is half sent (part 2 in a 30 s backoff) when the lead re-posts P1. P1's old rows
    (low ids) go back to `pending`, but they were queued last: P2 finishes first, then P1's
    parts 2 and 3 follow. The chat never reads P2 1/2, P1 2/3, P1 3/3, P2 2/2."""
    await post(client, three_parts, confirm=True)  # P1: three parts, queued at NOW
    api = FakeBotApi()
    api.answers["sendMessage"] += [ok({"message_id": 1}), err(400, "Bad Request: oops")]
    await tick(api, now=T0)
    await tick(api, now=T0 + timedelta(seconds=5))
    assert [s for _, s, _ in await _statuses()] == ["sent", "failed", "failed"]
    # P2 (another text, queued after P1): part 1 went out, part 2 waits out a backoff.
    gen = (await _state()).team_binding_gen
    async with SessionLocal() as db:
        for k, status in ((1, "sent"), (2, "pending")):
            db.add(
                OutboundTelegram(
                    kind="team_report",
                    dedupe_key=f"r:{gen}:2026-W46:p2:{k}",
                    post_key=f"r:{gen}:2026-W46:p2",
                    body_html=None if status == "sent" else f"({k}/2) P2",
                    part=k,
                    parts=2,
                    status=status,
                    attempts=1,
                    not_before=T0 + timedelta(seconds=40),
                    created_at=T0 + timedelta(seconds=6),
                    sent_at=T0 + timedelta(seconds=10) if status == "sent" else None,
                    binding_gen=gen,
                    cycle_key="2026-W46",
                )
            )
        await db.commit()

    r = await post(client, three_parts, confirm=True, at=T0 + timedelta(seconds=20))  # re-post P1
    assert (r.status_code, r.json()["queued"]) == (200, 2), r.text
    for s in (25, 30, 35):  # P2's part 2 is still in its backoff: P1 must not jump in
        await tick(api, now=T0 + timedelta(seconds=s))
    assert len(api.sent_to(TEAM_CHAT)) == 2  # P1 1/3 and the failed P1 2/3 only
    for s in (40, 45, 50):
        await tick(api, now=T0 + timedelta(seconds=s))
    sent = [m["text"] for m in api.sent_to(TEAM_CHAT)][2:]
    assert sent[0] == "(2/2) P2"
    assert _labels([{"text": t} for t in sent[1:]]) == ["2/3", "3/3"]
    assert [s for _, s, _ in await _statuses()] == ["sent"] * 5


async def test_repeated_supergroup_moves_are_bounded(three_parts, client):
    """outbox IN-04: Telegram answering `migrate_to_chat_id` again and again fails the part
    after two moves instead of retrying at once forever."""
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    moves = [NEW_CHAT, NEW_CHAT - 1, NEW_CHAT - 2]
    api.answers["sendMessage"] += [
        err(400, "Bad Request: group chat was upgraded", migrate_to_chat_id=m) for m in moves
    ]
    await tick(api, now=T0)
    assert len(api.bodies("sendMessage")) == 3
    assert await _statuses() == [
        (1, "failed", "too_many_migrations"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]


async def test_turning_telegram_back_on_posts_no_old_report(three_parts, client, lead, login):
    """deploy WR-03: parts that waited more than 24 h (Telegram off or down) are never posted."""
    await post(client, three_parts, confirm=True)
    api = FakeBotApi()
    await tick(api, now=T0 + telegram_outbox_service.TEAM_PART_MAX_AGE + timedelta(minutes=1))
    assert api.sent_to(TEAM_CHAT) == []
    assert await _statuses() == [
        (1, "failed", "expired"),
        (2, "failed", "previous_part_failed"),
        (3, "failed", "previous_part_failed"),
    ]
    later = T0 + timedelta(hours=25)
    with _travel(later):  # a fresh session: the morning's access token has expired
        auth = await login(client, lead.username)
    preview = (await post(client, auth, at=later)).json()
    assert preview["posted"] is None  # the lead may post it again, due now
    assert (await post(client, auth, confirm=True, at=later)).json()["queued"] == 3
    await tick(api, now=later)
    assert len(api.sent_to(TEAM_CHAT)) == 1


# ── review round 2: the record's same-binding test ─────────────────────────────────────────


async def _claim_one_part_then_rebind_the_same_chat() -> telegram_outbox_service.TeamPartClaim:
    """A part of generation N is claimed (in flight); the same chat is bound again (N + 1)."""
    await seed_state()
    await bind_team()
    gen = (await _state()).team_binding_gen
    async with SessionLocal() as db:
        db.add(
            OutboundTelegram(
                kind="team_report",
                dedupe_key=f"r:{gen}:2026-W46:x:1",
                post_key=f"r:{gen}:2026-W46:x",
                body_html="<b>x</b>",
                part=1,
                parts=1,
                status="pending",
                attempts=0,
                not_before=NOW - timedelta(minutes=1),
                created_at=NOW - timedelta(minutes=1),
                binding_gen=gen,
                cycle_key="2026-W46",
            )
        )
        await db.commit()
    async with SessionLocal() as db:
        claim = await telegram_outbox_service.claim_next_team_part(db, now=NOW)
        await db.commit()
    assert claim is not None and claim.binding_gen == gen
    await bind_team()  # the same chat, a new generation
    assert (await _state()).team_binding_gen == gen + 1
    return claim


@pytest.mark.parametrize(
    ("outcome", "error", "migrate_to"),
    [("forbidden", "http_403", None), ("migrated", "migrated", NEW_CHAT)],
)
async def test_a_stale_answer_never_breaks_or_moves_a_same_chat_rebind(
    lead, outcome, error, migrate_to
):
    """review round 2 R2-IN-01: a 403 or a supergroup move for a part of the old generation of
    the same chat leaves the new binding alone: not broken, not moved."""
    claim = await _claim_one_part_then_rebind_the_same_chat()
    result = SimpleNamespace(outcome=outcome, error=error, retry_after=None, migrate_to=migrate_to)
    async with SessionLocal() as db:
        await telegram_outbox_service.record_team_part(db, claim, result, now=NOW)
        await db.commit()
    state = await _state()
    assert state.team_last_error is None
    assert state.team_chat_id == TEAM_CHAT
    async with SessionLocal() as db:  # a moved stale part never goes out: the claim fails it
        assert await telegram_outbox_service.claim_next_team_part(db, now=NOW) is None
        await db.commit()
    (row,) = await team_rows()
    assert row.status == "failed"
