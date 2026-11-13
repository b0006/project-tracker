"""Ticket dependencies: the one write rule (Phase 9, 09-01: D-01, D-04, D-05, D-06, D-15; DEP-02).

A ticket's needs are a whole list (`depends_on`) of the tickets it needs. Only SYSTEM, an active
lead or a sub-lead may change the set (403 `forbidden` for a plain member); an equal set is never
refused. Self links, unknown tickets, malformed keys, loops and too many needs are 422 with stable
codes, and nothing is written. Every real change writes one silent `DEPENDENCY_CHANGE` event
`{added, removed}` (keys sorted by id) on the needing ticket only, and no notification.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text

from src.core.db import SessionLocal
from src.core.errors import ForbiddenError, UnprocessableError
from src.models import ActivityEvent, Cycle, Notification, Ticket, TicketLink, User
from src.services import ticket_service
from src.services.authz import SYSTEM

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


# ── Task 2: the cap, loops, creation, bulk and the single-link helpers ───────


async def _watermark() -> int | None:
    async with SessionLocal() as db:
        return (
            await db.execute(text("SELECT high_water FROM ticket_key_watermark WHERE id = 1"))
        ).scalar_one_or_none()


async def _many(client: AsyncClient, auth: dict, n: int) -> list[int]:
    return [await _ticket(client, auth, f"Needed {i}") for i in range(n)]


async def test_a_loop_is_refused_with_its_path(client: AsyncClient, lead, lead_auth):
    t = await _ticket(client, lead_auth, "Needs")
    a = await _ticket(client, lead_auth, "Needed")
    assert (await _patch(client, lead_auth, a, [t])).status_code == 200

    r = await _patch(client, lead_auth, t, [f"UL-{a}"])
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "dependency_cycle"
    assert body["path"] == [f"UL-{t}", f"UL-{a}", f"UL-{t}"]
    assert f"UL-{t} → UL-{a} → UL-{t}" in body["detail"]
    assert await _links() == [(a, t)]
    assert await _events(t) == []


async def test_a_longer_loop_names_every_ticket(client: AsyncClient, lead, lead_auth):
    a, b, c = await _many(client, lead_auth, 3)
    assert (await _patch(client, lead_auth, a, [b])).status_code == 200
    assert (await _patch(client, lead_auth, b, [c])).status_code == 200
    r = await _patch(client, lead_auth, c, [a])
    assert r.status_code == 422 and r.json()["code"] == "dependency_cycle", r.text
    assert r.json()["path"] == [f"UL-{c}", f"UL-{a}", f"UL-{b}", f"UL-{c}"]


async def test_the_cap_is_thirty_distinct_tickets(client: AsyncClient, lead, lead_auth):
    t = await _ticket(client, lead_auth, "Needs many")
    # 31 distinct refs of tickets that do not exist: the cap comes before the lookup.
    r = await _patch(client, lead_auth, t, [f"UL-{900 + i}" for i in range(31)])
    assert r.status_code == 422 and r.json()["code"] == "too_many_dependencies", r.text
    # Over the schema's hard cap.
    r = await _patch(client, lead_auth, t, [1] * 201)
    assert r.status_code == 422 and r.json()["code"] == "too_many_dependencies", r.text
    # Duplicates merge before the cap.
    needed = await _many(client, lead_auth, 30)
    r = await _patch(client, lead_auth, t, [*needed, *needed])
    assert r.status_code == 200, r.text
    assert len(await _links(t)) == 30


async def test_the_order_of_checks(client: AsyncClient, lead, lead_auth, member, member_auth):
    t = await _ticket(client, lead_auth, "Needs")
    # A member sending too many is refused for the right first.
    r = await _patch(client, member_auth, t, [f"UL-{900 + i}" for i in range(31)])
    assert r.status_code == 403, r.text
    # A malformed key is 422 even for a member: parsing comes first.
    r = await _patch(client, member_auth, t, ["nope"])
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text
    # Self before the cap.
    r = await _patch(client, lead_auth, t, [t, *[900 + i for i in range(30)]])
    assert r.status_code == 422 and r.json()["code"] == "dependency_self", r.text
    assert await _links() == []


@pytest.mark.parametrize(
    "extra",
    [
        {"phase_id": 999_999},
        {"labels": ["x" * 200]},
        {"tz_refs": ["TZ-NOPE-01"]},
    ],
)
async def test_a_members_dependency_refusal_comes_before_other_fields_checks(
    client: AsyncClient, lead_auth, member_auth, extra
):
    """WR-02: on update, as on create, the dependency right runs right after the assignment rule,
    before the label, phase and ТЗ checks, so a plain member's changed list is 403 whatever else
    the patch says."""
    need = await _ticket(client, lead_auth, "Needed")
    t = await _ticket(client, lead_auth, "Needs")
    r = await _patch(client, member_auth, t, [f"UL-{need}"], **extra)
    assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    assert await _links() == []
    # The same fields with an unchanged list are the field's own error, never the right.
    r = await _patch(client, member_auth, t, [], **extra)
    assert r.status_code in (400, 422) and r.json()["code"] != "forbidden", r.text


async def test_create_with_dependencies(client: AsyncClient, lead, lead_auth, member, member_auth):
    a = await _ticket(client, lead_auth, "Needed")
    mark = await _watermark()

    r = await client.post(
        f"{BASE}/tickets",
        json={"title": "Member", "area": "BACKEND", "depends_on": [f"UL-{a}"]},
        headers=member_auth,
    )
    assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    assert await _watermark() == mark  # refused before an id is taken

    r = await client.post(
        f"{BASE}/tickets",
        json={"title": "Lead", "area": "BACKEND", "depends_on": ["UL-999"]},
        headers=lead_auth,
    )
    assert r.status_code == 422 and r.json()["code"] == "unknown_ticket_keys", r.text
    assert r.json()["keys"] == ["UL-999"]
    assert await _watermark() == mark

    t = await _ticket(client, lead_auth, "Lead", depends_on=[f"UL-{a}"])
    assert await _links(t) == [(t, a)]
    async with SessionLocal() as db:
        kinds = (
            (
                await db.execute(
                    select(ActivityEvent.kind)
                    .where(ActivityEvent.ticket_id == t)
                    .order_by(ActivityEvent.id)
                )
            )
            .scalars()
            .all()
        )
    assert kinds == ["CREATE", "DEPENDENCY_CHANGE"]
    assert (await _events(t))[0].payload_json == {"added": [f"UL-{a}"], "removed": []}

    # A member's create with an empty list is an ordinary create.
    m = await _ticket(client, member_auth, "Member", depends_on=[])
    assert await _links(m) == []
    assert await _events(m) == []


async def test_bulk_is_all_or_nothing(client: AsyncClient, lead, lead_auth, member, member_auth):
    a = await _ticket(client, lead_auth, "A")
    b = await _ticket(client, lead_auth, "B")

    r = await client.patch(
        f"{BASE}/tickets/bulk",
        json={"items": [{"id": a, "depends_on": [b]}, {"id": b, "depends_on": [a]}]},
        headers=lead_auth,
    )
    assert r.status_code == 422 and r.json()["code"] == "dependency_cycle", r.text
    assert await _links() == []

    r = await client.patch(
        f"{BASE}/tickets/bulk",
        json={"items": [{"id": a, "title": "Renamed"}, {"id": b, "depends_on": [a]}]},
        headers=member_auth,
    )
    assert r.status_code == 403, r.text
    assert await _links() == []
    async with SessionLocal() as db:
        assert (await db.get(Ticket, a)).title == "A"

    r = await client.patch(
        f"{BASE}/tickets/bulk",
        json={"items": [{"id": a, "depends_on": [b]}]},
        headers=lead_auth,
    )
    assert r.status_code == 200, r.text
    assert await _links() == [(a, b)]


async def test_the_single_link_helpers(client: AsyncClient, lead, lead_auth, member):
    t = await _ticket(client, lead_auth, "Needs")
    a = await _ticket(client, lead_auth, "Needed")
    b = await _ticket(client, lead_auth, "Not linked")

    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        ticket = await db.get(Ticket, t)
        await ticket_service.add_dependency(
            db, actor=actor, ticket=ticket, depends_on_ref=f"UL-{a}"
        )
        await db.commit()
    assert await _links(t) == [(t, a)]
    assert len(await _events(t)) == 1

    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        ticket = await db.get(Ticket, t)
        await ticket_service.add_dependency(db, actor=actor, ticket=ticket, depends_on_ref=a)
        await db.commit()
    assert len(await _events(t)) == 1  # already linked: nothing written

    async with SessionLocal() as db:
        plain = await db.get(User, member.id)
        ticket = await db.get(Ticket, t)
        # Not linked: an equal set, never refused.
        await ticket_service.remove_dependency(
            db, actor=plain, ticket=ticket, depends_on_ref=f"UL-{b}"
        )
        with pytest.raises(ForbiddenError):
            await ticket_service.remove_dependency(
                db, actor=plain, ticket=ticket, depends_on_ref=f"UL-{a}"
            )
        with pytest.raises(UnprocessableError) as exc:
            await ticket_service.add_dependency(db, actor=plain, ticket=ticket, depends_on_ref="x")
        assert exc.value.code == "invalid_ticket_key"
        await db.rollback()
    assert await _links(t) == [(t, a)]
    assert len(await _events(t)) == 1

    # SYSTEM may change links; the event records no actor.
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, t)
        await ticket_service.remove_dependency(db, actor=SYSTEM, ticket=ticket, depends_on_ref=a)
        with pytest.raises(UnprocessableError) as exc:
            await ticket_service.add_dependency(db, actor=SYSTEM, ticket=ticket, depends_on_ref=t)
        assert exc.value.code == "dependency_self"
        await db.commit()
    assert await _links(t) == []
    events = await _events(t)
    assert len(events) == 2
    assert events[1].payload_json == {"added": [], "removed": [f"UL-{a}"]}
    assert events[1].actor_id is None


# ── 09-02 Task 2: the single-link REST pair (D-07, D-19) ─────────────────────


def _dep_url(ticket_id: int, dep: object) -> str:
    return f"{BASE}/tickets/UL-{ticket_id}/dependencies/{dep}"


async def test_put_and_delete_one_link(client: AsyncClient, lead, lead_auth):
    needed = await _ticket(client, lead_auth, "Needed")
    t = await _ticket(client, lead_auth, "Needs it")

    r = await client.put(_dep_url(t, f"UL-{needed}"), headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [n["key"] for n in body["needs"]] == [f"UL-{needed}"]
    assert body["needs"][0]["title"] == "Needed"
    assert body["blocks"] == []
    assert body["ready"] is False and body["blocked_by"] == [f"UL-{needed}"]
    assert await _links(t) == [(t, needed)]
    events = await _events(t)
    assert len(events) == 1
    assert events[0].payload_json == {"added": [f"UL-{needed}"], "removed": []}

    # Again: the same answer, no new event.
    r = await client.put(_dep_url(t, needed), headers=lead_auth)
    assert r.status_code == 200, r.text
    assert [n["key"] for n in r.json()["needs"]] == [f"UL-{needed}"]
    assert len(await _events(t)) == 1

    r = await client.delete(_dep_url(t, f"UL-{needed}"), headers=lead_auth)
    assert r.status_code == 204, r.text
    assert await _links(t) == []
    events = await _events(t)
    assert len(events) == 2
    assert events[1].payload_json == {"added": [], "removed": [f"UL-{needed}"]}

    # A missing link: 204, no event.
    r = await client.delete(_dep_url(t, f"UL-{needed}"), headers=lead_auth)
    assert r.status_code == 204, r.text
    assert len(await _events(t)) == 2


async def test_adding_from_the_blocks_side_writes_on_the_other_ticket(
    client: AsyncClient, lead_auth, sub_lead, sub_lead_auth
):
    page = await _ticket(client, lead_auth, "The page's ticket")
    other = await _ticket(client, lead_auth, "Will need it")
    # From the page of `page`, "other needs this one" is a write on `other`.
    r = await client.put(_dep_url(other, f"UL-{page}"), headers=sub_lead_auth)
    assert r.status_code == 200, r.text
    assert await _links(other) == [(other, page)]
    assert await _events(page) == []
    events = await _events(other)
    assert len(events) == 1 and events[0].actor_id == sub_lead.id

    # The page's ticket now lists it under blocks.
    r = await client.get(f"{BASE}/tickets/UL-{page}", headers=sub_lead_auth)
    assert [b["key"] for b in r.json()["dependencies"]["blocks"]] == [f"UL-{other}"]


async def test_a_member_may_only_send_no_ops(client: AsyncClient, lead_auth, member_auth):
    a = await _ticket(client, lead_auth, "A")
    b = await _ticket(client, lead_auth, "B")
    t = await _ticket(client, lead_auth, "T")
    r = await client.put(_dep_url(t, a), headers=lead_auth)
    assert r.status_code == 200, r.text

    r = await client.put(_dep_url(t, b), headers=member_auth)
    assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    r = await client.delete(_dep_url(t, a), headers=member_auth)
    assert r.status_code == 403 and r.json()["code"] == "forbidden", r.text
    assert await _links(t) == [(t, a)]
    assert len(await _events(t)) == 1

    # An existing link and a missing removal are no-ops: never refused.
    r = await client.put(_dep_url(t, a), headers=member_auth)
    assert r.status_code == 200, r.text
    assert [n["key"] for n in r.json()["needs"]] == [f"UL-{a}"]
    r = await client.delete(_dep_url(t, b), headers=member_auth)
    assert r.status_code == 204, r.text
    assert len(await _events(t)) == 1


async def test_the_pair_refuses_with_the_usual_codes(client: AsyncClient, lead_auth):
    a = await _ticket(client, lead_auth, "A")
    t = await _ticket(client, lead_auth, "T")

    r = await client.put(_dep_url(t, "abc"), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text
    r = await client.delete(_dep_url(t, "abc"), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text
    # `tree` is not a ticket key.
    r = await client.put(_dep_url(t, "tree"), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "invalid_ticket_key", r.text

    r = await client.put(f"{BASE}/tickets/UL-999/dependencies/UL-{a}", headers=lead_auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found", r.text
    r = await client.delete(f"{BASE}/tickets/UL-999/dependencies/UL-{a}", headers=lead_auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found", r.text

    r = await client.put(_dep_url(t, "UL-999"), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "unknown_ticket_keys", r.text
    assert r.json()["keys"] == ["UL-999"]

    r = await client.put(_dep_url(t, f"UL-{t}"), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "dependency_self", r.text

    r = await client.put(_dep_url(t, a), headers=lead_auth)
    assert r.status_code == 200, r.text
    r = await client.put(_dep_url(a, t), headers=lead_auth)
    assert r.status_code == 422 and r.json()["code"] == "dependency_cycle", r.text
    assert r.json()["path"] == [f"UL-{a}", f"UL-{t}", f"UL-{a}"]
    assert await _links() == [(t, a)]
