"""Phase dates and the on-track signal over REST, MCP and the importer (ADR 0031).

`start_date` and `due_date` are written by a lead under the same role and `revision` rules as
every other phase field, come back on every phase read, and carry the `track` block computed
against the team's day (pinned here through `roadmap_service.team_today`).
"""

from __future__ import annotations

from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.mcp_server import auth as mcp_auth
from src.mcp_server.tools import roadmap as mcp_roadmap
from src.models import Phase
from src.services import roadmap_service

BASE = "/api/v1"
PHASE_1 = {"num": "1", "title": "Фундамент — монорепо, CI", "area": "INFRA"}
WINDOW = {"start_date": "2026-11-09", "due_date": "2026-11-20"}
NO_TRACK = {"state": "no_dates", "expected_pct": None, "expected_done": None, "days_left": None}


@pytest.fixture
def today(monkeypatch):
    """Pin the team's day the rule measures against."""

    def pin(day: str) -> None:
        monkeypatch.setattr(roadmap_service, "team_today", lambda now=None: date.fromisoformat(day))

    pin("2026-11-18")  # week 2, Wednesday: 7 of the window's 10 working days ended
    return pin


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _patch(client: AsyncClient, auth: dict, num: str, **body):
    return await client.patch(f"{BASE}/phases/{num}", json=body, headers=auth)


