"""Ticket dependencies: the reads (Phase 9, 09-02: D-02, D-03, D-08, D-17, D-18; DEP-03).

Every REST ticket row carries `depends_on` (keys by id) and `readiness` {ready, blocked_by,
blocks_count}; single answers (GET, PATCH, create, take) add `dependencies` {needs, blocks, ready,
blocked_by}. A need is closed when it is DONE or WONTFIX. A list response reads `ticket_links` in
exactly two statements, however many rows it returns, and none for an empty list. All computed on
read, never stored.
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import event, select

from src.core.db import SessionLocal, engine
from src.models import Phase, Ticket

BASE = "/api/v1"


async def _ticket(client: AsyncClient, auth: dict, title: str = "Dep read", **body) -> int:
    payload = {"title": title, "area": "BACKEND", **body}
    r = await client.post(f"{BASE}/tickets", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _needs(client: AsyncClient, auth: dict, ticket_id: int, *dep_ids: int) -> dict:
    r = await client.patch(
        f"{BASE}/tickets/UL-{ticket_id}",
        json={"depends_on": [f"UL-{d}" for d in dep_ids]},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _status(client: AsyncClient, auth: dict, ticket_id: int, status: str) -> None:
    r = await client.patch(f"{BASE}/tickets/UL-{ticket_id}", json={"status": status}, headers=auth)
    assert r.status_code == 200, r.text


async def _get(client: AsyncClient, auth: dict, ticket_id: int) -> dict:
    r = await client.get(f"{BASE}/tickets/UL-{ticket_id}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _ref(ticket_id: int, title: str, status: str) -> dict:
    return {
        "id": ticket_id,
        "key": f"UL-{ticket_id}",
        "title": title,
        "status": status,
        "closed": status in ("DONE", "WONTFIX"),
    }


async def _counted(client: AsyncClient, auth: dict, url: str) -> tuple[int, dict]:
    """GET `url` and count the statements naming `ticket_links`."""
    statements: list[str] = []

    def _count(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _count)
    try:
        r = await client.get(url, headers=auth)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _count)
    assert r.status_code == 200, r.text
    return sum(1 for s in statements if "ticket_links" in s), r.json()


async def _seed(client: AsyncClient, auth: dict) -> tuple[int, int, int, int]:
    """`t` needs `done` (DONE) and `todo` (TODO); `dependant` needs `t`."""
    done = await _ticket(client, auth, "Needed and done")
    todo = await _ticket(client, auth, "Needed and open")
    t = await _ticket(client, auth, "The ticket")
    dependant = await _ticket(client, auth, "Waits on the ticket")
    await _status(client, auth, done, "DONE")
    await _needs(client, auth, t, done, todo)
    await _needs(client, auth, dependant, t)
    return done, todo, t, dependant


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_a_ticket_says_what_it_needs_and_whether_it_is_ready(
    client: AsyncClient, lead_auth, member_auth
):
    done, todo, t, dependant = await _seed(client, lead_auth)

    body = await _get(client, member_auth, t)
    assert body["depends_on"] == [f"UL-{done}", f"UL-{todo}"]
    assert body["readiness"] == {"ready": False, "blocked_by": [f"UL-{todo}"], "blocks_count": 1}
    assert body["dependencies"] == {
        # Open first, then closed.
        "needs": [_ref(todo, "Needed and open", "TODO"), _ref(done, "Needed and done", "DONE")],
        "blocks": [_ref(dependant, "Waits on the ticket", "TODO")],
        "ready": False,
        "blocked_by": [f"UL-{todo}"],
    }

    # Every list row carries the same readiness, and no block.
    r = await client.get(f"{BASE}/tickets", headers=member_auth)
    rows = {row["id"]: row for row in r.json()["items"]}
    assert rows[t]["depends_on"] == [f"UL-{done}", f"UL-{todo}"]
    assert rows[t]["readiness"] == body["readiness"]
    assert rows[t]["dependencies"] is None
    assert rows[dependant]["readiness"] == {
        "ready": False,
        "blocked_by": [f"UL-{t}"],
        "blocks_count": 0,
    }
    assert rows[todo]["readiness"] == {"ready": True, "blocked_by": [], "blocks_count": 1}


async def test_a_wontfix_need_counts_as_closed(client: AsyncClient, lead_auth, member_auth):
    _, todo, t, _ = await _seed(client, lead_auth)
    await _status(client, lead_auth, todo, "WONTFIX")
    body = await _get(client, member_auth, t)
    assert body["readiness"] == {"ready": True, "blocked_by": [], "blocks_count": 1}
    assert body["dependencies"]["ready"] is True
    assert body["dependencies"]["blocked_by"] == []
    assert [n["closed"] for n in body["dependencies"]["needs"]] == [True, True]


async def test_a_ticket_with_no_links_is_ready_and_empty(client: AsyncClient, member_auth):
    t = await _ticket(client, member_auth)
    body = await _get(client, member_auth, t)
    assert body["depends_on"] == []
    assert body["readiness"] == {"ready": True, "blocked_by": [], "blocks_count": 0}
    assert body["dependencies"] == {"needs": [], "blocks": [], "ready": True, "blocked_by": []}

    # The create answer carries the block too.
    r = await client.post(
        f"{BASE}/tickets", json={"title": "Fresh", "area": "BACKEND"}, headers=member_auth
    )
    assert r.status_code == 201, r.text
    assert r.json()["dependencies"] == {
        "needs": [],
        "blocks": [],
        "ready": True,
        "blocked_by": [],
    }


async def test_a_list_reads_the_links_in_two_statements(
    client: AsyncClient, lead_auth, member_auth
):
    first = await _ticket(client, lead_auth, "Root")
    for i in range(50):
        t = await _ticket(client, lead_auth, f"Needs root {i}")
        await _needs(client, lead_auth, t, first)

    one, _ = await _counted(client, member_auth, f"{BASE}/tickets?limit=1")
    fifty, big = await _counted(client, member_auth, f"{BASE}/tickets?limit=50")
    assert one == fifty == 2
    assert len(big["items"]) == 50


async def test_an_empty_list_reads_no_links(client: AsyncClient, member_auth):
    count, body = await _counted(client, member_auth, f"{BASE}/tickets")
    assert body["items"] == []
    assert count == 0


async def test_cycle_and_phase_rows_carry_readiness(client: AsyncClient, lead_auth, member_auth):
    done, todo, t, _ = await _seed(client, lead_auth)
    want = {"ready": False, "blocked_by": [f"UL-{todo}"], "blocks_count": 1}

    # IN_PROGRESS puts the ticket into the active week.
    await _status(client, lead_auth, t, "IN_PROGRESS")
    r = await client.get(f"{BASE}/cycles/current", headers=member_auth)
    assert r.status_code == 200, r.text
    rows = {row["id"]: row for row in r.json()["tickets"]}
    assert rows[t]["readiness"] == want
    assert rows[t]["depends_on"] == [f"UL-{done}", f"UL-{todo}"]

    r = await client.post(
        f"{BASE}/phases",
        json={"num": "3", "title": "Graph — a", "area": "BACKEND"},
        headers=lead_auth,
    )
    assert r.status_code == 201, r.text
    async with SessionLocal() as db:
        phase = (await db.execute(select(Phase).where(Phase.num == "3"))).scalar_one()
        (await db.get(Ticket, t)).phase_id = phase.id
        await db.commit()
    r = await client.get(f"{BASE}/phases/3", headers=member_auth)
    assert r.status_code == 200, r.text
    rows = {row["id"]: row for row in r.json()["tickets"]}
    assert rows[t]["readiness"] == want


async def test_patch_answers_with_the_updated_block(client: AsyncClient, lead_auth):
    done, _todo, t, _ = await _seed(client, lead_auth)
    body = await _needs(client, lead_auth, t, done)
    assert body["depends_on"] == [f"UL-{done}"]
    assert body["readiness"] == {"ready": True, "blocked_by": [], "blocks_count": 1}
    assert body["dependencies"]["needs"] == [_ref(done, "Needed and done", "DONE")]
    assert body["dependencies"]["ready"] is True

    # A status change on a need shows on the needing ticket at once.
    await _status(client, lead_auth, done, "IN_PROGRESS")
    body = await _get(client, lead_auth, t)
    assert body["readiness"]["blocked_by"] == [f"UL-{done}"]
    assert body["dependencies"]["needs"][0]["closed"] is False
