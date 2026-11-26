"""The hourly PR digest job (Phase 12, PRD-01..PRD-03; D-01..D-09, D-12, D-13, D-17): a PR the
webhook delivers lands in the store, the next `TEAM_TZ` hour's `pr_digest` run queues one
publication for each linked lead, and the next tick's send step delivers it as one HTML DM.

Every Telegram call goes through the fake Bot API; time is passed explicitly (`pr_digest_helpers`).
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_format import esc
from src.models import OutboundTelegram, ScheduledRun, TelegramSubscription, TicketGitLink
from src.services import pr_digest_service
from src.worker import scheduler

from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    LEAD_CHAT,
    MEMBER_CHAT,
    REPO,
    TOPIC,
    deactivate,
    deliver,
    destinations,
    enable_telegram,
    link,
    msk,
    org_pr_fixture,
    outbound_rows,
    pr_digest_worker,
    seed_state,
    send_messages,
    set_review_state,
    set_role,
    store_pr,
    stored_prs,
    subscription_of,
    tick,
    unlink,
)
from .telegram_helpers import FAKE_TOKEN, FakeBotApi, err
from .test_telegram_outbox import HOSTILE

pytestmark = pytest.mark.usefixtures("pr_digest_worker")


async def _git_links() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(TicketGitLink))).scalar_one()


async def _setup(lead, member, monkeypatch) -> FakeBotApi:
    enable_telegram(monkeypatch)
    await seed_state()
    await link(lead, LEAD_CHAT)
    await link(member, MEMBER_CHAT)
    return FakeBotApi()


async def test_tracer_a_webhook_pr_reaches_the_lead_as_one_digest_and_nobody_else(
    client, lead, member, monkeypatch
):
    api = await _setup(lead, member, monkeypatch)

    # 12:00:30: the first run baselines the lead's subscription at the empty store; no row.
    first = msk(11, 12, 0, 30)
    assert (await tick(api, now=first)).ok is True
    sub = await subscription_of(lead)
    assert sub is not None and sub.enabled is True
    assert sub.state_json["committed"] == {"seq": 0, "waiting": []}
    assert sub.state_json["since"] == first.isoformat()
    assert sub.state_json.get("inflight") is None
    assert await subscription_of(member) is None
    assert await outbound_rows() == []

    # 12:10: a ready org PR that names no ticket reaches the store only.
    opened = msk(11, 12, 10)
    title = "Add login rate limit"
    await deliver(client, org_pr_fixture(31, title=title, created_at=opened), api, at=opened)
    (pr,) = await stored_prs()
    assert (pr.repo_full_name, pr.pr_number) == (REPO, 31)
    assert (pr.state, pr.review_state, pr.source) == ("open", "review_required", "webhook")
    assert pr.ready_at == opened
    assert await _git_links() == 0

    # 13:00:30: the run queues one publication for the lead; the send step ran before the job.
    run = msk(11, 13, 0, 30)
    assert (await tick(api, now=run)).ok is True
    (row,) = await outbound_rows()
    assert (row.kind, row.topic, row.user_id) == ("dm", TOPIC, lead.id)
    assert row.destination_id == sub.destination_id
    assert row.dedupe_key == f"p:{sub.id}:h:2026-11-11T13"
    assert row.notification_id is None
    assert row.expires_at == run + timedelta(minutes=55)
    assert row.status == "pending"
    assert send_messages(api, LEAD_CHAT) == []

    # 13:00:40: exactly one DM to the lead, with the built link and the escaped title.
    assert (await tick(api, now=msk(11, 13, 0, 40))).ok is True
    (msg,) = send_messages(api, LEAD_CHAT)
    assert msg["parse_mode"] == "HTML"
    assert esc(title) in msg["text"]
    assert f'href="https://github.com/{REPO}/pull/31"' in msg["text"]
    assert send_messages(api, MEMBER_CHAT) == []
    (row,) = await outbound_rows()
    assert row.status == "sent"

    # 14:00:30: nothing new since the digest went out.
    assert (await tick(api, now=msk(11, 14, 0, 30))).ok is True
    assert len(await outbound_rows()) == 1
    assert len(send_messages(api, LEAD_CHAT)) == 1


async def test_a_hostile_title_reaches_the_dm_escaped(client, lead, member, monkeypatch):
    api = await _setup(lead, member, monkeypatch)
    assert (await tick(api, now=msk(11, 12, 0, 30))).ok is True
    opened = msk(11, 12, 10)
    await deliver(client, org_pr_fixture(32, title=HOSTILE, created_at=opened), api, at=opened)
    await tick(api, now=msk(11, 13, 0, 30))
    await tick(api, now=msk(11, 13, 0, 40))
    (msg,) = send_messages(api, LEAD_CHAT)
    text = msg["text"]
    assert "Fix &lt;script&gt; &amp;" in text
    assert "<script>" not in text
    assert send_messages(api, MEMBER_CHAT) == []


# ── The switch and the period (Task 2) ────────────────────────────────────────


async def test_with_the_switch_off_the_job_writes_nothing(client, lead, member, monkeypatch):
    api = await _setup(lead, member, monkeypatch)
    monkeypatch.setattr(settings, "PR_DIGEST_ENABLED", False)
    assert (await tick(api, now=msk(11, 12, 0, 30))).ok is True
    async with SessionLocal() as db:
        runs = (
            await db.execute(
                select(func.count())
                .select_from(ScheduledRun)
                .where(ScheduledRun.job == "pr_digest")
            )
        ).scalar_one()
    assert runs == 0
    assert await destinations() == []
    assert await subscription_of(lead) is None
    assert await outbound_rows() == []


def test_the_period_is_the_team_hour():
    assert pr_digest_service.hour_key(datetime(2026, 11, 11, 9, 0, 30, tzinfo=UTC)) == (
        "h:2026-11-11T12"
    )


async def test_a_stale_period_does_nothing(lead, member, monkeypatch):
    enable_telegram(monkeypatch)
    await link(lead, LEAD_CHAT)
    now = msk(11, 13, 0, 30)
    stale = pr_digest_service.hour_key(now - timedelta(hours=1))
    async with SessionLocal() as db:
        await scheduler._run_pr_digest(db, period_key=stale, now=now)
        await db.commit()
    assert await subscription_of(lead) is None
    assert await outbound_rows() == []
    async with SessionLocal() as db:
        await scheduler._run_pr_digest(db, period_key=pr_digest_service.hour_key(now), now=now)
        await db.commit()
    assert await subscription_of(lead) is not None


# ── Delivery: the night hold and one digest in flight (12-05, D-03, D-05 revised, D-06) ──────


async def _pr(number: int, *, at: datetime) -> int:
    """A ready org PR opened (and first stored) at `at`, by someone who is not a lead."""
    return await store_pr(
        number,
        title=f"Change {number}",
        author_login="octo-dev",
        author_github_id=90_001,
        created_at=at,
    )


async def _run(now: datetime) -> None:
    """One `pr_digest_service.run` at `now` in its own session, committed (no send step)."""
    async with SessionLocal() as db:
        await pr_digest_service.run(db, now=now)
        await db.commit()


async def _topic_rows() -> list[OutboundTelegram]:
    return [r for r in await outbound_rows() if r.topic == TOPIC]


async def test_tracer_a_night_of_prs_arrives_as_one_morning_digest(
    client, lead, member, monkeypatch
):
    api = await _setup(lead, member, monkeypatch)
    assert (await tick(api, now=msk(11, 21, 0, 30))).ok is True  # the baseline, before 22:00
    baseline = (await subscription_of(lead)).state_json

    stored_at = {msk(11, 22, 10): 51, msk(12, 1, 30): 52, msk(12, 7, 45): 53}
    ids: list[int] = []
    for hour in [22, 23, 0, 1, 2, 3, 4, 5, 6, 7, 8]:
        at = msk(11 if hour >= 22 else 12, hour, 0, 30)
        for opened, number in stored_at.items():
            if at - timedelta(hours=1) < opened <= at:
                ids.append(await _pr(number, at=opened))
        assert (await tick(api, now=at)).ok is True
        assert await _topic_rows() == [], at
        assert (await subscription_of(lead)).state_json == baseline, at
    assert len(ids) == 3

    # 09:00:30: the window is over; exactly one digest is queued, covering the whole night.
    assert (await tick(api, now=msk(12, 9, 0, 30))).ok is True
    (row,) = await _topic_rows()
    assert (row.user_id, row.status) == (lead.id, "pending")
    inflight = (await subscription_of(lead)).state_json["inflight"]
    assert inflight["dedupe_key"] == row.dedupe_key
    assert inflight["seq"] == max(ids)
    assert send_messages(api, LEAD_CHAT) == []

    # 09:00:40: the next tick sends it to the lead, and to nobody else.
    assert (await tick(api, now=msk(12, 9, 0, 40))).ok is True
    assert len(send_messages(api, LEAD_CHAT)) == 1
    assert send_messages(api, MEMBER_CHAT) == []
    (row,) = await _topic_rows()
    assert row.status == "sent"

    # 10:00:30: the sent digest becomes the committed state; nothing is sent again.
    assert (await tick(api, now=msk(12, 10, 0, 30))).ok is True
    state = (await subscription_of(lead)).state_json
    assert state["committed"]["seq"] == max(ids)
    assert state["inflight"] is None
    assert len(await _topic_rows()) == 1
    assert len(send_messages(api, LEAD_CHAT)) == 1


async def _queued_once(lead, member, monkeypatch) -> tuple[int, OutboundTelegram]:
    """Baseline at 12:00:30, a PR at 12:10, the 13:00:30 run queues one digest (not sent)."""
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    first = await _pr(61, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    (row,) = await _topic_rows()
    assert row.status == "pending"
    return first, row


async def test_a_pending_digest_holds_the_subscription(lead, member, monkeypatch):
    _first, row = await _queued_once(lead, member, monkeypatch)
    before = (await subscription_of(lead)).state_json
    await _pr(62, at=msk(11, 13, 10))
    # 13:50: the 13:00 row is still pending and not yet past its expiry (13:55:30).
    await _run(msk(11, 13, 50))
    assert [r.id for r in await _topic_rows()] == [row.id]
    assert (await subscription_of(lead)).state_json == before


async def test_a_sending_digest_holds_the_subscription(lead, member, monkeypatch):
    _first, row = await _queued_once(lead, member, monkeypatch)
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram).where(OutboundTelegram.id == row.id).values(status="sending")
        )
        await db.commit()
    await _pr(62, at=msk(11, 13, 10))
    await _run(msk(11, 13, 50))
    assert [r.id for r in await _topic_rows()] == [row.id]


async def test_the_prs_of_a_failed_send_come_back_in_the_next_digest(
    client, lead, member, monkeypatch
):
    api = await _setup(lead, member, monkeypatch)
    assert (await tick(api, now=msk(11, 12, 0, 30))).ok is True
    baseline = (await subscription_of(lead)).state_json["committed"]
    first = await _pr(61, at=msk(11, 12, 10))
    assert (await tick(api, now=msk(11, 13, 0, 30))).ok is True
    api.answers["sendMessage"].append(err(400, "Bad Request: can't parse entities"))
    assert (await tick(api, now=msk(11, 13, 0, 40))).ok is True
    (failed,) = await _topic_rows()
    assert failed.status == "failed"

    assert (await tick(api, now=msk(11, 14, 0, 30))).ok is True
    failed_row, again = await _topic_rows()
    assert (failed_row.id, again.status) == (failed.id, "pending")
    state = (await subscription_of(lead)).state_json
    assert state["committed"] == baseline
    assert state["inflight"]["dedupe_key"] == again.dedupe_key
    assert state["inflight"]["seq"] == first

    assert (await tick(api, now=msk(11, 14, 0, 40))).ok is True
    assert (await _topic_rows())[-1].status == "sent"


async def test_the_prs_of_a_skipped_digest_come_back_in_the_next_digest(lead, member, monkeypatch):
    first, row = await _queued_once(lead, member, monkeypatch)
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id == row.id)
            .values(status="skipped", body_html=None, last_error="not_eligible")
        )
        await db.commit()
    await _run(msk(11, 14, 0, 30))
    _skipped, again = await _topic_rows()
    assert again.status == "pending"
    state = (await subscription_of(lead)).state_json
    assert state["committed"]["seq"] == 0
    assert state["inflight"]["seq"] == first


async def test_a_pending_digest_past_its_expiry_no_longer_holds(lead, member, monkeypatch):
    first, row = await _queued_once(lead, member, monkeypatch)
    # 14:00:30: the 13:00 row expired at 13:55:30 (review IN-07: before the next hour's run, so
    # the run never races it); it is dropped and its PR comes again in this hour's digest.
    assert row.expires_at == msk(11, 13, 55, 30)
    await _run(msk(11, 14, 0, 30))
    old, again = await _topic_rows()
    assert (old.id, again.status) == (row.id, "pending")
    assert again.dedupe_key.endswith(":h:2026-11-11T14")
    state = (await subscription_of(lead)).state_json
    assert state["committed"]["seq"] == 0
    assert state["inflight"]["seq"] == first


async def test_a_next_hour_run_a_few_seconds_early_still_sends(lead, member, monkeypatch):
    # Review IN-07: with a one-hour expiry, a run at 14:00:05 met the 13:00:30 row a few seconds
    # before its expiry, held the subscription and skipped the hour.
    first, row = await _queued_once(lead, member, monkeypatch)
    await _run(msk(11, 14, 0, 5))
    old, again = await _topic_rows()
    assert (old.id, again.status) == (row.id, "pending")
    assert (await subscription_of(lead)).state_json["inflight"]["seq"] == first


async def test_a_taken_dedupe_key_records_no_inflight(lead, member, monkeypatch):
    # Review IN-04: `queue_publication` wrote nothing, so the state must not point at a row
    # that is not this digest.
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    sub = await subscription_of(lead)
    before = sub.state_json
    await _pr(105, at=msk(11, 12, 10))
    async with SessionLocal() as db:
        db.add(
            OutboundTelegram(
                kind="dm",
                user_id=lead.id,
                destination_id=sub.destination_id,
                topic=TOPIC,
                dedupe_key=f"p:{sub.id}:h:2026-11-11T13",
                status="sent",
                created_at=msk(11, 13),
                not_before=msk(11, 13),
                expires_at=msk(11, 13, 55),
            )
        )
        await db.commit()
    await _run(msk(11, 13, 0, 30))
    assert len(await _topic_rows()) == 1
    assert (await subscription_of(lead)).state_json == before


async def test_a_sent_digest_the_prune_removed_counts_as_sent(lead, member, monkeypatch):
    first, row = await _queued_once(lead, member, monkeypatch)
    async with SessionLocal() as db:
        await db.execute(delete(OutboundTelegram).where(OutboundTelegram.id == row.id))
        await db.commit()
    await _run(msk(11, 14, 0, 30))
    assert await _topic_rows() == []
    state = (await subscription_of(lead)).state_json
    assert state["committed"]["seq"] == first
    assert state["inflight"] is None


# ── No backlog after relinking, demotion, the counts log (12-05, D-01, D-08, D-13, D-16) ──────


async def _cut_off(lead, mode: str, monkeypatch) -> None:
    if mode == "unlinked":
        await unlink(lead)
    elif mode == "dms_off":
        await link(lead, LEAD_CHAT, notify=False)
    else:
        monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")


async def _reconnect(lead, mode: str, monkeypatch) -> None:
    if mode == "no_token":
        monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    else:
        await link(lead, LEAD_CHAT)


@pytest.mark.parametrize("mode", ["unlinked", "dms_off", "no_token"])
async def test_an_undeliverable_lead_gets_no_backlog_after_relinking(
    lead, member, monkeypatch, mode
):
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    await _cut_off(lead, mode, monkeypatch)

    first = await _pr(71, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    assert await _topic_rows() == []
    assert (await subscription_of(lead)).state_json["committed"] == {
        "seq": first,
        "waiting": [first],
    }
    second = await _pr(72, at=msk(11, 13, 10))
    await _run(msk(11, 14, 0, 30))
    assert await _topic_rows() == []
    state = (await subscription_of(lead)).state_json
    assert state["committed"] == {"seq": second, "waiting": [first, second]}
    assert state["inflight"] is None

    await _reconnect(lead, mode, monkeypatch)
    await _run(msk(11, 15, 0, 30))
    assert await _topic_rows() == []
    third = await _pr(73, at=msk(11, 15, 10))
    await _run(msk(11, 16, 0, 30))
    (row,) = await _topic_rows()
    assert (await subscription_of(lead)).state_json["inflight"]["seq"] == third
    assert row.user_id == lead.id


@pytest.mark.parametrize("how", ["demoted", "deactivated"])
async def test_a_former_lead_is_unsubscribed_and_their_waiting_digest_never_sent(
    client, lead, member, monkeypatch, how
):
    api = await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    await _pr(81, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    (row,) = await _topic_rows()
    assert row.status == "pending"

    if how == "demoted":
        await set_role(lead, "member")
    else:
        await deactivate(lead)
    await _run(msk(11, 13, 0, 20) + timedelta(minutes=5))
    sub = await subscription_of(lead)
    assert sub.enabled is False
    assert sub.state_json["off"] == "not_eligible"
    assert sub.state_json["inflight"] is None

    assert (await tick(api, now=msk(11, 13, 30))).ok is True
    (row,) = await _topic_rows()
    assert (row.status, row.last_error, row.body_html) == ("skipped", "unsubscribed", None)
    assert send_messages(api, LEAD_CHAT) == []


async def test_a_lead_promoted_again_starts_from_a_fresh_baseline(lead, member, monkeypatch):
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    await set_role(lead, "member")
    await _run(msk(11, 13, 0, 30))
    assert (await subscription_of(lead)).enabled is False

    between = await _pr(91, at=msk(11, 13, 10))
    await _run(msk(11, 14, 0, 30))
    await set_role(lead, "lead")
    back = msk(11, 15, 0, 30)
    await _run(back)
    sub = await subscription_of(lead)
    assert sub.enabled is True
    assert "off" not in sub.state_json
    assert sub.state_json["since"] == back.isoformat()
    assert sub.state_json["committed"] == {"seq": between, "waiting": [between]}
    assert await _topic_rows() == []

    after = await _pr(92, at=msk(11, 15, 10))
    await _run(msk(11, 16, 0, 30))
    (row,) = await _topic_rows()
    assert (row.user_id, row.status) == (lead.id, "pending")
    assert (await subscription_of(lead)).state_json["inflight"]["seq"] == after


async def test_a_subscription_turned_off_without_the_marker_stays_off(lead, member, monkeypatch):
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    sub = await subscription_of(lead)
    async with SessionLocal() as db:
        await db.execute(
            update(TelegramSubscription)
            .where(TelegramSubscription.id == sub.id)
            .values(enabled=False)
        )
        await db.commit()
    await _pr(93, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    await set_role(lead, "member")
    await _run(msk(11, 14, 0, 30))
    await set_role(lead, "lead")
    await _run(msk(11, 15, 0, 30))
    sub = await subscription_of(lead)
    assert sub.enabled is False
    assert "off" not in sub.state_json
    assert await _topic_rows() == []


async def test_one_leads_digest_in_flight_never_holds_another_leads(
    lead, member, mk_user, monkeypatch
):
    await _setup(lead, member, monkeypatch)
    other = await mk_user("lead_two", role="lead")
    await link(other, LEAD_CHAT + 1)
    await _run(msk(11, 12, 0, 30))
    await _pr(94, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    mine, theirs = await _topic_rows()
    assert (mine.user_id, theirs.user_id) == (lead.id, other.id)
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram).where(OutboundTelegram.id == theirs.id).values(status="sent")
        )
        await db.commit()

    async with SessionLocal() as db:  # the lead's row still pending and, here, not yet expired
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id == mine.id)
            .values(expires_at=msk(11, 14, 30))
        )
        await db.commit()
    newer = await _pr(95, at=msk(11, 13, 10))
    await _run(msk(11, 14, 0, 20))
    rows = await _topic_rows()
    assert [r.user_id for r in rows] == [lead.id, other.id, other.id]
    assert rows[-1].status == "pending"
    assert (await subscription_of(other)).state_json["inflight"]["seq"] == newer


_TITLE = "Quietly rotate secrets 48213"
_LOGIN = "night-owl-dev"


def _digest_records(caplog) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.getMessage().startswith("pr digest:")]


async def test_each_run_logs_one_counts_only_line(
    client, lead, member, mk_user, monkeypatch, caplog
):
    for name in ("markdown_it", "aiosqlite"):
        logging.getLogger(name).setLevel(logging.INFO)
    caplog.set_level(logging.DEBUG)
    api = await _setup(lead, member, monkeypatch)
    second = await mk_user("lead_two", role="lead")
    third = await mk_user("lead_three", role="lead")
    await link(second, 61_717)
    await link(third, 61_718)

    await _run(msk(11, 12, 0, 30))  # three new subscriptions, nothing new
    (record,) = _digest_records(caplog)
    assert record.levelno == logging.DEBUG
    assert record.getMessage() == (
        "pr digest: queued 0, nothing new 3, held 0, not deliverable 0, disabled 0, errors 0"
    )

    await store_pr(
        48_213,
        title=_TITLE,
        author_login=_LOGIN,
        author_github_id=48_214,
        created_at=msk(11, 12, 10),
    )
    await _run(msk(11, 13, 0, 30))
    rows = {r.user_id: r for r in await _topic_rows()}
    assert set(rows) == {lead.id, second.id, third.id}
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id == rows[lead.id].id)
            .values(status="failed", body_html=None, last_error="http_400")
        )
        await db.execute(
            update(OutboundTelegram)
            .where(OutboundTelegram.id == rows[third.id].id)
            .values(status="sent")
        )
        await db.execute(  # the second lead's row still pending and, here, not yet expired
            update(OutboundTelegram)
            .where(OutboundTelegram.id == rows[second.id].id)
            .values(expires_at=msk(11, 14, 30))
        )
        await db.commit()

    seen = list(caplog.records)
    caplog.clear()
    await _run(msk(11, 14, 0, 20))  # the lead again, the second lead held, the third nothing new
    (record,) = _digest_records(caplog)
    assert record.levelno == logging.INFO
    assert record.name == "tracker.worker"
    assert record.getMessage() == (
        "pr digest: queued 1, nothing new 1, held 1, not deliverable 0, disabled 0, errors 0"
    )
    # Once an earlier test has run the worker's configure_logging, its TokenRedactingFilter on the
    # root handlers folds the args into the message (args None); the exact message above pins
    # the counts either way.
    assert record.args is None or all(type(a) is int for a in record.args)

    await set_role(third, "member")
    seen += caplog.records
    caplog.clear()
    await _run(msk(11, 14, 0, 25))
    (record,) = _digest_records(caplog)
    assert record.levelno == logging.INFO
    assert record.getMessage().endswith("disabled 1, errors 0")

    seen += caplog.records
    runs = list(seen)  # the digest runs alone
    caplog.clear()
    assert (await tick(api, now=msk(11, 14, 1))).ok is True  # the send step and the job log too
    assert send_messages(api, LEAD_CHAT)
    seen += caplog.records

    secrets = [_TITLE, _LOGIN, REPO, "48213", "48214", FAKE_TOKEN, str(LEAD_CHAT), "61717"]
    for rec in seen:
        text = " ".join([rec.getMessage(), str(rec.msg), repr(rec.args)])
        for secret in secrets:
            assert secret not in text, (rec.name, rec.getMessage())
    # The send step's own `DM to user <id> sent` line (Phase 6) is not the digest's; the digest
    # runs name nobody.
    ids = {lead.id, member.id, second.id, third.id}
    assert runs
    for rec in runs:
        text = " ".join([rec.getMessage(), str(rec.msg), repr(rec.args)])
        for uid in ids:
            assert not re.search(rf"\b(user|user_id|uid)\W*{uid}\b", text), rec.getMessage()


# ── One subscription never stops the others (review WR-01) ─────────────────────────────────


@pytest.mark.parametrize(
    "broken",
    [
        "not an object",
        {"committed": "seq 3"},
        {"committed": {"seq": "3", "waiting": []}},
        {"committed": {"seq": 0, "waiting": ["x"]}},
        {"committed": {"seq": 0, "waiting": []}, "since": "yesterday"},
        {"committed": {"seq": 0, "waiting": []}, "since": "2026-11-11T09:00:00"},
        {"committed": {"seq": 0, "waiting": []}, "inflight": {"seq": 1, "waiting": []}},
        {"committed": {"seq": 0, "waiting": []}, "inflight": ["p:1:h:x"]},
    ],
)
async def test_an_unreadable_state_is_re_baselined_and_the_other_leads_still_get_theirs(
    lead, member, mk_user, monkeypatch, caplog, broken
):
    caplog.set_level(logging.DEBUG)
    await _setup(lead, member, monkeypatch)
    other = await mk_user("lead_two", role="lead")
    await link(other, LEAD_CHAT + 1)
    await _run(msk(11, 12, 0, 30))
    pr = await _pr(96, at=msk(11, 12, 10))
    sub = await subscription_of(lead)
    async with SessionLocal() as db:
        await db.execute(
            update(TelegramSubscription)
            .where(TelegramSubscription.id == sub.id)
            .values(state_json=broken)
        )
        await db.commit()
    caplog.clear()

    run = msk(11, 13, 0, 30)
    await _run(run)
    (row,) = await _topic_rows()
    assert row.user_id == other.id
    state = (await subscription_of(lead)).state_json
    assert state == {
        "since": run.isoformat(),
        "committed": {"seq": pr, "waiting": [pr]},
        "inflight": None,
    }
    messages = [r.getMessage() for r in _digest_records(caplog)]
    assert "pr digest: subscription state unreadable, re-baselined" in messages
    assert messages[-1] == (
        "pr digest: queued 1, nothing new 1, held 0, not deliverable 0, disabled 0, errors 0"
    )

    # The next hour reads the repaired state like any other.
    newer = await _pr(97, at=msk(11, 13, 10))
    await _run(msk(11, 14, 0, 30))
    assert (await subscription_of(lead)).state_json["inflight"]["seq"] == newer


async def test_a_subscription_that_raises_is_skipped_by_class_and_rolled_back_alone(
    lead, member, mk_user, monkeypatch, caplog
):
    caplog.set_level(logging.DEBUG)
    await _setup(lead, member, monkeypatch)
    other = await mk_user("lead_two", role="lead")
    await link(other, LEAD_CHAT + 1)
    await _run(msk(11, 12, 0, 30))
    pr = await _pr(98, at=msk(11, 12, 10))
    before = (await subscription_of(lead)).state_json

    real = pr_digest_service.telegram_outbox_service.queue_publication
    secret = "Quietly rotate secrets 77311"

    async def flaky(db, *, subscription, **kwargs):
        if subscription.destination_id == before_destination:
            raise RuntimeError(secret)
        return await real(db, subscription=subscription, **kwargs)

    before_destination = (await subscription_of(lead)).destination_id
    monkeypatch.setattr(pr_digest_service.telegram_outbox_service, "queue_publication", flaky)
    caplog.clear()
    await _run(msk(11, 13, 0, 30))

    (row,) = await _topic_rows()
    assert row.user_id == other.id
    assert (await subscription_of(other)).state_json["inflight"]["seq"] == pr
    assert (await subscription_of(lead)).state_json == before  # rolled back to its savepoint
    messages = [r.getMessage() for r in _digest_records(caplog)]
    assert "pr digest: subscription skipped: RuntimeError" in messages
    (line,) = [m for m in messages if m.startswith("pr digest: queued")]
    assert line == (
        "pr digest: queued 1, nothing new 0, held 0, not deliverable 0, disabled 0, errors 1"
    )
    assert all(secret not in r.getMessage() for r in caplog.records)
    final = [r for r in _digest_records(caplog) if r.getMessage().startswith("pr digest: queued")]
    assert final[0].levelno == logging.INFO

    # Once it works again, the lead's PR comes in the next hour's digest.
    monkeypatch.setattr(pr_digest_service.telegram_outbox_service, "queue_publication", real)
    await _run(msk(11, 14, 0, 30))
    assert (await subscription_of(lead)).state_json["inflight"]["seq"] == pr


# ── PRs whose reviews the store never saw (review WR-02) ────────────────────────────────────


async def test_a_pr_opened_before_the_deploy_never_triggers_or_shows_as_waiting(
    lead, member, monkeypatch
):
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))  # the deploy's first run: an empty store
    # 12:10: a `synchronize` delivery of a PR opened (and maybe approved) two days ago.
    old = await store_pr(
        101,
        title="Approved long ago",
        author_login="octo-dev",
        author_github_id=90_001,
        created_at=msk(9, 10, 0),
        updated_at=msk(11, 12, 10),
    )
    await _run(msk(11, 13, 0, 30))
    assert await _topic_rows() == []

    # A PR opened after the deploy still goes out, and the old one is not in its Waiting list.
    fresh = await _pr(102, at=msk(11, 13, 10))
    await _run(msk(11, 14, 0, 30))
    (row,) = await _topic_rows()
    inflight = (await subscription_of(lead)).state_json["inflight"]
    assert inflight["waiting"] == [fresh]
    assert old not in inflight["waiting"]
    assert "Approved long ago" not in row.body_html


async def test_a_stale_open_pr_leaves_the_waiting_list(lead, member, monkeypatch):
    # Review WR-03: a PR whose `closed` delivery was lost stops being listed a month after
    # GitHub last touched it.
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    lost = await _pr(103, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    (row,) = await _topic_rows()
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram).where(OutboundTelegram.id == row.id).values(status="sent")
        )
        await db.commit()
    await _run(msk(11, 14, 0, 30))
    assert (await subscription_of(lead)).state_json["committed"]["waiting"] == [lost]

    later = msk(11, 12, 10) + timedelta(days=31)
    newer = await _pr(104, at=later)
    await _run(later + timedelta(minutes=50))
    (_sent, again) = await _topic_rows()
    inflight = (await subscription_of(lead)).state_json["inflight"]
    assert inflight["waiting"] == [newer]
    assert "Change 103" not in again.body_html


async def test_a_pr_that_leaves_waiting_and_comes_back_triggers_a_digest(lead, member, monkeypatch):
    # Review IN-03 (D-03: "a PR that entered Waiting since then").
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    pr = await _pr(106, at=msk(11, 12, 10))
    await _run(msk(11, 13, 0, 30))
    (row,) = await _topic_rows()
    async with SessionLocal() as db:
        await db.execute(
            update(OutboundTelegram).where(OutboundTelegram.id == row.id).values(status="sent")
        )
        await db.commit()
    await _run(msk(11, 14, 0, 30))
    assert (await subscription_of(lead)).state_json["committed"]["waiting"] == [pr]

    await set_review_state(REPO, 106, "approved")
    await _run(msk(11, 15, 0, 30))
    state = (await subscription_of(lead)).state_json
    assert state["committed"] == {"seq": pr, "waiting": []}
    assert len(await _topic_rows()) == 1

    await set_review_state(REPO, 106, "review_required")  # the approval was dismissed
    await _run(msk(11, 16, 0, 30))
    rows = await _topic_rows()
    assert len(rows) == 2 and rows[-1].status == "pending"
    assert (await subscription_of(lead)).state_json["inflight"]["waiting"] == [pr]


async def test_a_nothing_new_run_never_adds_to_the_committed_waiting_set(lead, member, monkeypatch):
    await _setup(lead, member, monkeypatch)
    await _run(msk(11, 12, 0, 30))
    sub = await subscription_of(lead)
    async with SessionLocal() as db:
        await db.execute(
            update(TelegramSubscription)
            .where(TelegramSubscription.id == sub.id)
            .values(state_json={**sub.state_json, "committed": {"seq": 0, "waiting": [999]}})
        )
        await db.commit()
    await _run(msk(11, 13, 0, 30))
    assert (await subscription_of(lead)).state_json["committed"] == {"seq": 0, "waiting": []}
    assert await _topic_rows() == []
