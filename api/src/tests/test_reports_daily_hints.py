"""Daily Blockers as Friday report hints (FLOW-05, D-15).

The member's own non-blank Blocker texts from the dailies of the report cycle's seven team days
(Monday to Sunday, `TEAM_TZ`) come back as `daily_hints` next to «Сложности», oldest first, each on
one line. They are display only: nothing ever writes them into `problems_text`.

Time is pinned (ADR 0013). Week 2026-W46 runs Monday 2026-11-09 to Sunday 2026-11-15 Moscow time.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.core.db import SessionLocal
from src.services import daily_service, ticket_service

from .test_reports import FRIDAY_W46, _travel

TUESDAY_W46 = datetime(2026, 11, 10, 9, tzinfo=UTC)


async def _ticket(actor, title: str) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[actor.id],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _daily(user, at: datetime, *, progress=None, blocker=None, help_=None) -> None:
    """`user` saves a new daily for `at`'s team day (their first save that day)."""
    async with SessionLocal() as db:
        await daily_service.save_my_post(
            db, actor=user, progress=progress, blocker=blocker, help_=help_, revision=None, now=at
        )
        await db.commit()


async def _open(client, auth: dict, cycle: str = "current") -> dict:
    r = await client.get("/api/v1/reports/me", params={"cycle": cycle}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def test_tracer_this_weeks_daily_blockers_come_back_as_hints(client, alice, login):
    with _travel(TUESDAY_W46):
        tid = await _ticket(alice, "Контракт событий доски")
    text = f"жду контракт событий доски (UL-{tid})"
    await _daily(alice, TUESDAY_W46, blocker=text)

    with _travel(FRIDAY_W46):
        auth = await login(client, alice.username)
        report = await _open(client, auth)

    assert report["cycle"]["key"] == "2026-W46"
    assert report["daily_hints"] == [{"day": "2026-11-10", "text": text, "tickets": [f"UL-{tid}"]}]
    assert report["problems"] == ""