async def _get(client: AsyncClient, auth: dict, path: str) -> dict:
    r = await client.get(f"{BASE}{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _tickets(client: AsyncClient, auth: dict, phase_id: int, statuses: list[str]) -> None:
    for i, status in enumerate(statuses):
        r = await client.post(
            f"{BASE}/tickets",
            json={
                "title": f"T{i}",
                "area": "BACKEND",
                "type": "TASK",
                "status": status,
                "phase_id": phase_id,
            },
            headers=auth,
        )
        assert r.status_code == 201, r.text


async def _stored(num: str) -> Phase:
    async with SessionLocal() as db:
        return (await db.execute(select(Phase).where(Phase.num == num))).scalar_one()


# ── The fields on every read ─────────────────────────────────────────────────


async def test_a_phase_without_dates_reads_null_dates_and_no_dates(
    client: AsyncClient, lead_auth, member_auth, today
):
    body = await _create(client, lead_auth, **PHASE_1)
    assert (body["start_date"], body["due_date"], body["track"]) == (None, None, NO_TRACK)
    for path in ("/phases/1",):
        got = await _get(client, member_auth, path)
        assert (got["start_date"], got["due_date"], got["track"]) == (None, None, NO_TRACK)
    row = (await _get(client, member_auth, "/phases"))["phases"][0]
    assert (row["start_date"], row["due_date"], row["track"]) == (None, None, NO_TRACK)
    roadmap = await _get(client, member_auth, "/roadmap")
    assert roadmap["open"][0]["track"] == NO_TRACK
    assert roadmap["track"] == {
        "state": "no_dates",
        "today": "2026-11-18",
        "start_date": None,
        "due_date": None,
        "done": 0,
        "expected_done": 0,
        "total": 0,
        "phases": {
            "no_dates": 1,
            "upcoming": 0,
            "on_track": 0,
            "behind": 0,
            "overdue": 0,
            "done": 0,
        },
    }


async def test_dates_come_back_on_every_read_with_the_track(
    client: AsyncClient, lead_auth, member_auth, today
):
    created = await _create(client, lead_auth, **PHASE_1, **WINDOW, status="IN_PROGRESS")
    assert (created["start_date"], created["due_date"]) == ("2026-11-09", "2026-11-20")
    stored = await _stored("1")
    assert (stored.start_date, stored.due_date) == (date(2026, 11, 9), date(2026, 11, 20))
    # 10 tickets: 5 DONE, a WONTFIX that counts nowhere, the rest open.
    await _tickets(
        client, lead_auth, created["id"], ["DONE"] * 5 + ["TODO"] * 4 + ["IN_REVIEW", "WONTFIX"]
    )
    behind = {"state": "behind", "expected_pct": 70, "expected_done": 7, "days_left": 2}

    detail = await _get(client, member_auth, "/phases/1")
    assert (detail["start_date"], detail["due_date"]) == ("2026-11-09", "2026-11-20")
    assert detail["progress"]["done"] == 5 and detail["progress"]["total"] == 10
    assert detail["track"] == behind
    assert (await _get(client, member_auth, "/phases?view=open"))["phases"][0]["track"] == behind
    roadmap = await _get(client, member_auth, "/roadmap")
    assert roadmap["open"][0]["track"] == behind
    assert roadmap["track"] == {
        "state": "behind",
        "today": "2026-11-18",
        "start_date": "2026-11-09",
        "due_date": "2026-11-20",
        "done": 5,
        "expected_done": 7,
        "total": 10,
        "phases": {
            "no_dates": 0,
            "upcoming": 0,
            "on_track": 0,
            "behind": 1,
            "overdue": 0,
            "done": 0,
        },
    }


@pytest.mark.parametrize(
    ("day", "status", "state", "days_left"),
    [
        ("2026-11-06", "TODO", "upcoming", 14),
        ("2026-11-09", "TODO", "on_track", 11),  # the first day expects nothing
        ("2026-11-12", "IN_PROGRESS", "on_track", 8),  # 30 % expected, 30 % done
        ("2026-11-20", "IN_PROGRESS", "behind", 0),  # the due day: 90 % expected
        ("2026-11-21", "IN_PROGRESS", "overdue", -1),
        ("2026-11-21", "DONE", "done", -1),
        ("2026-11-06", "DONE", "done", 14),
    ],
)
async def test_the_track_follows_the_team_day(
    client: AsyncClient, lead_auth, today, day, status, state, days_left
):
    today(day)
    created = await _create(client, lead_auth, **PHASE_1, **WINDOW, status=status)
    await _tickets(client, lead_auth, created["id"], ["DONE"] * 3 + ["TODO"] * 7)
    track = (await _get(client, lead_auth, "/phases/1"))["track"]
    assert (track["state"], track["days_left"]) == (state, days_left)


async def test_the_overall_line_counts_numbered_phases_only(client: AsyncClient, lead_auth, today):
    one = await _create(client, lead_auth, **PHASE_1, **WINDOW, status="IN_PROGRESS")
    two = await _create(
        client,
        lead_auth,
        num="2",
        title="Чаты — a, b",
        area="BACKEND",
        start_date="2026-11-23",
        due_date="2026-12-04",
    )
    await _create(client, lead_auth, num="3", title="Без дат — a", area="BACKEND")
    done = await _create(
        client, lead_auth, num="4", title="Закрыта — a", area="BACKEND", status="DONE"
    )
    # A backlog item may carry dates, but the backlog is no part of the plan.
    backlog = await _create(client, lead_auth, num="999.1", title="Потом", area="BACKEND", **WINDOW)
    await _tickets(client, lead_auth, one["id"], ["DONE"] * 7 + ["TODO"] * 3)
    await _tickets(client, lead_auth, two["id"], ["TODO"] * 6)
    await _tickets(client, lead_auth, done["id"], ["DONE"] * 2)
    await _tickets(client, lead_auth, backlog["id"], ["BACKLOG"] * 5)

    roadmap = await _get(client, lead_auth, "/roadmap")
    assert roadmap["track"] == {
        "state": "on_track",
        "today": "2026-11-18",
        "start_date": "2026-11-09",
        "due_date": "2026-12-04",
        "done": 7,
        "expected_done": 7,
        "total": 16,
        "phases": {
            "no_dates": 1,
            "upcoming": 1,
            "on_track": 1,
            "behind": 0,
            "overdue": 0,
            "done": 1,
        },
    }
    assert roadmap["backlog"][0]["start_date"] == "2026-11-09"
    assert [p["track"]["state"] for p in roadmap["recently_closed"]] == ["done"]


# ── Writes ───────────────────────────────────────────────────────────────────


async def test_a_lead_sets_moves_and_clears_the_dates_with_the_revision(
    client: AsyncClient, lead_auth, today
):
    await _create(client, lead_auth, **PHASE_1)

    r = await _patch(client, lead_auth, "1", **WINDOW, revision=1)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["start_date"], body["due_date"], body["revision"]) == (
        "2026-11-09",
        "2026-11-20",
        2,
    )
    # The same dates again change nothing and keep the revision.
    r = await _patch(client, lead_auth, "1", **WINDOW, revision=2)
    assert r.status_code == 200 and r.json()["revision"] == 2
    # One date alone moves the window: the other keeps its stored value.
    r = await _patch(client, lead_auth, "1", due_date="2026-11-27", revision=2)
    assert r.status_code == 200, r.text
    assert (r.json()["start_date"], r.json()["due_date"], r.json()["revision"]) == (
        "2026-11-09",
        "2026-11-27",
        3,
    )
    # Another field leaves the dates alone.
    r = await _patch(client, lead_auth, "1", schedule="W1-W3", revision=3)
    assert (r.json()["start_date"], r.json()["due_date"], r.json()["schedule"]) == (
        "2026-11-09",
        "2026-11-27",
        "W1-W3",
    )
    # Both nulls clear the window.
    r = await _patch(client, lead_auth, "1", start_date=None, due_date=None, revision=4)
    assert r.status_code == 200, r.text
    assert (r.json()["start_date"], r.json()["due_date"], r.json()["revision"]) == (None, None, 5)
    assert r.json()["track"] == NO_TRACK
    assert r.json()["schedule"] == "W1-W3"
    stored = await _stored("1")
    assert (stored.start_date, stored.due_date) == (None, None)


