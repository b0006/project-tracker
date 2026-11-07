"""Tests for enums + views after 0.6.2:

- Status enum restored to 8 values (IDEA, BACKLOG, TODO, IN_PROGRESS, IN_REVIEW, BLOCKED, DONE, WONTFIX).
- TRACKER is a valid area.
- active view = TODO/IN_PROGRESS/IN_REVIEW/BLOCKED (TODO included — scheduled work).
- backlog view = IDEA/BACKLOG (unscheduled / grooming surface).
- archive view = DONE/WONTFIX.
"""

from __future__ import annotations

from httpx import AsyncClient


async def test_backlog_status_accepted(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "x", "area": "FRONTEND", "status": "BACKLOG"},
        headers=alice_auth,
    )
    assert r.status_code == 201
    assert r.json()["status"] == "BACKLOG"


async def test_tracker_area_accepted(client: AsyncClient, alice_auth):
    r = await client.post(
        "/api/v1/tickets",
        json={"title": "deploy tix", "area": "TRACKER"},
        headers=alice_auth,
    )
    assert r.status_code == 201
    assert r.json()["area"] == "TRACKER"


async def test_view_active_includes_todo(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "a", "area": "FRONTEND", "status": "TODO"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "b", "area": "FRONTEND", "status": "IN_PROGRESS"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "c", "area": "FRONTEND", "status": "BACKLOG"},
        headers=alice_auth,
    )

    r = await client.get("/api/v1/tickets?view=active", headers=alice_auth)
    titles = {t["title"] for t in r.json()["items"]}
    assert "a" in titles  # TODO → Active
    assert "b" in titles  # IN_PROGRESS → Active
    assert "c" not in titles  # BACKLOG stays in Backlog


async def test_view_backlog_holds_idea_and_backlog(client: AsyncClient, alice_auth):
    await client.post(
        "/api/v1/tickets",
        json={"title": "b1", "area": "FRONTEND", "status": "BACKLOG"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "i1", "area": "FRONTEND", "status": "IDEA"},
        headers=alice_auth,
    )
    await client.post(
        "/api/v1/tickets",
        json={"title": "t1", "area": "FRONTEND", "status": "TODO"},
        headers=alice_auth,
    )

    r = await client.get("/api/v1/tickets?view=backlog", headers=alice_auth)
    titles = {t["title"] for t in r.json()["items"]}
    assert titles == {"b1", "i1"}
