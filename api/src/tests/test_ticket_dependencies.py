"""Ticket dependencies: the one write rule (Phase 9, 09-01: D-01, D-04, D-05, D-06, D-15; DEP-02).

A ticket's needs are a whole list (`depends_on`) of the tickets it needs. Only SYSTEM, an active
lead or a sub-lead may change the set (403 `forbidden` for a plain member); an equal set is never
refused. Self links, unknown tickets, malformed keys, loops and too many needs are 422 with stable
codes, and nothing is written. Every real change writes one silent `DEPENDENCY_CHANGE` event
`{added, removed}` (keys sorted by id) on the needing ticket only, and no notification.
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import ActivityEvent, Cycle, Notification, Ticket, TicketLink

BASE = "/api/v1"


async def _ticket(client: AsyncClient, auth: dict, title: str = "Dep probe", **body) -> int:
    payload = {"title": title, "area": "BACKEND", **body}
    r = await client.post(f"{BASE}/tickets", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _links(ticket_id: int | None = None) -> list[tuple[int, int]]:
    """Stored `(ticket_id, depends_on_id)` rows, all or one ticket's, sorted."""
    stmt = select(TicketLink.ticket_id, TicketLink.depends_on_id)
    if ticket_id is not None:
        stmt = stmt.where(TicketLink.ticket_id == ticket_id)
    async with SessionLocal() as db:
        return sorted(tuple(r) for r in (await db.execute(stmt)).all())


async def _events(ticket_id: int, kind: str = "DEPENDENCY_CHANGE") -> list[ActivityEvent]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == kind)
                    .order_by(ActivityEvent.id)
                )
            )
            .scalars()
            .all()
        )


async def _notification_count() -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(Notification))).scalar_one()


async def _updated_at(ticket_id: int):
    async with SessionLocal() as db:
        return (await db.get(Ticket, ticket_id)).updated_at


async def _patch(client: AsyncClient, auth: dict, ticket_id: int, refs: object, **extra):
    return await client.patch(
        f"{BASE}/tickets/UL-{ticket_id}", json={"depends_on": refs, **extra}, headers=auth
    )


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_a_lead_links_a_ticket_and_a_member_is_refused(
    client: AsyncClient, lead, lead_auth, member, member_auth, sub_lead, sub_lead_auth
):
    a = await _ticket(client, lead_auth, "Needed A")
    b = await _ticket(client, lead_auth, "Needed B")
    t = await _ticket(client, lead_auth, "Needs both")
    notes_before = await _notification_count()
    updated_before = await _updated_at(t)

    r = await _patch(client, lead_auth, t, [f"UL-{a}", b])
    assert r.status_code == 200, r.text
    assert await _links(t) == [(t, a), (t, b)]
    events = await _events(t)
    assert len(events) == 1
    assert events[0].payload_json == {"added": [f"UL-{a}", f"UL-{b}"], "removed": []}
    assert events[0].actor_id == lead.id
    assert await _notification_count() == notes_before  # D-04: never notifies
    assert await _updated_at(t) == updated_before  # a links-only change keeps updated_at

    # The history lists it.
    r = await client.get(f"{BASE}/tickets/UL-{t}/events", headers=lead_auth)
    assert r.status_code == 200
    assert [e["kind"] for e in r.json()].count("DEPENDENCY_CHANGE") == 1

    # The same set in another order and form writes nothing.
    r = await _patch(client, lead_auth, t, [str(b), f"#{a}"])
    assert r.status_code == 200, r.text
    assert len(await _events(t)) == 1

    # A plain member who changes the set is refused, and nothing is written.
    r = await _patch(client, member_auth, t, [f"UL-{a}"])
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _links(t) == [(t, a), (t, b)]
    assert len(await _events(t)) == 1

    # A plain member's ordinary edit with the unchanged list passes.
    r = await _patch(client, member_auth, t, [f"UL-{a}", f"UL-{b}"], title="x")
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "x"
    assert len(await _events(t)) == 1

    # A sub-lead may change it.
    r = await _patch(client, sub_lead_auth, t, [f"UL-{a}"])
    assert r.status_code == 200, r.text
    assert await _links(t) == [(t, a)]
    events = await _events(t)
    assert len(events) == 2
    assert events[1].payload_json == {"added": [], "removed": [f"UL-{b}"]}
    assert events[1].actor_id == sub_lead.id


async def test_self_unknown_malformed_and_null_are_refused(client: AsyncClient, lead, lead_auth):
    t = await _ticket(client, lead_auth)

    r = await _patch(client, lead_auth, t, [f"UL-{t}"])
    assert r.status_code == 422 and r.json()["code"] == "dependency_self", r.text

    r = await _patch(client, lead_auth, t, ["UL-999", "UL-998"])
    assert r.status_code == 422 and r.json()["code"] == "unknown_ticket_keys", r.text
    assert r.json()["keys"] == ["UL-998", "UL-999"]

    r = await _patch(client, lead_auth, t, [True])
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text

    r = await _patch(client, lead_auth, t, None)
    assert r.status_code == 422 and r.json()["code"] == "invalid_input", r.text

    assert await _links() == []
    assert await _events(t) == []


async def test_a_member_is_refused_before_the_cycle_moves(
    client: AsyncClient, lead, lead_auth, member, member_auth
):
    a = await _ticket(client, lead_auth, "Needed")
    t = await _ticket(client, lead_auth, "Needs")

    r = await _patch(client, member_auth, t, [a], status="IN_PROGRESS")
    assert r.status_code == 403, r.text
    assert await _links() == []
    assert await _events(t) == []
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, t)
        assert ticket.status == "TODO" and ticket.cycle_id is None
        assert (await db.execute(select(func.count()).select_from(Cycle))).scalar_one() == 0


async def test_a_member_may_send_the_stored_empty_list(client: AsyncClient, member, member_auth):
    t = await _ticket(client, member_auth)
    r = await _patch(client, member_auth, t, [], title="Renamed")
    assert r.status_code == 200, r.text
    assert await _events(t) == []


async def test_deleting_a_ticket_drops_its_links_both_ways(client: AsyncClient, lead, lead_auth):
    a = await _ticket(client, lead_auth, "Needed")
    t = await _ticket(client, lead_auth, "Middle")
    c = await _ticket(client, lead_auth, "Needs middle")
    assert (await _patch(client, lead_auth, t, [a])).status_code == 200
    assert (await _patch(client, lead_auth, c, [t])).status_code == 200
    assert await _links() == sorted([(t, a), (c, t)])

    r = await client.delete(f"{BASE}/tickets/UL-{a}", headers=lead_auth)
    assert r.status_code == 204
    assert await _links() == [(c, t)]
    assert len(await _events(t)) == 1  # the cascade writes no event

    r = await client.delete(f"{BASE}/tickets/UL-{t}", headers=lead_auth)
    assert r.status_code == 204
    assert await _links() == []
    assert len(await _events(c)) == 1