async def test_a_date_write_needs_the_current_revision(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    r = await _patch(client, lead_auth, "1", **WINDOW)
    assert r.status_code == 422 and r.json()["code"] == "revision_required"
    r = await _patch(client, lead_auth, "1", **WINDOW, revision=7)
    assert r.status_code == 409 and r.json()["code"] == "stale_phase"
    assert r.json()["revision"] == 1
    assert (await _stored("1")).start_date is None


async def test_a_member_is_refused_before_any_date_check(
    client: AsyncClient, lead_auth, member_auth
):
    await _create(client, lead_auth, **PHASE_1)
    for body in (WINDOW, {"start_date": "nonsense"}, {"due_date": 5}):
        r = await _patch(client, member_auth, "1", **body, revision=1)
        assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
        r = await client.post(
            f"{BASE}/phases", json={**PHASE_1, "num": "2", **body}, headers=member_auth
        )
        assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    assert (await _stored("1")).start_date is None


@pytest.mark.parametrize(
    ("dates", "field"),
    [
        ({"start_date": "2026-11-20", "due_date": "2026-11-09"}, "due_date"),  # the wrong order
        ({"start_date": "2026-11-09"}, "due_date"),  # one date alone
        ({"due_date": "2026-11-20"}, "due_date"),
        ({"start_date": "2026-11-09", "due_date": None}, "due_date"),
        ({"start_date": "09.11.2026", "due_date": "2026-11-20"}, "start_date"),
        ({"start_date": "2026-11-09", "due_date": "2026-02-30"}, "due_date"),
        ({"start_date": "2026-11-09", "due_date": "2026-11-20T10:00:00Z"}, "due_date"),
        ({"start_date": 20261109, "due_date": "2026-11-20"}, "start_date"),
        ({"start_date": "1999-12-31", "due_date": "2026-11-20"}, "start_date"),
        ({"start_date": "2026-11-09", "due_date": "2029-11-20"}, "due_date"),  # over two years
    ],
)
async def test_create_refuses_bad_dates(client: AsyncClient, lead_auth, dates, field):
    r = await client.post(f"{BASE}/phases", json={**PHASE_1, **dates}, headers=lead_auth)
    assert r.status_code == 422, r.text
    assert (r.json()["code"], r.json()["field"]) == ("invalid_phase", field)
    assert (await _get(client, lead_auth, "/phases"))["phases"] == []


async def test_a_one_day_phase_is_fine(client: AsyncClient, lead_auth):
    body = await _create(
        client, lead_auth, **PHASE_1, start_date="2026-11-09", due_date="2026-11-09"
    )
    assert body["start_date"] == body["due_date"] == "2026-11-09"


async def test_patch_checks_the_window_against_the_stored_dates(client: AsyncClient, lead_auth):
    await _create(client, lead_auth, **PHASE_1)
    # No window yet: one date alone would leave half a window.
    r = await _patch(client, lead_auth, "1", start_date="2026-11-09", revision=1)
    assert (r.status_code, r.json()["code"], r.json()["field"]) == (
        422,
        "invalid_phase",
        "start_date",
    )
    assert (await _patch(client, lead_auth, "1", **WINDOW, revision=1)).status_code == 200
    # The start after the stored due date, the due date before the stored start, half a clear.
    for body, field in (
        ({"start_date": "2026-11-21"}, "start_date"),
        ({"due_date": "2026-11-08"}, "due_date"),
        ({"start_date": None}, "start_date"),
        ({"due_date": None}, "due_date"),
        ({"due_date": "soon"}, "due_date"),
    ):
        r = await _patch(client, lead_auth, "1", **body, revision=2)
        assert r.status_code == 422, r.text
        assert (r.json()["code"], r.json()["field"]) == ("invalid_phase", field)
    stored = await _stored("1")
    assert (stored.start_date, stored.due_date, stored.revision) == (
        date(2026, 11, 9),
        date(2026, 11, 20),
        2,
    )


# ── MCP ──────────────────────────────────────────────────────────────────────


async def test_mcp_carries_the_dates_and_the_track_plain(
    client: AsyncClient, lead_auth, member, monkeypatch, today
):
    created = await _create(client, lead_auth, **PHASE_1, **WINDOW, status="IN_PROGRESS")
    await _tickets(client, lead_auth, created["id"], ["DONE"] * 5 + ["TODO"] * 5)

    async def actor(db):
        return await db.get(type(member), member.id)

    monkeypatch.setattr(mcp_auth, "_actor", actor)
    monkeypatch.setattr(mcp_roadmap, "_actor", actor)

    rest = await _get(client, lead_auth, "/roadmap")
    out = await mcp_roadmap.roadmap()
    assert out["track"] == rest["track"]
    assert out["track"]["state"] == "behind"
    row = out["open"][0]
    assert (row["start_date"], row["due_date"]) == ("2026-11-09", "2026-11-20")
    assert row["track"] == rest["open"][0]["track"]
    listed = (await mcp_roadmap.list_phases())["phases"][0]
    assert (listed["start_date"], listed["due_date"], listed["track"]) == (
        "2026-11-09",
        "2026-11-20",
        row["track"],
    )
    one = await mcp_roadmap.get_phase("1")
    assert (one["start_date"], one["due_date"], one["track"]) == (
        "2026-11-09",
        "2026-11-20",
        row["track"],
    )


# ── The importer ─────────────────────────────────────────────────────────────


def _file(**phase) -> dict:
    return {
        "phases": [
            {
                "num": "1",
                "title": "Фундамент — монорепо, CI",
                "status": "TODO",
                "area": "INFRA",
                **phase,
            }
        ],
        "backlog": [],
    }


async def _import(client: AsyncClient, auth: dict, document: dict, *, apply: bool):
    return await client.post(
        f"{BASE}/roadmap/import", json={"document": document, "apply": apply}, headers=auth
    )


async def test_the_importer_creates_a_phase_with_its_dates(client: AsyncClient, lead_auth):
    r = await _import(client, lead_auth, _file(**WINDOW), apply=True)
    assert r.status_code == 200, r.text
    stored = await _stored("1")
    assert (stored.start_date, stored.due_date) == (date(2026, 11, 9), date(2026, 11, 20))
    # The same file again: nothing differs.
    r = await _import(client, lead_auth, _file(**WINDOW), apply=False)
    assert r.json()["phases"]["unchanged"] == 1 and r.json()["phases"]["differs"] == 0


async def test_a_file_without_dates_never_reports_the_leads_dates(client: AsyncClient, lead_auth):
    assert (await _import(client, lead_auth, _file(), apply=True)).status_code == 200
    assert (await _stored("1")).start_date is None
    assert (await _patch(client, lead_auth, "1", **WINDOW, revision=1)).status_code == 200
    # Create-only: the dates the lead set stay, and a file that names none does not differ.
    r = await _import(client, lead_auth, _file(), apply=True)
    assert r.json()["phases"]["unchanged"] == 1 and r.json()["phases"]["differs"] == 0
    assert (await _stored("1")).due_date == date(2026, 11, 20)
    # A file with other dates is reported, and still changes nothing.
    other = _file(start_date="2026-11-09", due_date="2026-11-27")
    r = await _import(client, lead_auth, other, apply=True)
    assert r.json()["phases"]["differs"] == 1
    assert (await _stored("1")).due_date == date(2026, 11, 20)


@pytest.mark.parametrize(
    ("dates", "path"),
    [
        ({"start_date": "2026-11-20", "due_date": "2026-11-09"}, "phases[0].due_date"),
        ({"start_date": "2026-11-09"}, "phases[0].due_date"),
        ({"start_date": "soon", "due_date": "2026-11-20"}, "phases[0].start_date"),
    ],
)
async def test_the_importer_refuses_bad_dates(client: AsyncClient, lead_auth, dates, path):
    r = await _import(client, lead_auth, _file(**dates), apply=True)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_roadmap_file"
    assert [e["path"] for e in r.json()["errors"]] == [path]
    assert (await _get(client, lead_auth, "/phases"))["phases"] == []
