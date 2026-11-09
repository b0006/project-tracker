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
