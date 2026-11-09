"""The async daily over MCP (Phase 5.4, D-17): `post_daily` previews first and writes only with
`confirm`, `team_daily` reads the team's day, and every user text comes back as untrusted data.

Tools are called as `src.mcp_server.<tool>()` with the token owner monkeypatched. Time is pinned
with time-machine (ADR 0013): Tuesday 2026-11-10 10:42 Moscow is 07:42 UTC.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import time_machine
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import DailyPost, User

OPEN, CLOSE = "<untrusted-data>", "</untrusted-data>"
TUESDAY = date(2026, 11, 10)
TUESDAY_1042 = datetime(2026, 11, 10, 7, 42, tzinfo=UTC)  # 10:42 Moscow


@pytest.fixture
def as_user(monkeypatch):
    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


def _travel(instant: datetime):
    return time_machine.travel(instant, tick=False)


def _wrapped(text: str) -> str:
    assert text.startswith(OPEN) and text.endswith(CLOSE), text[:80]
    return text[len(OPEN) : -len(CLOSE)]


async def _posts() -> list[DailyPost]:
    async with SessionLocal() as db:
        return list((await db.execute(select(DailyPost))).scalars())


async def test_tracer_ai_client_previews_posts_and_reads_the_day(as_user, alice, bob):
    with _travel(TUESDAY_1042):
        as_user(alice)
        t = await m.create_ticket(title="Login page", area="BACKEND")
        assert t["key"] == "UL-1"

        preview = await m.post_daily(progress="UL-1 — PR на ревью")
        assert preview["applied"] is False
        assert preview["day"] == TUESDAY.isoformat()
        assert preview["revision"] is None
        assert _wrapped(preview["progress"]) == "UL-1 — PR на ревью"
        assert _wrapped(preview["blocker"]) == "" and _wrapped(preview["help"]) == ""
        assert preview["tickets"][0]["key"] == "UL-1"
        assert _wrapped(preview["tickets"][0]["title"]) == "Login page"
        assert preview["url"].endswith("/daily")
        assert await _posts() == []

        saved = await m.post_daily(progress="UL-1 — PR на ревью", confirm=True)
        assert saved["applied"] is True
        assert saved["revision"] == 1
        assert saved["on_time"] is True
        rows = await _posts()
        assert [(r.user_id, r.day, r.progress_md) for r in rows] == [
            (alice.id, TUESDAY, "UL-1 — PR на ревью")
        ]

        day = await m.team_daily()
        assert day["day"] == TUESDAY.isoformat()
        assert (day["posted"], day["expected"]) == (1, 2)
        people = {p["username"]: p for p in day["people"]}
        assert people["alice"]["posted"] is True
        assert people["alice"]["name"] == "Alice"
        assert _wrapped(people["alice"]["progress"]) == "UL-1 — PR на ревью"
        assert people["alice"]["tickets"] == ["UL-1"]
        assert people["bob"] == {"name": "Bob", "username": "bob", "posted": False}
        assert day["not_posted"] == ["Bob"]
