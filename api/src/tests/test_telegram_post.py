"""Posting the team report to the team Telegram chat (Phase 6, TG-03, TG-04; D-10, D-11, D-20,
D-21, D-23; A7, A8, A9, A15, A23).

The lead previews the exact messages, confirms, and the worker posts them in order to the bound
chat (and topic). Every Telegram client runs on the fake Bot API (`telegram_helpers`,
`httpx.MockTransport`): no test reaches the network. Time is pinned at 12:00 Moscow time on a
Wednesday of 2026-W46 (`test_telegram_outbox.NOW`); REST calls run inside `_travel(...)`.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.config import settings
from src.core.db import SessionLocal
from src.integrations.telegram_format import visible_text
from src.models import OutboundTelegram
from src.services import telegram_service

from .telegram_helpers import FAKE_TOKEN, FakeBotApi
from .test_reports import _travel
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
