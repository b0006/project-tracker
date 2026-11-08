"""Roadmap phases over REST (Phase 5.2, 05.2-01: D-01..D-10, RMAP-01, RMAP-03).

A lead adds phases; every active teammate reads the overview, the phase list and one phase with
its tickets. Numbers and titles follow `core/phase_nums.py`, every field limit comes back with
its own code, and a member's write is 403 before any check.
"""

from __future__ import annotations

from httpx import AsyncClient

BASE = "/api/v1"

PHASE_1 = {"num": "1", "title": "Фундамент — монорепо, CI", "area": "INFRA"}


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_lead_creates_a_phase_and_a_member_reads_the_roadmap(
    client: AsyncClient, lead_auth, member_auth
):
    created = await _create(client, lead_auth, **PHASE_1)
    assert created["num"] == "1"
    assert created["revision"] == 1
    assert created["theme"] == "Фундамент"
    assert created["scope"] == ["монорепо", "CI"]
    assert created["status"] == "TODO"
    assert created["is_backlog"] is False

    r = await client.get(f"{BASE}/roadmap", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"] == {"TODO": 1, "IN_PROGRESS": 0, "DONE": 0, "backlog": 0}
    assert [p["num"] for p in body["open"]] == ["1"]
    row = body["open"][0]
    assert row["theme"] == "Фундамент"
    assert row["scope"] == ["монорепо", "CI"]
    assert row["ready"] is True
    assert row["depends_on"] == [] and row["blocks"] == []
    assert row["progress"] == {"done": 0, "total": 0, "open_tickets": 0, "by_status": {}}
    assert body["recently_closed"] == [] and body["backlog"] == []

    r = await client.get(f"{BASE}/phases/1", headers=member_auth)
    assert r.status_code == 200, r.text
    phase = r.json()
    assert phase["num"] == "1"
    assert phase["title"] == PHASE_1["title"]
    assert phase["revision"] == 1
    assert phase["tickets"] == []
    assert phase["goal"] == "" and phase["success_criteria"] == []

    r = await client.post(f"{BASE}/phases", json={**PHASE_1, "num": "2"}, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
