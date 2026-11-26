"""The hourly PR digest job (Phase 12, PRD-01..PRD-03; D-01..D-09, D-12, D-13, D-17): a PR the
webhook delivers lands in the store, the next `TEAM_TZ` hour's `pr_digest` run queues one
publication for each linked lead, and the next tick's send step delivers it as one HTML DM.

Every Telegram call goes through the fake Bot API; time is passed explicitly (`pr_digest_helpers`).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_format import esc
from src.models import ScheduledRun, TicketGitLink
from src.services import pr_digest_service
from src.worker import scheduler

from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    LEAD_CHAT,
    MEMBER_CHAT,
    REPO,
    TOPIC,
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
    stored_prs,
    subscription_of,
    tick,
)
from .telegram_helpers import FakeBotApi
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
    assert row.expires_at == run + timedelta(hours=1)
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
