"""A publication rides the DM path alone (Phase 12, D-05 revised, D-12, D-17): a topic row is
never merged into the per-chat bell digest, and every DM rule still applies to it (the interval
it shares with the bell DMs, quiet hours, expiry, unlink on 403). A waiting row whose
subscription is gone or turned off, or whose destination is gone, is skipped `unsubscribed` at
claim (12-05, D-16). `queue_publication` refuses
every destination kind but `user_dm` and every unknown topic.

Rows are built through `queue_publication` and, for the bell, through `queue_test_dm` (an
ordinary `dm` row with no notification); the send step runs through the worker tick on the fake
Bot API. Time is passed explicitly (`pr_digest_helpers`).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import delete, select, update

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import OutboundTelegram, TelegramDestination, TelegramSubscription, User
from src.services import publication_service, telegram_outbox_service

from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    LEAD_CHAT,
    TOPIC,
    deactivate,
    enable_telegram,
    link,
    msk,
    outbound_rows,
    pr_digest_worker,
    seed_state,
    send_messages,
    set_role,
    tick,
)
from .telegram_helpers import FakeBotApi, err

pytestmark = pytest.mark.usefixtures("pr_digest_worker")

BODY = (
    "<b>PR digest · 1 new · 0 waiting for review</b>\n<b>New</b>\n"
    '<a href="https://github.com/ulbi-project-group-12/api/pull/7">api#7</a> '
    "Fix &lt;b&gt; tags — octo-dev"
)
T = msk(11, 12)  # 12:00 Moscow time, a Wednesday
BELL_DIGEST = "<b>Ulbi Tracker · 3 updates</b>"


async def _empty(_user: User) -> dict:
    return {}


async def _publish(
    user: User,
    *,
    now: datetime,
    body: str = BODY,
    key: str | None = None,
    expires_at: datetime | None = None,
) -> bool:
    async with SessionLocal() as db:
        (item,) = (
            await publication_service.sync_user_subscriptions(
                db, topic=TOPIC, user_ids=[user.id], baseline=_empty, now=now
            )
        ).subscribed
        written = await telegram_outbox_service.queue_publication(
            db,
            subscription=item.subscription,
            destination=item.destination,
            body_html=body,
            dedupe_key=key or f"p:{item.subscription.id}:{uuid.uuid4().hex}",
            now=now,
            # The DM rules under test, not the expiry: a day unless the test names one.
            expires_at=expires_at or now + timedelta(days=1),
        )
        await db.commit()
        return written


async def _bell(user: User, count: int, *, now: datetime) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        for _ in range(count):
            await telegram_outbox_service.queue_test_dm(db, user=u, now=now)
        await db.commit()


@pytest.fixture
async def linked_lead(lead, monkeypatch) -> User:
    enable_telegram(monkeypatch)
    await seed_state()
    await link(lead, LEAD_CHAT)
    return lead


async def test_a_topic_row_queued_first_goes_alone_then_the_bell_digest(linked_lead):
    await _publish(linked_lead, now=T)
    await _bell(linked_lead, 3, now=T)
    api = FakeBotApi()

    await tick(api, now=T + timedelta(seconds=5))
    (first,) = send_messages(api, LEAD_CHAT)
    assert first["text"] == BODY
    assert first["parse_mode"] == "HTML"
    rows = await outbound_rows()
    assert [(r.topic, r.status) for r in rows] == [(TOPIC, "sent")] + [(None, "pending")] * 3

    await tick(api, now=T + timedelta(seconds=30))  # the interval holds the bell rows
    assert len(send_messages(api, LEAD_CHAT)) == 1
    await tick(api, now=T + timedelta(seconds=65))
    _, second = send_messages(api, LEAD_CHAT)
    assert second["text"].startswith(BELL_DIGEST)
    assert BODY not in second["text"]
    assert {r.status for r in await outbound_rows()} == {"sent"}


async def test_a_topic_row_queued_after_the_bell_rows_goes_alone_one_interval_later(linked_lead):
    await _bell(linked_lead, 3, now=T)
    await _publish(linked_lead, now=T)
    api = FakeBotApi()

    await tick(api, now=T + timedelta(seconds=5))
    (first,) = send_messages(api, LEAD_CHAT)
    assert first["text"].startswith(BELL_DIGEST)
    assert "PR digest" not in first["text"]
    rows = await outbound_rows()
    assert [(r.topic, r.status) for r in rows] == [(None, "sent")] * 3 + [(TOPIC, "pending")]

    await tick(api, now=T + timedelta(seconds=64))
    assert len(send_messages(api, LEAD_CHAT)) == 1
    await tick(api, now=T + timedelta(seconds=65))
    _, second = send_messages(api, LEAD_CHAT)
    assert second["text"] == BODY


async def test_a_topic_row_waits_out_the_interval_after_a_sent_dm(linked_lead):
    await _bell(linked_lead, 1, now=T)
    api = FakeBotApi()
    sent_at = T + timedelta(seconds=5)
    await tick(api, now=sent_at)
    assert len(send_messages(api, LEAD_CHAT)) == 1

    await _publish(linked_lead, now=sent_at + timedelta(seconds=20))
    row = (await outbound_rows())[-1]
    assert row.topic == TOPIC
    assert row.not_before == sent_at + timedelta(seconds=60)


async def test_a_topic_row_queued_in_the_quiet_hours_is_due_at_nine(linked_lead):
    await _publish(linked_lead, now=msk(11, 22, 30))
    (row,) = await outbound_rows()
    assert row.not_before == msk(12, 9)
    api = FakeBotApi()
    await tick(api, now=msk(11, 23))
    assert send_messages(api, LEAD_CHAT) == []


async def test_a_403_on_a_topic_row_unlinks_the_lead_and_skips_their_rows(linked_lead):
    await _publish(linked_lead, now=T)
    await _bell(linked_lead, 2, now=T)
    api = FakeBotApi()
    api.answers["sendMessage"].append(err(403, "Forbidden: bot was blocked by the user"))

    await tick(api, now=T + timedelta(seconds=5))
    topic_row = (await outbound_rows())[0]
    assert (topic_row.status, topic_row.last_error, topic_row.body_html) == (
        "skipped",
        "http_403",
        None,
    )
    async with SessionLocal() as db:
        assert (await db.get(User, linked_lead.id)).telegram_chat_id is None
    await tick(api, now=T + timedelta(seconds=70))
    assert {r.status for r in await outbound_rows()} == {"skipped"}
    assert len(api.bodies("sendMessage")) == 1


async def test_an_expired_topic_row_fails_at_claim_and_is_never_sent(linked_lead):
    await _publish(linked_lead, now=T, expires_at=T + timedelta(seconds=10))
    api = FakeBotApi()
    await tick(api, now=T + timedelta(seconds=20))
    (row,) = await outbound_rows()
    assert (row.status, row.last_error, row.body_html) == ("failed", "expired", None)
    assert send_messages(api, LEAD_CHAT) == []


async def _chat_destination(kind: str, topic: str = TOPIC):
    async with SessionLocal() as db:
        dest = TelegramDestination(kind=kind, chat_id=-100123 if kind == "channel" else None)
        db.add(dest)
        await db.flush()
        sub = TelegramSubscription(destination_id=dest.id, topic=topic)
        db.add(sub)
        await db.commit()
        return sub.id, dest.id


@pytest.mark.parametrize("kind", ["team_chat", "channel"])
async def test_queue_publication_refuses_a_chat_destination(linked_lead, kind):
    sub_id, dest_id = await _chat_destination(kind)
    async with SessionLocal() as db:
        sub = await db.get(TelegramSubscription, sub_id)
        dest = await db.get(TelegramDestination, dest_id)
        with pytest.raises(ValueError):
            await telegram_outbox_service.queue_publication(
                db,
                subscription=sub,
                destination=dest,
                body_html=BODY,
                dedupe_key=f"p:{sub_id}:x",
                now=T,
                expires_at=T + timedelta(days=1),
            )
        await db.commit()
    assert await outbound_rows() == []


async def test_queue_publication_refuses_an_unknown_topic(linked_lead):
    async with SessionLocal() as db:
        dest = await publication_service.ensure_user_dm(db, user_id=linked_lead.id, now=T)
        sub = TelegramSubscription(destination_id=dest.id, topic="releases")
        db.add(sub)
        await db.flush()
        with pytest.raises(ValueError):
            await telegram_outbox_service.queue_publication(
                db,
                subscription=sub,
                destination=dest,
                body_html=BODY,
                dedupe_key=f"p:{sub.id}:x",
                now=T,
                expires_at=T + timedelta(days=1),
            )
        await db.commit()
    assert await outbound_rows() == []


async def test_the_same_dedupe_key_twice_writes_one_row(linked_lead):
    assert await _publish(linked_lead, now=T, key="p:1:h:2026-11-11T12") is True
    assert await _publish(linked_lead, now=T, key="p:1:h:2026-11-11T12") is False
    assert len(await outbound_rows()) == 1


# ── Stale publications at claim (12-05, D-13, D-16) ──────────────────────────────


async def _turn_off(how: str) -> None:
    async with SessionLocal() as db:
        if how == "no_destination":
            await db.execute(update(OutboundTelegram).values(destination_id=None))
        elif how == "no_subscription":
            await db.execute(delete(TelegramSubscription))
        else:
            await db.execute(update(TelegramSubscription).values(enabled=False))
        await db.commit()


@pytest.mark.parametrize("how", ["no_destination", "no_subscription", "disabled"])
async def test_a_waiting_publication_nobody_subscribes_to_is_skipped_at_claim(linked_lead, how):
    await _publish(linked_lead, now=T)
    await _bell(linked_lead, 1, now=T)
    await _turn_off(how)
    api = FakeBotApi()

    await tick(api, now=T + timedelta(seconds=5))
    topic_row, bell_row = await outbound_rows()
    assert (topic_row.status, topic_row.last_error, topic_row.body_html) == (
        "skipped",
        "unsubscribed",
        None,
    )
    assert topic_row.lease_until is None
    assert bell_row.status == "sent"  # the bell DM is not touched
    (msg,) = send_messages(api, LEAD_CHAT)
    assert "PR digest" not in msg["text"]


async def test_a_held_publication_nobody_subscribes_to_is_skipped_too(linked_lead):
    await _publish(linked_lead, now=msk(11, 22, 30))  # held until 09:00
    await _turn_off("disabled")
    await tick(FakeBotApi(), now=msk(11, 23))
    (row,) = await outbound_rows()
    assert (row.status, row.last_error) == ("skipped", "unsubscribed")


def _subscription_rows():
    return select(
        TelegramSubscription.id,
        TelegramSubscription.enabled,
        TelegramSubscription.state_json,
        TelegramSubscription.updated_at,
    )


async def test_the_claim_never_writes_a_subscription(linked_lead):
    await _publish(linked_lead, now=T)
    async with SessionLocal() as db:
        (before,) = (await db.execute(_subscription_rows())).all()
    await tick(FakeBotApi(), now=T + timedelta(seconds=5))
    async with SessionLocal() as db:
        (after,) = (await db.execute(_subscription_rows())).all()
    assert after == before


# ── The topic's recipient rule at claim (review WR-04) ──────────────────────────────────────


def test_every_topic_names_who_may_receive_it():
    assert set(publication_service.TOPIC_RECIPIENTS) == set(publication_service.TOPICS)


async def _make_system(user: User) -> None:
    async with SessionLocal() as db:
        (await db.get(User, user.id)).is_system = True
        await db.commit()


@pytest.mark.parametrize("how", ["demoted", "deactivated", "system"])
async def test_a_digest_queued_for_a_lead_who_stops_being_one_is_skipped_at_claim(
    linked_lead, monkeypatch, how
):
    # The job is off, so its hourly sync cannot turn the subscription off first: only the
    # claim's own check stands between the digest and a former lead.
    monkeypatch.setattr(settings, "PR_DIGEST_ENABLED", False)
    await _publish(linked_lead, now=T, expires_at=T + timedelta(minutes=55))
    if how == "demoted":
        await set_role(linked_lead, "member")
    elif how == "deactivated":
        await deactivate(linked_lead)
    else:
        await _make_system(linked_lead)
    async with SessionLocal() as db:
        (before,) = (await db.execute(_subscription_rows())).all()
    api = FakeBotApi()

    await tick(api, now=T + timedelta(seconds=5))

    (row,) = await outbound_rows()
    assert (row.status, row.last_error, row.body_html) == ("skipped", "unsubscribed", None)
    assert send_messages(api, LEAD_CHAT) == []
    async with SessionLocal() as db:
        (after,) = (await db.execute(_subscription_rows())).all()
    assert after == before and after.enabled is True  # the claim never writes it


async def test_a_digest_for_a_lead_who_is_still_one_goes_out(linked_lead, monkeypatch):
    monkeypatch.setattr(settings, "PR_DIGEST_ENABLED", False)
    await _publish(linked_lead, now=T, expires_at=T + timedelta(minutes=55))
    api = FakeBotApi()
    await tick(api, now=T + timedelta(seconds=5))
    (row,) = await outbound_rows()
    assert row.status == "sent"
    assert len(send_messages(api, LEAD_CHAT)) == 1


async def test_a_waiting_row_of_a_topic_this_build_does_not_know_is_skipped(linked_lead):
    await _publish(linked_lead, now=T, expires_at=T + timedelta(minutes=55))
    async with SessionLocal() as db:
        await db.execute(update(OutboundTelegram).values(topic="releases"))
        await db.execute(update(TelegramSubscription).values(topic="releases"))
        await db.commit()
    await tick(FakeBotApi(), now=T + timedelta(seconds=5))
    (row,) = await outbound_rows()
    assert (row.status, row.last_error) == ("skipped", "unsubscribed")
