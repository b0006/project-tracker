"""`GET /wip` (FLOW-01, FLOW-02; D-02, D-03, D-05): the review queue against its limit and who
holds more work than their limit allows.

Soft limits: the route only reads, and no WIP rule ever refuses a write. Tickets are created
through `ticket_service`, so events and watchers are real.
"""

from __future__ import annotations

from datetime import UTC, datetime

from src.core.config import settings
from src.core.cycle_calendar import bounds
from src.core.db import SessionLocal
from src.models import Cycle, Ticket, TicketAssignee, User
from src.services import cycle_service, ticket_service, user_service

from .conftest import _make_sub_lead


async def _ticket(actor, title: str, *, status: str, assignees: tuple = ()) -> int:
    async with SessionLocal() as db:
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority="MEDIUM",
            type="TASK",
            assignees=[u.id for u in assignees],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _wip(client, auth) -> dict:
    r = await client.get("/api/v1/wip", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _row(body: dict, user) -> dict:
    return next(p for p in body["people"] if p["user_id"] == user.id)


async def test_tracer_board_reads_the_review_queue_and_who_is_over(
    client, alice, member, member_auth, monkeypatch
):
    for i in range(2):
        await _ticket(alice, f"doing {i}", status="IN_PROGRESS", assignees=(alice,))
    for i in range(6):
        await _ticket(alice, f"review {i}", status="IN_REVIEW", assignees=(alice,))

    body = await _wip(client, member_auth)
    assert body["limits"] == {
        "person": 1,
        "blocked_extra": 1,
        "person_with_blocked": 2,
        "review": 5,
    }
    assert body["review"] == {"count": 6, "limit": 5, "full": True, "over": True}
    assert _row(body, alice) == {"user_id": alice.id, "count": 2, "limit": 1, "over": True}
    assert _row(body, member) == {"user_id": member.id, "count": 0, "limit": 1, "over": False}

    monkeypatch.setattr(settings, "WIP_REVIEW_LIMIT", 7)
    body = await _wip(client, member_auth)
    assert body["limits"]["review"] == 7
    assert body["review"] == {"count": 6, "limit": 7, "full": False, "over": False}


async def _set_user(user_id: int, **fields) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user_id)
        assert u is not None
        for name, value in fields.items():
            setattr(u, name, value)
        await db.commit()


async def test_a_two_assignee_ticket_counts_once_for_each(client, alice, bob, member_auth):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _ticket(alice, "pair", status="IN_PROGRESS", assignees=(alice, bob))
    body = await _wip(client, member_auth)
    assert _row(body, alice) == {"user_id": alice.id, "count": 1, "limit": 1, "over": False}
    assert _row(body, bob) == {"user_id": bob.id, "count": 1, "limit": 1, "over": False}


async def test_tickets_in_no_cycle_and_in_a_closed_cycle_count(client, alice, member_auth):
    loose = await _ticket(alice, "no cycle", status="IN_PROGRESS", assignees=(alice,))
    old = await _ticket(alice, "old week", status="IN_PROGRESS", assignees=(alice,))
    starts_at, ends_at = bounds(2026, 40, cycle_service._tz())
    async with SessionLocal() as db:
        closed = Cycle(
            iso_year=2026,
            iso_week=40,
            starts_at=starts_at,
            ends_at=ends_at,
            status="closed",
            closed_at=datetime(2026, 10, 5, tzinfo=UTC),
        )
        db.add(closed)
        await db.flush()
        # Fixture-only raw writes (IN_PROGRESS auto-adds to the active week): one ticket in no
        # cycle, one left pointing at a closed week.
        for ticket_id, cycle_id in ((loose, None), (old, closed.id)):
            t = await db.get(Ticket, ticket_id)
            assert t is not None
            t.cycle_id = cycle_id
        await db.commit()
    body = await _wip(client, member_auth)
    assert _row(body, alice) == {"user_id": alice.id, "count": 2, "limit": 1, "over": True}


async def test_only_in_progress_and_blocked_count_toward_a_person(client, alice, member_auth):
    for status in ("TODO", "DONE", "IN_REVIEW", "BACKLOG", "IDEA", "WONTFIX"):
        await _ticket(alice, status.lower(), status=status, assignees=(alice,))
    body = await _wip(client, member_auth)
    assert _row(body, alice) == {"user_id": alice.id, "count": 0, "limit": 1, "over": False}
    assert body["review"]["count"] == 1


async def test_two_blocked_tickets_are_within_the_blocked_limit(client, alice, member_auth):
    for i in range(2):
        await _ticket(alice, f"stuck {i}", status="BLOCKED", assignees=(alice,))
    body = await _wip(client, member_auth)
    assert _row(body, alice) == {"user_id": alice.id, "count": 2, "limit": 2, "over": False}
    await _ticket(alice, "one more", status="IN_PROGRESS", assignees=(alice,))
    body = await _wip(client, member_auth)
    assert _row(body, alice) == {"user_id": alice.id, "count": 3, "limit": 2, "over": True}


async def test_system_and_deactivated_users_are_absent_but_their_reviews_count(
    client, alice, bob, member, member_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    async with SessionLocal() as db:
        system = await user_service.github_system_user(db)
        await db.commit()
    for who in (system, bob):
        for title, status in (
            (f"wip {who.username}", "IN_PROGRESS"),
            (f"review {who.username}", "IN_REVIEW"),
        ):
            tid = await _ticket(alice, title, status=status)
            # A raw row: no writer may assign the system account (D-18; `ticket_service` refuses
            # it), so this plants the legacy state the read side must still survive.
            async with SessionLocal() as db:
                db.add(TicketAssignee(ticket_id=tid, user_id=who.id, created_at=datetime.now(UTC)))
                await db.commit()
    await _set_user(bob.id, is_active=False)

    body = await _wip(client, member_auth)
    ids = [p["user_id"] for p in body["people"]]
    assert system.id not in ids
    assert bob.id not in ids
    assert set(ids) == {alice.id, member.id}
    assert body["review"]["count"] == 2


async def test_people_are_in_roster_order_never_by_load(client, mk_user, login):
    boris2 = await mk_user("boris2", "Boris")
    anna = await mk_user("anna", "anna")
    boris = await mk_user("Boris", "Boris")
    zed = await mk_user("zed", "Zed")
    for i in range(3):
        await _ticket(boris2, f"busy {i}", status="IN_PROGRESS", assignees=(boris2,))
    body = await _wip(client, await login(client, zed.username))
    assert [p["user_id"] for p in body["people"]] == [anna.id, boris.id, boris2.id, zed.id]


async def test_a_member_and_a_lead_read_the_same_body(client, alice, lead_auth, member_auth):
    await _ticket(alice, "doing", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(alice, "review", status="IN_REVIEW", assignees=(alice,))
    assert await _wip(client, member_auth) == await _wip(client, lead_auth)


async def test_signed_out_is_refused(client):
    r = await client.get("/api/v1/wip")
    assert r.status_code == 401
