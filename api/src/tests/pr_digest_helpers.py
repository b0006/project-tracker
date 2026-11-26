"""Shared helpers for the PR digest tests (Phase 12). Written complete in 12-02; the later plans
import them and never edit this file.

Every Telegram client runs on the fake Bot API (`telegram_helpers.FakeBotApi`), every GitHub
delivery is a signed fixture posted to the real receiver: no test reaches the network. Time is
passed explicitly or travelled to with `time_machine` (`_travel`), never read from the wall
clock. `NOW` is 12:00 Moscow time on Wednesday 2026-11-11, outside the quiet hours.

Use the `pr_digest_worker` fixture (a fresh worker process with a temp heartbeat, the webhook
secret set and a known public URL) with `pytestmark = pytest.mark.usefixtures(...)` after
importing it (`# noqa: F401`).
"""

from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import (
    GithubPullRequest,
    OutboundTelegram,
    TelegramDestination,
    TelegramSubscription,
    User,
)
from src.services import github_service, pr_digest_service, telegram_service
from src.services.github_parser import ActorRef, PrSnapshot
from src.worker import loop
from src.worker import telegram as tg_worker
from src.worker import telegram_outbox as tg_outbox

from .github_helpers import TEST_SECRET, URL, load_fixture, signed
from .telegram_helpers import FAKE_TOKEN, FakeBotApi, tg_client
from .test_reports import _travel

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # 12:00 Moscow time, a Wednesday
BASE = "https://tracker.example"
REPO = f"{settings.GITHUB_ORG}/tracker-webhook-sandbox"
LEAD_CHAT = 5151
MEMBER_CHAT = 4242
DEFAULT_AUTHOR: dict[str, Any] = {"login": "octo-dev", "id": 90_001, "type": "User"}
TOPIC = pr_digest_service.TOPIC


def msk(day: int, hour: int, minute: int = 0, second: int = 0, *, month: int = 11) -> datetime:
    """An instant given in Moscow time, as UTC."""
    return datetime(2026, month, day, hour, minute, second, tzinfo=MSK).astimezone(UTC)


