"""Every ticket knows its cycle (CYC-06 fields; D-12, D-16, RESEARCH A2): `cycle_key`,
`added_mid_cycle` and `carry_count` on every REST ticket and `cycle`, `added_mid_cycle`,
`carry_count` on every MCP ticket row, never a week stale on Monday morning.

Time is pinned in every test (ADR 0013); REST tests log in inside the travel block.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import Cycle

from .test_cycles import (
    MONDAY_W46,
    THURSDAY_W45,
    THURSDAY_W46,
    _counts,
    _ensure,
    _seed,
    _travel,
)

THURSDAY_W47 = datetime(2026, 11, 19, 12, tzinfo=UTC)
BADGES = ("cycle_key", "added_mid_cycle", "carry_count")


def _badges(t: dict) -> tuple:
    return tuple(t[k] for k in BADGES)


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def test_every_rest_ticket_route_returns_the_badge_fields(client, login, lead, alice):
    planned, free = await _seed(
        lead, [("Planned", "TODO", [alice.id]), ("Free", "TODO", [])], THURSDAY_W46
    )
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        listed = await client.get("/api/v1/tickets", headers=auth)
        single = await client.get(f"/api/v1/tickets/UL-{planned}", headers=auth)
        dash = await client.get("/api/v1/dashboard", headers=auth)
        detail = await client.get("/api/v1/cycles/current", headers=auth)
        free_list = await client.get("/api/v1/cycles/current/unassigned", headers=auth)
        created = await client.post(
            "/api/v1/tickets",
            json={"title": "Started", "area": "BACKEND", "status": "IN_PROGRESS"},
            headers=auth,
        )
        patched = await client.patch(
            f"/api/v1/tickets/UL-{planned}", json={"priority": "HIGH"}, headers=auth
        )
        taken = await client.post(f"/api/v1/tickets/UL-{free}/take", headers=auth)

    in_week = ("2026-W46", True, 0)  # seeded on Thursday: added after the week started
    for r in (listed, single, dash, detail, free_list, created, patched, taken):
        assert r.status_code < 300, r.text
    assert {t["key"]: _badges(t) for t in listed.json()["items"]} == {
        f"UL-{planned}": in_week,
        f"UL-{free}": in_week,
    }
    assert _badges(single.json()) == in_week
    assert [_badges(t) for t in dash.json()["my_open_tickets"]] == [in_week]
    assert [_badges(t) for t in detail.json()["tickets"]] == [in_week, in_week]
    assert [_badges(t) for t in free_list.json()["items"]] == [in_week]
    assert _badges(created.json()) == in_week  # auto-added on creation (D-22)
    assert _badges(patched.json()) == in_week
    assert _badges(taken.json()) == in_week


async def test_a_ticket_outside_every_cycle_has_empty_badges(client, login, lead, alice):
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.post(
            "/api/v1/tickets", json={"title": "Idea", "area": "QA", "status": "IDEA"}, headers=auth
        )
    assert _badges(r.json()) == (None, False, 0)


async def test_carried_twice_shows_two_and_a_closed_week_keeps_its_done_ticket(
    client, login, lead, alice
):
    slipping, shipped = await _seed(
        lead, [("Slipping", "TODO", []), ("Shipped", "DONE", [])], THURSDAY_W45
    )
    await _ensure(THURSDAY_W46)  # someone used the tracker in W46: first carry
    with _travel(THURSDAY_W47):  # second carry
        auth = await login(client, alice.username)
        s = await client.get(f"/api/v1/tickets/UL-{slipping}", headers=auth)
        d = await client.get(f"/api/v1/tickets/UL-{shipped}", headers=auth)
    assert _badges(s.json()) == ("2026-W47", False, 2)
    assert _badges(d.json()) == ("2026-W45", False, 0)


async def test_the_first_list_on_monday_closes_last_week_and_commits(client, login, lead, alice):
    (slipping,) = await _seed(lead, [("Slipping", "TODO", [])], THURSDAY_W45)
    with _travel(MONDAY_W46):
        auth = await login(client, alice.username)
        first = await client.get("/api/v1/tickets", headers=auth)
        after_first = await _counts()
        second = await client.get("/api/v1/tickets", headers=auth)
        assert await _counts() == after_first  # the second read writes nothing
    assert [_badges(t) for t in first.json()["items"]] == [("2026-W46", False, 1)]
    assert first.json()["items"] == second.json()["items"]
    async with SessionLocal() as db:  # the lazy close was committed by the GET
        statuses = {c.key: c.status for c in (await db.execute(select(Cycle))).scalars()}
    assert statuses == {"2026-W45": "closed", "2026-W46": "active"}
    assert slipping


MCP_BADGES = ("cycle", "added_mid_cycle", "carry_count")


def _mcp_badges(row: dict) -> tuple:
    return tuple(row[k] for k in MCP_BADGES)


async def test_every_mcp_ticket_row_carries_the_badges(as_user, lead, alice):
    (planned,) = await _seed(lead, [("Planned", "TODO", [alice.id])], THURSDAY_W46)
    (free,) = await _seed(lead, [("Free kanban", "TODO", [])], THURSDAY_W46)
    as_user(alice)
    in_week = ("2026-W46", True, 0)
    with _travel(THURSDAY_W46):
        rows = {
            "list_tickets": (await m.list_tickets())["items"],
            "my_work": (await m.my_work())["by_status"]["TODO"],
            "board": (await m.board())["columns"]["TODO"],
            "search": await m.search("kanban"),
            "get_ticket": [await m.get_ticket(planned)],
            "update_ticket": [await m.update_ticket(planned, priority="HIGH")],
            "create_ticket": [await m.create_ticket(title="Go", area="QA", status="IN_PROGRESS")],
            "cycle_status": (await m.cycle_status())["tickets"],
            "take_ticket": [await m.take_ticket(free)],
        }
    for tool, found in rows.items():
        assert found, tool
        for row in found:
            assert next(iter(row)) == "key", tool
            assert _mcp_badges(row) == in_week, (tool, row)
