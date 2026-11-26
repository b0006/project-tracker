"""Helpers for the bot query tests (Phase 10): a bound team chat, linked users, a worker tick on
the fake Bot API and the asking message. No test reaches Telegram (`telegram_helpers`).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import User
from src.services import telegram_service
from src.worker import loop
from src.worker import telegram as tg_worker

from .telegram_helpers import FakeBotApi, group_text, tg_client
from .test_reports import _travel

NOW = datetime(2026, 11, 11, 9, tzinfo=UTC)  # a Wednesday: no Friday job in the tick
TEAM_CHAT = -100777


def fresh_process_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A fresh worker process: the webhook not cleared yet, getMe not run yet, no conflict
    warned; the heartbeat in a temp dir."""
    monkeypatch.setattr(tg_worker, "_webhook_cleared", False)
    monkeypatch.setattr(tg_worker, "_getme_at", None)
    monkeypatch.setattr(tg_worker, "_conflict_warned_at", None)
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


async def bind_team_chat(
    chat_id: int = TEAM_CHAT, *, thread_id: int | None = None, broken: str | None = None
) -> None:
    """The team chat bound as a lead's `/bindchat` would have; `broken` sets `team_last_error`."""
    async with SessionLocal() as db:
        row = await telegram_service.state(db)
        row.team_chat_id = chat_id
        row.team_thread_id = thread_id
        row.team_chat_title = "Team"
        row.team_bound_at = NOW
        row.team_last_error = broken
        await db.commit()


async def link(user: User, chat_id: int) -> None:
    """Bind `user`'s own Telegram as a valid private `/start` would have."""
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.telegram_chat_id = chat_id
        u.telegram_username = f"tg_{user.username}"
        u.telegram_linked_at = NOW
        await db.commit()


async def tick(api: FakeBotApi, *, now: datetime = NOW) -> loop.TickResult:
    client = tg_client(api)
    try:
        with _travel(now):
            return await loop.tick(
                now=now, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()


def ask(
    update_id: int,
    text: str,
    *,
    chat_id: int = TEAM_CHAT,
    from_id: int,
    thread_id: int | None = None,
    is_topic: bool = False,
) -> dict[str, Any]:
    """`text` sent by `from_id` in the group `chat_id` (the team chat by default); its
    `message_id` is `update_id`."""
    return group_text(update_id, chat_id, from_id, text, thread_id=thread_id, is_topic=is_topic)
