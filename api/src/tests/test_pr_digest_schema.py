"""The Phase 12 schema under the ORM (migration 0024, D-04, D-12, D-17): the org PR store, the
Telegram destinations and subscriptions, and the two new outbox columns with the wider kind.

The migration itself (rows kept both ways, the 0023 release's rows) is tested in
`test_migrations.py`; these tests check the constraints the models declare.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.core.db import SessionLocal
from src.models import (
    GithubPullRequest,
    OutboundTelegram,
    TelegramDestination,
    TelegramSubscription,
    User,
)
from src.models.telegram import OUTBOUND_TELEGRAM_KINDS

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
REPO = "ulbi-project-group-12/api"


def _pr(**overrides: Any) -> GithubPullRequest:
    values: dict[str, Any] = {
        "repo_full_name": REPO,
        "pr_number": 12,
        "title": "Add the digest",
        "state": "open",
        "review_state": "review_required",
        "gh_created_at": NOW,
        "gh_updated_at": NOW,
        "first_seen_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return GithubPullRequest(**values)


def _outbound(**overrides: Any) -> OutboundTelegram:
    values: dict[str, Any] = {"kind": "dm", "dedupe_key": "p:pr_digest:1", "not_before": NOW}
    values.update(overrides)
    return OutboundTelegram(**values)


async def _refused(row: object, match: str) -> None:
    """`row` alone fails `match` (CHECK, UNIQUE or NOT NULL) and nothing is written."""
    async with SessionLocal() as db:
        db.add(row)
        with pytest.raises(IntegrityError, match=match):
            await db.flush()
        await db.rollback()


async def _saved(row: object) -> int:
    async with SessionLocal() as db:
        db.add(row)
        await db.commit()
        return row.id  # type: ignore[attr-defined]


async def _dm_destination(user: User) -> int:
    return await _saved(TelegramDestination(kind="user_dm", user_id=user.id))


async def test_tracer_the_pr_digest_schema_holds_a_snapshot_a_subscription_and_a_topic_row(
    lead: User,
):
    pr_id = await _saved(_pr())
    dest_id = await _dm_destination(lead)
    sub_id = await _saved(
        TelegramSubscription(destination_id=dest_id, topic="pr_digest", state_json={})
    )
    out_id = await _saved(_outbound(user_id=lead.id, destination_id=dest_id, topic="pr_digest"))

    async with SessionLocal() as db:
        pr = await db.get(GithubPullRequest, pr_id)
        assert pr is not None
        assert (pr.repo_full_name, pr.pr_number, pr.state, pr.review_state) == (
            REPO,
            12,
            "open",
            "review_required",
        )
        # The defaults: not a draft, not a bot, no reviewers or reviews, from the webhook.
        assert (pr.draft, pr.author_is_bot, pr.source) == (False, False, "webhook")
        assert (pr.requested_reviewers_json, pr.reviews_json) == ([], {})
        assert pr.gh_created_at == NOW and pr.ready_at is None and pr.merged_at is None

        sub = await db.get(TelegramSubscription, sub_id)
        assert sub is not None
        assert (sub.destination_id, sub.topic, sub.enabled, sub.state_json) == (
            dest_id,
            "pr_digest",
            True,
            {},
        )
        assert sub.last_queued_at is None

        dest = await db.get(TelegramDestination, dest_id)
        assert dest is not None
        assert (dest.kind, dest.user_id, dest.chat_id, dest.binding_gen) == (
            "user_dm",
            lead.id,
            None,
            0,
        )

        out = await db.get(OutboundTelegram, out_id)
        assert out is not None
        assert (out.kind, out.destination_id, out.topic, out.status) == (
            "dm",
            dest_id,
            "pr_digest",
            "pending",
        )


async def test_a_pr_snapshot_keeps_to_its_checks_and_one_row_per_repo_and_number():
    await _saved(_pr())
    await _refused(_pr(pr_number=13, state="draft"), "CHECK")
    await _refused(_pr(pr_number=14, review_state="pending"), "CHECK")
    await _refused(_pr(pr_number=15, source="other"), "CHECK")
    await _refused(_pr(title="Same PR again"), "UNIQUE")
    # The same number in another repo is another PR; merged and closed are states.
    await _saved(_pr(repo_full_name="ulbi-project-group-12/web"))
    await _saved(_pr(pr_number=16, state="merged", merged_at=NOW))
    await _saved(_pr(pr_number=17, state="closed", source="reconcile"))
    async with SessionLocal() as db:
        count = len((await db.execute(select(GithubPullRequest.id))).all())
    assert count == 4


async def test_destinations_one_dm_per_user_and_a_chat_id_only_on_a_channel(
    lead: User, member: User
):
    await _dm_destination(lead)
    await _refused(TelegramDestination(kind="user_dm", user_id=lead.id), "UNIQUE")
    await _refused(TelegramDestination(kind="user_dm"), "CHECK")
    await _refused(TelegramDestination(kind="user_dm", user_id=member.id, chat_id=42), "CHECK")
    await _refused(TelegramDestination(kind="team_chat", chat_id=42), "CHECK")
    await _refused(TelegramDestination(kind="channel"), "CHECK")
    await _refused(TelegramDestination(kind="group", user_id=member.id), "CHECK")

    await _saved(TelegramDestination(kind="channel", chat_id=-1001, title="Releases"))
    await _refused(TelegramDestination(kind="channel", chat_id=-1001), "UNIQUE")
    await _saved(TelegramDestination(kind="channel", chat_id=-1002))
    # A team chat row needs no user and holds no chat id (read from telegram_state at claim).
    await _saved(TelegramDestination(kind="team_chat"))
    # Another user's DM destination is fine.
    await _dm_destination(member)


async def test_one_subscription_per_destination_and_topic_and_any_topic(lead: User):
    dest_id = await _dm_destination(lead)
    await _saved(TelegramSubscription(destination_id=dest_id, topic="pr_digest", state_json={}))
    await _refused(TelegramSubscription(destination_id=dest_id, topic="pr_digest"), "UNIQUE")
    # No CHECK on the topic (D-12): a new topic is code, never a migration.
    await _saved(TelegramSubscription(destination_id=dest_id, topic="releases", enabled=False))

    # Deleting the destination deletes its subscriptions (FK CASCADE).
    async with SessionLocal() as db:
        await db.delete(await db.get(TelegramDestination, dest_id))
        await db.commit()
        assert (await db.execute(select(TelegramSubscription.id))).all() == []


async def test_outbox_kind_admits_pub_and_a_row_outlives_its_destination(lead: User):
    assert OUTBOUND_TELEGRAM_KINDS == ("dm", "team_report", "pub")
    dest_id = await _dm_destination(lead)
    out_id = await _saved(_outbound(user_id=lead.id, destination_id=dest_id, topic="pr_digest"))
    pub_id = await _saved(_outbound(kind="pub", dedupe_key="p:pr_digest:2", topic="pr_digest"))
    await _refused(_outbound(kind="other", dedupe_key="p:pr_digest:3"), "CHECK")

    async with SessionLocal() as db:
        await db.delete(await db.get(TelegramDestination, dest_id))
        await db.commit()
    async with SessionLocal() as db:
        out = await db.get(OutboundTelegram, out_id)
        assert out is not None
        # ON DELETE SET NULL: the row stays as history, its topic kept.
        assert (out.destination_id, out.topic, out.user_id) == (None, "pr_digest", lead.id)
        assert await db.get(OutboundTelegram, pub_id) is not None
