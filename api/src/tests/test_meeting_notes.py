"""Meeting notes in Docs (CAL-03; D-08, D-11, D-19, D-31, D-35, A2, A3, A15, A20).

A lead presses Create notes on an occurrence: the Docs page `meetings/<date>-<kind>` is made from
`meetings/template` through `docs_service` (version 1, attributed to the lead), its first line
links back to the occurrence, and the occurrence's `notes_path` points at it. The `meetings-doc-
note` command points the «Созвоны» page at `/meetings` and makes sure the template exists.

Time is pinned with time-machine (ADR 0013) and every login happens inside the travel block.
Moscow is UTC+3 all year, so a weekly Thursday 20:00 Moscow sync is 17:00Z every week.
"""

from __future__ import annotations

from datetime import UTC, datetime

import time_machine

from src.core.db import SessionLocal
from src.models import User
from src.services import docs_service

NOV_9 = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)  # a Monday, 12:00 Moscow
API = "/api/v1"
DAY = "2026-11-12"  # a Thursday
TEMPLATE = "meetings/template"
TEMPLATE_BODY = "# Meeting\n\n## Agenda\n\n-\n\n## Decisions\n\n-\n"

THURSDAY_SYNC = {
    "title": "Thursday sync",
    "kind": "sync",
    "tz": "Europe/Moscow",
    "start_local": "2026-11-05T20:00",
    "duration_min": 60,
    "recurrence": "weekly",
    "audience": "team",
}


def _travel(instant: datetime = NOV_9):
    return time_machine.travel(instant, tick=False)


async def _auths(client, login, *users) -> list[dict]:
    with _travel():
        return [await login(client, u.username) for u in users]


async def _call(client, method: str, auth, path: str, **kwargs):
    with _travel():
        return await client.request(method, f"{API}{path}", headers=auth, **kwargs)


async def _make(client, auth, body=THURSDAY_SYNC) -> dict:
    r = await _call(client, "POST", auth, "/meetings", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _page(lead: User, path: str, body: str, *, title: str = "Page", visibility="team"):
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = await docs_service.create_page(
            db, actor=actor, path=path, title=title, body_md=body, visibility=visibility
        )
        await db.commit()
        return page.id


async def _template(lead: User, body: str = TEMPLATE_BODY) -> None:
    await _page(lead, TEMPLATE, body, title="Template")


def _notes(meeting: dict | int, day: str = DAY) -> str:
    meeting_id = meeting if isinstance(meeting, int) else meeting["id"]
    return f"/meetings/{meeting_id}/occurrences/{day}/notes"


async def _doc(client, auth, path: str):
    return await _call(client, "GET", auth, f"/docs/pages/by-path/{path}")


async def test_tracer_lead_creates_notes_and_both_link(client, lead, alice, login):
    lead_auth, alice_auth = await _auths(client, login, lead, alice)
    await _template(lead)
    meeting = await _make(client, lead_auth)

    r = await _call(client, "POST", lead_auth, _notes(meeting))
    assert r.status_code == 200, r.text
    assert r.json() == {"notes_path": "meetings/2026-11-12-sync", "created": True}

    r = await _doc(client, alice_auth, "meetings/2026-11-12-sync")
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["version"] == 1
    assert page["visibility"] == "team"
    assert page["author"]["id"] == lead.id
    assert page["title"] == f"Thursday sync · {DAY}"
    lines = page["body_md"].splitlines()
    assert lines[0] == (
        f"[Thursday sync on {DAY} in the tracker](/meetings?occ={meeting['id']}:{DAY})"
    )
    assert lines[1] == ""
    assert lines[2] == f"# Thursday sync · {DAY}"
    assert "## Agenda" in lines

    r = await _call(client, "GET", alice_auth, f"/meetings/{meeting['id']}/occurrences/{DAY}")
    assert r.status_code == 200, r.text
    assert r.json()["notes_path"] == "meetings/2026-11-12-sync"
