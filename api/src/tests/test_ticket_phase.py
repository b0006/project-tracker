"""Tickets in roadmap phases (Phase 5.2, 05.2-03: D-04, D-05, D-06, D-08, RMAP-02).

Any active member who may edit a ticket puts it in a phase or takes it out. Every real move writes
one `PHASE_CHANGE` event `{from, to}` with the phase numbers of the time, the ticket names its
phase on every row, and the phase lists the ticket and counts it in its progress.
"""

from __future__ import annotations

from httpx import AsyncClient

BASE = "/api/v1"

PHASE_52 = {"num": "5.2", "title": "Roadmap — phases, tickets", "area": "TRACKER"}


async def _phase(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _ticket(client: AsyncClient, auth: dict, **body) -> dict:
    payload = {"title": "Phase probe", "area": "BACKEND", **body}
    r = await client.post(f"{BASE}/tickets", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _events(client: AsyncClient, auth: dict, key: str, kind: str = "PHASE_CHANGE") -> list:
    r = await client.get(f"{BASE}/tickets/{key}/events", headers=auth)
    assert r.status_code == 200, r.text
    return [e for e in r.json() if e["kind"] == kind]


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_member_puts_a_ticket_in_a_phase_and_the_phase_shows_it(
    client: AsyncClient, lead_auth, member_auth
):
    phase = await _phase(client, lead_auth, **PHASE_52)
    t = await _ticket(client, member_auth)
    assert t["phase"] is None

    r = await client.patch(
        f"{BASE}/tickets/{t['key']}", json={"phase_id": phase["id"]}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["phase"] == {"id": phase["id"], "num": "5.2", "title": PHASE_52["title"]}

    r = await client.get(f"{BASE}/tickets/{t['key']}/events", headers=member_auth)
    assert r.status_code == 200, r.text
    last = r.json()[-1]
    assert last["kind"] == "PHASE_CHANGE"
    assert last["payload_json"] == {"from": None, "to": "5.2"}
    assert len(await _events(client, member_auth, t["key"])) == 1

    r = await client.get(f"{BASE}/phases/5.2", headers=member_auth)
    assert r.status_code == 200, r.text
    detail = r.json()
    assert [x["key"] for x in detail["tickets"]] == [t["key"]]
    assert detail["tickets"][0]["phase"]["num"] == "5.2"
    assert detail["progress"]["total"] == 1
