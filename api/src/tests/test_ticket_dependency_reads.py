"""Ticket dependencies: the reads (Phase 9, 09-02: D-02, D-03, D-08, D-17, D-18; DEP-03).

Every REST ticket row carries `depends_on` (keys by id) and `readiness` {ready, blocked_by,
blocks_count}; single answers (GET, PATCH, create, take) add `dependencies` {needs, blocks, ready,
blocked_by}. A need is closed when it is DONE or WONTFIX. A list response reads `ticket_links` in
exactly two statements, however many rows it returns, and none for an empty list. All computed on
read, never stored.
"""

from __future__ import annotations

from itertools import pairwise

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


# ── Task 2: the tree (D-03, D-18) ────────────────────────────────────────────


def _tree_shape(nodes: list[dict]) -> list:
    return [(n["key"], n["repeat"], _tree_shape(n["children"])) for n in nodes]


async def test_the_tree_in_both_directions(client: AsyncClient, lead_auth, member_auth):
    # top needs mid1 and mid2; both need base (DONE).
    base = await _ticket(client, lead_auth, "Base")
    mid1 = await _ticket(client, lead_auth, "Mid 1")
    mid2 = await _ticket(client, lead_auth, "Mid 2")
    top = await _ticket(client, lead_auth, "Top")
    await _status(client, lead_auth, base, "DONE")
    await _needs(client, lead_auth, mid1, base)
    await _needs(client, lead_auth, mid2, base)
    await _needs(client, lead_auth, top, mid1, mid2)

    r = await client.get(f"{BASE}/tickets/UL-{top}/dependencies/tree", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["root"] == _ref(top, "Top", "TODO")
    assert body["direction"] == "needs"
    assert body["truncated"] is False
    assert body["max_depth"] == 30 and body["max_nodes"] == 200
    assert _tree_shape(body["nodes"]) == [
        (f"UL-{mid1}", False, [(f"UL-{base}", False, [])]),
        (f"UL-{mid2}", False, [(f"UL-{base}", True, [])]),
    ]
    leaf = body["nodes"][0]["children"][0]
    assert {k: leaf[k] for k in ("id", "title", "status", "closed")} == {
        "id": base,
        "title": "Base",
        "status": "DONE",
        "closed": True,
    }

    r = await client.get(
        f"{BASE}/tickets/UL-{base}/dependencies/tree?direction=blocks", headers=member_auth
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["direction"] == "blocks"
    assert _tree_shape(body["nodes"]) == [
        (f"UL-{mid1}", False, [(f"UL-{top}", False, [])]),
        (f"UL-{mid2}", False, [(f"UL-{top}", True, [])]),
    ]

    # A ticket with no links has an empty tree.
    r = await client.get(
        f"{BASE}/tickets/UL-{top}/dependencies/tree?direction=blocks", headers=member_auth
    )
    assert r.json()["nodes"] == [] and r.json()["truncated"] is False


async def test_the_tree_refuses_a_bad_direction_and_a_missing_ticket(
    client: AsyncClient, member_auth
):
    t = await _ticket(client, member_auth)
    r = await client.get(
        f"{BASE}/tickets/UL-{t}/dependencies/tree?direction=sideways", headers=member_auth
    )
    assert r.status_code == 422 and r.json()["code"] == "invalid_input", r.text
    r = await client.get(f"{BASE}/tickets/UL-999/dependencies/tree", headers=member_auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found", r.text
    r = await client.get(f"{BASE}/tickets/abc/dependencies/tree", headers=member_auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text


async def test_a_long_chain_is_cut_at_thirty_levels(client: AsyncClient, lead_auth, member_auth):
    ids = [await _ticket(client, lead_auth, f"Chain {i}") for i in range(35)]
    for needer, needed in pairwise(ids):
        await _needs(client, lead_auth, needer, needed)

    r = await client.get(f"{BASE}/tickets/UL-{ids[0]}/dependencies/tree", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["truncated"] is True
    depth, nodes = 0, body["nodes"]
    while nodes:
        depth += 1
        assert len(nodes) == 1
        nodes = nodes[0]["children"]
    assert depth == 30


# ── Task 3: the phase graph (D-03, D-08, D-18) ───────────────────────────────


async def _phase(client: AsyncClient, auth: dict, num: str) -> int:
    r = await client.post(
        f"{BASE}/phases",
        json={"num": num, "title": f"Graph {num} — a", "area": "BACKEND"},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _into_phase(phase_id: int, *ticket_ids: int) -> None:
    async with SessionLocal() as db:
        for ticket_id in ticket_ids:
            (await db.get(Ticket, ticket_id)).phase_id = phase_id
        await db.commit()


async def test_the_phase_graph_lays_tickets_out_by_depth(
    client: AsyncClient, lead_auth, member_auth
):
    phase_id = await _phase(client, lead_auth, "3")
    a = await _ticket(client, lead_auth, "Phase A")
    b = await _ticket(client, lead_auth, "Phase B")
    c = await _ticket(client, lead_auth, "Phase C")
    out_needed = await _ticket(client, lead_auth, "Outside needed")
    out_waiting = await _ticket(client, lead_auth, "Outside waiting")
    await _into_phase(phase_id, a, b, c)
    await _needs(client, lead_auth, b, a)
    await _needs(client, lead_auth, c, b, out_needed)
    await _needs(client, lead_auth, out_waiting, c)
    await _status(client, lead_auth, a, "DONE")

    r = await client.get(f"{BASE}/phases/3/graph", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["num"] == "3"
    assert body["levels"] == [[f"UL-{a}"], [f"UL-{b}"], [f"UL-{c}"]]
    tickets = {t["key"]: t for t in body["tickets"]}
    assert [t["depth"] for t in body["tickets"]] == [0, 1, 2]
    assert tickets[f"UL-{a}"]["needs"] == [] and tickets[f"UL-{a}"]["needs_outside"] == []
    assert tickets[f"UL-{b}"]["needs"] == [f"UL-{a}"]
    assert tickets[f"UL-{c}"]["needs"] == [f"UL-{b}"]
    assert tickets[f"UL-{c}"]["needs_outside"] == [f"UL-{out_needed}"]
    assert tickets[f"UL-{c}"]["title"] == "Phase C"
    assert tickets[f"UL-{a}"]["status"] == "DONE"
    assert body["outside"] == [
        {
            **_ref(out_needed, "Outside needed", "TODO"),
            "needed_by": [f"UL-{c}"],
            "needs": [],
        },
        {
            **_ref(out_waiting, "Outside waiting", "TODO"),
            "needed_by": [],
            "needs": [f"UL-{c}"],
        },
    ]

    # Each graph ticket's readiness is its REST row's.
    r = await client.get(f"{BASE}/phases/3", headers=member_auth)
    rows = {row["key"]: row["readiness"] for row in r.json()["tickets"]}
    assert {k: t["readiness"] for k, t in tickets.items()} == rows
    assert rows[f"UL-{b}"] == {"ready": True, "blocked_by": [], "blocks_count": 1}
    assert rows[f"UL-{c}"] == {
        "ready": False,
        "blocked_by": [f"UL-{b}", f"UL-{out_needed}"],
        "blocks_count": 1,
    }


async def test_blocks_count_counts_only_open_dependants(
    client: AsyncClient, lead_auth, member_auth
):
    """WR-04: `Blocks n` names work still held up, so a DONE or WONTFIX dependant is not counted
    on REST rows, the phase graph or MCP get_phase; the Blocks list still names every one."""
    phase_id = await _phase(client, lead_auth, "6")
    needed = await _ticket(client, lead_auth, "Needed")
    done = await _ticket(client, lead_auth, "Done dependant")
    dropped = await _ticket(client, lead_auth, "Dropped dependant")
    waiting = await _ticket(client, lead_auth, "Open dependant")
    await _into_phase(phase_id, needed, done, waiting)
    for dependant in (done, dropped, waiting):
        await _needs(client, lead_auth, dependant, needed)
    await _status(client, lead_auth, done, "DONE")
    await _status(client, lead_auth, dropped, "WONTFIX")

    body = await _get(client, member_auth, needed)
    assert body["readiness"]["blocks_count"] == 1
    assert [b["id"] for b in body["dependencies"]["blocks"]] == [waiting, done, dropped]

    r = await client.get(f"{BASE}/phases/6", headers=member_auth)
    rows = {row["key"]: row["readiness"] for row in r.json()["tickets"]}
    assert rows[f"UL-{needed}"]["blocks_count"] == 1
    r = await client.get(f"{BASE}/phases/6/graph", headers=member_auth)
    graph = {t["key"]: t["readiness"] for t in r.json()["tickets"]}
    assert graph[f"UL-{needed}"]["blocks_count"] == 1

    await _status(client, lead_auth, waiting, "DONE")
    assert (await _get(client, member_auth, needed))["readiness"]["blocks_count"] == 0
    r = await client.get(f"{BASE}/phases/6/graph", headers=member_auth)
    graph = {t["key"]: t["readiness"] for t in r.json()["tickets"]}
    assert graph[f"UL-{needed}"]["blocks_count"] == 0


async def test_the_phase_graph_refuses_a_bad_or_unknown_number(
    client: AsyncClient, lead_auth, member_auth
):
    r = await client.get(f"{BASE}/phases/x.y/graph", headers=member_auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_phase_num", r.text
    r = await client.get(f"{BASE}/phases/77/graph", headers=member_auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found", r.text

    await _phase(client, lead_auth, "4")
    r = await client.get(f"{BASE}/phases/4/graph", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json() == {"num": "4", "levels": [], "tickets": [], "outside": []}


async def test_the_phase_graph_runs_a_fixed_number_of_statements(
    client: AsyncClient, lead_auth, member_auth
):
    async def graph_statements(num: str, size: int) -> tuple[int, int]:
        phase_id = await _phase(client, lead_auth, num)
        outside = await _ticket(client, lead_auth, f"Outside {num}")
        ids = [await _ticket(client, lead_auth, f"{num} #{i}") for i in range(size)]
        await _into_phase(phase_id, *ids)
        for needer, needed in pairwise(ids):
            await _needs(client, lead_auth, needer, needed, outside)

        statements: list[str] = []

        def _count(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", _count)
        try:
            r = await client.get(f"{BASE}/phases/{num}/graph", headers=member_auth)
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", _count)
        assert r.status_code == 200, r.text
        assert len(r.json()["tickets"]) == size
        return len(statements), sum(1 for s in statements if "ticket_links" in s)

    small = await graph_statements("5", 3)
    big = await graph_statements("6", 12)
    assert small == big
    assert small[1] == 1
