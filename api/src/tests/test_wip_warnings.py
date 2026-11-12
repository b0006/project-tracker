"""WIP warnings on a write (FLOW-02; D-06, D-01, D-01c): taking, moving or assigning a ticket
over REST or MCP says when it put someone over their WIP limit or the review queue over its
limit, and the change always goes through.

Soft limits: every warned change answers 2xx and is committed (the tests re-read it). Tickets are
created through `ticket_service`, so events and watchers are real. Time is pinned for the take
tests (ADR 0013); REST tests log in inside the travel block.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import Ticket, TicketAssignee
from src.services import ticket_service

from .conftest import _make_sub_lead
from .test_cycles import THURSDAY_W46, _seed, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _committed(ticket_id: int) -> tuple[str, list[int]]:
    """The ticket's status and assignee ids as a fresh session reads them."""
    async with SessionLocal() as db:
        status = (
            await db.execute(select(Ticket.status).where(Ticket.id == ticket_id))
        ).scalar_one()
        ids = (
            (
                await db.execute(
                    select(TicketAssignee.user_id)
                    .where(TicketAssignee.ticket_id == ticket_id)
                    .order_by(TicketAssignee.user_id)
                )
            )
            .scalars()
            .all()
        )
        return status, list(ids)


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


async def _patch(client, auth, ticket_id: int, body: dict) -> dict:
    r = await client.patch(f"/api/v1/tickets/UL-{ticket_id}", json=body, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _reviews(actor, n: int) -> None:
    for i in range(n):
        await _ticket(actor, f"Review {i}", status="IN_REVIEW")


REVIEW_6_OF_5 = {"kind": "review", "user_id": None, "name": None, "count": 6, "limit": 5}


def _person(user, count: int, limit: int) -> dict:
    return {"kind": "person", "user_id": user.id, "name": user.name, "count": count, "limit": limit}


# ── Take (REST and MCP) ──


async def test_tracer_taking_a_second_ticket_warns_and_still_takes_it(
    client, login, as_user, lead, alice, bob
):
    # Each of alice and bob already holds one IN_PROGRESS ticket; a free ticket is already in
    # progress (someone started it and dropped it), so taking it is a second ticket in progress.
    _, _, free_a, free_b = await _seed(
        lead,
        [
            ("Alice's", "IN_PROGRESS", [alice.id]),
            ("Bob's", "IN_PROGRESS", [bob.id]),
            ("Free A", "IN_PROGRESS", []),
            ("Free B", "IN_PROGRESS", []),
        ],
        THURSDAY_W46,
    )
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.post(f"/api/v1/tickets/UL-{free_a}/take", headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["assignees"] == [alice.id]
        assert body["wip_warnings"] == [_person(alice, 2, 1)]

        as_user(bob)
        result = await m.take_ticket(f"UL-{free_b}")
    assert result["assignees"] == [bob.username]
    (w,) = result["wip_warnings"]
    assert {k: w[k] for k in ("kind", "user_id", "name", "count", "limit")} == _person(bob, 2, 1)
    assert w["message"] == (
        "WIP warning: you now have 2 tickets in progress (limit 1). "
        "Finish or move one before starting another."
    )
    assert await _committed(free_a) == ("IN_PROGRESS", [alice.id])
    assert await _committed(free_b) == ("IN_PROGRESS", [bob.id])


async def test_taking_a_todo_ticket_warns_only_when_already_over(
    client, login, as_user, lead, alice, bob
):
    """Taking is starting (RESEARCH A1): the actor's WIP is evaluated even when the taken ticket
    stays TODO, and the count is the real one, so only someone already over is warned."""
    _, _, _, free_a, free_b = await _seed(
        lead,
        [
            ("Alice 1", "IN_PROGRESS", [alice.id]),
            ("Alice 2", "IN_PROGRESS", [alice.id]),
            ("Bob 1", "IN_PROGRESS", [bob.id]),
            ("Free A", "TODO", []),
            ("Free B", "TODO", []),
        ],
        THURSDAY_W46,
    )
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.post(f"/api/v1/tickets/{free_a}/take", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["wip_warnings"] == [_person(alice, 2, 1)]

        as_user(bob)  # one IN_PROGRESS: at the limit, not over
        result = await m.take_ticket(free_b)
    assert result["wip_warnings"] == []
    assert await _committed(free_a) == ("TODO", [alice.id])
    assert await _committed(free_b) == ("TODO", [bob.id])


async def test_a_take_within_the_limit_answers_an_empty_list(client, login, lead, alice):
    (free,) = await _seed(lead, [("Free", "TODO", [])], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.post(f"/api/v1/tickets/UL-{free}/take", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["wip_warnings"] == []


# ── PATCH /tickets/{ref}: moves and assignments (Task 2) ──


async def test_moving_a_second_ticket_into_in_progress_warns_the_actor(client, alice, alice_auth):
    await _ticket(alice, "Started", status="IN_PROGRESS", assignees=(alice,))
    t = await _ticket(alice, "Next", status="TODO", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "IN_PROGRESS"})
    assert body["status"] == "IN_PROGRESS"
    assert body["wip_warnings"] == [_person(alice, 2, 1)]
    assert await _committed(t) == ("IN_PROGRESS", [alice.id])


async def test_moving_into_blocked_uses_the_blocked_extra(client, alice, alice_auth):
    await _ticket(alice, "One", status="IN_PROGRESS", assignees=(alice,))
    t = await _ticket(alice, "Two", status="IN_PROGRESS", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "BLOCKED"})
    assert body["wip_warnings"] == []  # 1 IN_PROGRESS + 1 BLOCKED is 2/2
    assert await _committed(t) == ("BLOCKED", [alice.id])


async def test_leaving_blocked_for_in_progress_loses_the_extra_and_warns(client, alice, alice_auth):
    await _ticket(alice, "One", status="IN_PROGRESS", assignees=(alice,))
    t = await _ticket(alice, "Two", status="BLOCKED", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "IN_PROGRESS"})
    assert body["wip_warnings"] == [_person(alice, 2, 1)]


async def test_blocking_a_ticket_never_re_warns_someone_already_over(client, alice, alice_auth):
    """IN_PROGRESS → BLOCKED keeps the count and can only add the blocked extra: it lightens the
    load, so a person who is still over is not told again (5.4 review IN-05)."""
    for i in range(2):
        await _ticket(alice, f"Doing {i}", status="IN_PROGRESS", assignees=(alice,))
    t = await _ticket(alice, "Third", status="IN_PROGRESS", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "BLOCKED"})
    assert body["wip_warnings"] == []  # 3 against 2 is still over, but no heavier than 3/1
    assert await _committed(t) == ("BLOCKED", [alice.id])


async def test_leaving_blocked_while_another_stays_blocked_does_not_re_warn(
    client, alice, alice_auth
):
    """BLOCKED → IN_PROGRESS warns only when it costs the blocked extra; with another ticket
    still BLOCKED the limit stays, the count stays, and nothing is said."""
    await _ticket(alice, "Doing", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(alice, "Stuck 1", status="BLOCKED", assignees=(alice,))
    t = await _ticket(alice, "Stuck 2", status="BLOCKED", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "IN_PROGRESS"})
    assert body["wip_warnings"] == []  # 3/2 before and after


async def test_dropping_a_co_assignee_does_not_warn_the_one_who_stays(
    client, alice, bob, alice_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _ticket(alice, "Alice's", status="IN_PROGRESS", assignees=(alice,))
    pair = await _ticket(alice, "Pair", status="IN_PROGRESS", assignees=(alice, bob))
    body = await _patch(client, alice_auth, pair, {"assignees": [alice.id]})
    assert body["wip_warnings"] == []  # alice is 2/1 but no heavier; bob got lighter


async def test_a_two_assignee_move_warns_both_in_roster_order_actor_first(
    client, alice, bob, carol_auth, bob_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _ticket(alice, "Alice's", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(bob, "Bob's", status="IN_PROGRESS", assignees=(bob,))
    first = await _ticket(alice, "Pair 1", status="TODO", assignees=(alice, bob))
    second = await _ticket(alice, "Pair 2", status="TODO", assignees=(alice, bob))

    by_carol = await _patch(client, carol_auth, first, {"status": "IN_PROGRESS"})
    assert by_carol["wip_warnings"] == [_person(alice, 2, 1), _person(bob, 2, 1)]

    by_bob = await _patch(client, bob_auth, second, {"status": "IN_PROGRESS"})
    assert by_bob["wip_warnings"] == [_person(bob, 3, 1), _person(alice, 3, 1)]
    assert await _committed(second) == ("IN_PROGRESS", sorted([alice.id, bob.id]))


async def test_adding_an_assignee_to_work_in_progress_warns_only_the_added_one(
    client, alice, bob, alice_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _ticket(bob, "Bob's", status="IN_PROGRESS", assignees=(bob,))
    started = await _ticket(alice, "Started", status="IN_PROGRESS", assignees=(alice,))
    todo = await _ticket(alice, "Later", status="TODO", assignees=(alice,))

    body = await _patch(client, alice_auth, started, {"assignees": [alice.id, bob.id]})
    assert body["wip_warnings"] == [_person(bob, 2, 1)]
    assert await _committed(started) == ("IN_PROGRESS", sorted([alice.id, bob.id]))

    later = await _patch(client, alice_auth, todo, {"assignees": [alice.id, bob.id]})
    assert later["wip_warnings"] == []


async def test_a_move_into_review_past_the_limit_warns_the_queue(client, alice, alice_auth):
    await _reviews(alice, 5)
    t = await _ticket(alice, "Done coding", status="IN_PROGRESS", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "IN_REVIEW"})
    assert body["wip_warnings"] == [REVIEW_6_OF_5]
    assert await _committed(t) == ("IN_REVIEW", [alice.id])

    # Already IN_REVIEW: a title edit changes nothing in the queue and says nothing.
    edited = await _patch(client, alice_auth, t, {"title": "Done coding, really"})
    assert edited["wip_warnings"] == []


async def test_a_full_review_queue_is_not_over_and_does_not_warn(client, alice, alice_auth):
    await _reviews(alice, 4)
    t = await _ticket(alice, "Done coding", status="IN_PROGRESS", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"status": "IN_REVIEW"})
    assert body["wip_warnings"] == []  # 5/5 is full, not over


async def test_a_person_warning_and_a_review_warning_across_two_calls(client, alice, alice_auth):
    await _reviews(alice, 5)
    await _ticket(alice, "Started", status="IN_PROGRESS", assignees=(alice,))
    a = await _ticket(alice, "A", status="TODO", assignees=(alice,))
    b = await _ticket(alice, "B", status="IN_PROGRESS", assignees=(alice,))
    assert (await _patch(client, alice_auth, a, {"status": "IN_PROGRESS"}))["wip_warnings"] == [
        _person(alice, 3, 1)
    ]
    assert (await _patch(client, alice_auth, b, {"status": "IN_REVIEW"}))["wip_warnings"] == [
        REVIEW_6_OF_5
    ]


async def test_an_over_limit_person_editing_only_the_title_is_not_warned(client, alice, alice_auth):
    await _ticket(alice, "One", status="IN_PROGRESS", assignees=(alice,))
    t = await _ticket(alice, "Two", status="IN_PROGRESS", assignees=(alice,))
    body = await _patch(client, alice_auth, t, {"title": "Two, renamed"})
    assert body["title"] == "Two, renamed"
    assert body["wip_warnings"] == []


async def test_warnings_follow_the_leads_limits_and_a_personal_override(
    client, lead, alice, alice_auth, lead_auth
):
    await _reviews(alice, 5)
    await _ticket(alice, "Started", status="IN_PROGRESS", assignees=(alice,))
    nxt = await _ticket(alice, "Next", status="TODO", assignees=(alice,))
    review = await _ticket(alice, "Review me", status="IN_PROGRESS")
    r = await client.patch(
        "/api/v1/team/settings",
        json={
            "revision": 1,
            "wip": {"review_limit": 7},
            "overrides": [{"user_id": alice.id, "person_limit": 2}],
        },
        headers=lead_auth,
    )
    assert r.status_code == 200, r.text

    assert (await _patch(client, alice_auth, review, {"status": "IN_REVIEW"}))[
        "wip_warnings"
    ] == []  # 6/7
    assert (await _patch(client, alice_auth, nxt, {"status": "IN_PROGRESS"}))[
        "wip_warnings"
    ] == []  # 2/2


async def test_bulk_patch_never_warns(client, alice, alice_auth):
    await _ticket(alice, "Started", status="IN_PROGRESS", assignees=(alice,))
    a = await _ticket(alice, "A", status="TODO", assignees=(alice,))
    b = await _ticket(alice, "B", status="TODO", assignees=(alice,))
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": a, "status": "IN_PROGRESS"}, {"id": b, "status": "IN_PROGRESS"}]},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"updated": 2, "not_found": []}
    assert (await _committed(a))[0] == (await _committed(b))[0] == "IN_PROGRESS"


async def test_mcp_update_ticket_warns_with_plain_lines(as_user, alice, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    await _ticket(alice, "Alice's", status="IN_PROGRESS", assignees=(alice,))
    await _ticket(bob, "Bob's", status="IN_PROGRESS", assignees=(bob,))
    await _reviews(alice, 5)
    pair = await _ticket(alice, "Pair", status="TODO", assignees=(alice, bob))
    solo = await _ticket(alice, "Solo", status="IN_PROGRESS")

    as_user(alice)
    moved = await m.update_ticket(f"UL-{pair}", status="IN_PROGRESS")
    assert [w["message"] for w in moved["wip_warnings"]] == [
        "WIP warning: you now have 2 tickets in progress (limit 1). "
        "Finish or move one before starting another.",
        "WIP warning: Bob now has 2 tickets in progress (limit 1).",
    ]
    assert [w["user_id"] for w in moved["wip_warnings"]] == [alice.id, bob.id]
    assert moved["status"] == "IN_PROGRESS"

    queued = await m.update_ticket(solo, status="IN_REVIEW")
    assert queued["wip_warnings"] == [
        {
            **REVIEW_6_OF_5,
            "message": "WIP warning: review queue is over its limit (6/5). Review first.",
        }
    ]

    renamed = await m.update_ticket(solo, title="Solo, renamed")
    assert renamed["wip_warnings"] == []
    assert await _committed(pair) == ("IN_PROGRESS", sorted([alice.id, bob.id]))