@pytest.fixture
def pr_digest_worker(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh worker process: temp heartbeat, the Telegram step's in-memory state reset, the
    webhook secret set and a known public URL. Telegram stays off until `enable_telegram`."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
    monkeypatch.setattr(tg_outbox, "_hold_until", None)
    monkeypatch.setattr(tg_outbox, "_token_warned_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", BASE)
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", TEST_SECRET)


def enable_telegram(monkeypatch: pytest.MonkeyPatch) -> None:
    """Telegram on (the fake token), the default quiet hours and the one-a-minute interval."""
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    monkeypatch.setattr(settings, "TELEGRAM_QUIET_HOURS", "22-09")
    monkeypatch.setattr(settings, "TELEGRAM_DM_MIN_INTERVAL_SECONDS", 60)


async def seed_state() -> None:
    """The `telegram_state` row as migration 0017 creates it on a real box."""
    async with SessionLocal() as db:
        await telegram_service.state(db)
        await db.commit()


# ── people ─────────────────────────────────────────────────────────────────


async def link(user: User, chat_id: int, *, notify: bool = True) -> None:
    """Bind `user`'s Telegram chat as the poll would have."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_{user.username}"
        u.telegram_linked_at = NOW
        u.telegram_notify = notify
        await db.commit()


async def unlink(user: User) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = None
        await db.commit()


async def set_role(user: User, role: str) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.role = role
        await db.commit()
    user.role = role


async def deactivate(user: User) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.is_active = False
        await db.commit()
    user.is_active = False


# ── GitHub ─────────────────────────────────────────────────────────────────


def _iso(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def org_pr_fixture(
    number: int,
    *,
    title: str,
    created_at: datetime,
    draft: bool = False,
    author: dict[str, Any] | None = None,
    updated_at: datetime | None = None,
    action: str = "opened",
) -> dict:
    """A `pull_request` delivery of a `GITHUB_ORG` repo whose title, head ref and body name no
    ticket (so it reaches the store only)."""
    fixture = copy.deepcopy(load_fixture("pull_request_opened_draft"))
    payload = fixture["payload"]
    fixture["action"] = action
    payload["action"] = action
    payload["number"] = number
    repo = payload["repository"]
    repo["full_name"] = REPO
    repo["owner"]["login"] = settings.GITHUB_ORG
    pr = payload["pull_request"]
    who = {**pr["user"], **(author or DEFAULT_AUTHOR)}
    pr.update(
        number=number,
        title=title,
        body="",
        draft=draft,
        state="open",
        merged=False,
        merged_at=None,
        closed_at=None,
        created_at=_iso(created_at),
        updated_at=_iso(updated_at or created_at),
        html_url=f"https://github.com/{REPO}/pull/{number}",
        user=who,
        requested_reviewers=[],
    )
    pr["head"]["ref"] = f"feature/change-{number}"
    pr["head"]["sha"] = uuid.uuid4().hex + uuid.uuid4().hex[:8]
    for side in ("head", "base"):
        if pr[side].get("repo"):
            pr[side]["repo"]["full_name"] = REPO
    return fixture


async def tick(api: FakeBotApi | None, *, now: datetime) -> loop.TickResult:
    client = None if api is None else tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        if client is not None:
            await client.aclose()


async def deliver(client: AsyncClient, fixture: dict, api: FakeBotApi | None, *, at) -> None:
    """Post `fixture` signed to the receiver at `at`, then one worker tick drains it."""
    raw, headers = signed(fixture, guid=str(uuid.uuid4()))
    with _travel(at):
        r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text
    assert (await tick(api, now=at)).ok is True


async def store_pr(
    number: int,
    *,
    title: str,
    author_login: str,
    author_github_id: int,
    author_is_bot: bool = False,
    state: str = "open",
    draft: bool = False,
    created_at: datetime,
    updated_at: datetime | None = None,
    ready_at: datetime | None = None,
    repo: str | None = None,
) -> int:
    """A crafted snapshot through `record_pr_snapshot` in its own session (then `ready_at` set
    when given). Returns the store id."""
    repo = repo or REPO
    snap = PrSnapshot(
        repo=repo,
        number=number,
        title=title,
        body=None,
        url=f"https://github.com/{repo}/pull/{number}",
        state=state,  # type: ignore[arg-type]
        draft=draft,
        head_ref=f"feature/change-{number}",
        head_sha=uuid.uuid4().hex,
        base_ref="main",
        default_branch="main",
        is_fork=False,
        author=ActorRef(login=author_login, github_id=author_github_id, is_bot=author_is_bot),
        requested_reviewers=(),
        updated_at=updated_at or created_at,
        created_at=created_at,
        merged_at=(updated_at or created_at) if state == "merged" else None,
    )
    async with SessionLocal() as db:
        await github_service.record_pr_snapshot(
            db, snap, now=updated_at or created_at, source="webhook"
        )
        row = (
            await db.execute(
                select(GithubPullRequest).where(
                    GithubPullRequest.repo_full_name == repo, GithubPullRequest.pr_number == number
                )
            )
        ).scalar_one()
        if ready_at is not None:
            row.ready_at = ready_at
        await db.commit()
        return row.id


async def set_review_state(repo: str, number: int, state: str) -> None:
    """Tests only: set a stored PR's review state directly."""
    async with SessionLocal() as db:
        await db.execute(
            update(GithubPullRequest)
            .where(GithubPullRequest.repo_full_name == repo, GithubPullRequest.pr_number == number)
            .values(review_state=state)
        )
        await db.commit()


async def stored_prs() -> list[GithubPullRequest]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(GithubPullRequest).order_by(GithubPullRequest.id)))
            .scalars()
            .all()
        )


# ── subscriptions and the outbox ───────────────────────────────────────────


async def subscription_of(user: User, topic: str = TOPIC) -> TelegramSubscription | None:
    """`user`'s DM subscription to `topic`, or None."""
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(TelegramSubscription)
                .join(
                    TelegramDestination,
                    TelegramDestination.id == TelegramSubscription.destination_id,
                )
                .where(
                    TelegramDestination.kind == "user_dm",
                    TelegramDestination.user_id == user.id,
                    TelegramSubscription.topic == topic,
                )
            )
        ).scalar_one_or_none()


async def destinations() -> list[TelegramDestination]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(TelegramDestination).order_by(TelegramDestination.id)))
            .scalars()
            .all()
        )


async def outbound_rows() -> list[OutboundTelegram]:
    async with SessionLocal() as db:
        return list(
            (await db.execute(select(OutboundTelegram).order_by(OutboundTelegram.id)))
            .scalars()
            .all()
        )


def send_messages(api: FakeBotApi, chat_id: int) -> list[dict[str, Any]]:
    """The `sendMessage` bodies the fake Bot API got for `chat_id`."""
    return api.sent_to(chat_id)
