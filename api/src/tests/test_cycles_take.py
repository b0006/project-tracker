"""Taking an unassigned ticket of the week (CYC-03; D-20, D-21) over REST and MCP, plus the
file-DB race: of two members taking the same ticket at once, exactly one wins.

Time is pinned in every test (ADR 0013); REST tests log in inside the travel block.
"""

from __future__ import annotations

import asyncio
import re

import pytest
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.core.errors import ConflictError
from src.core.security import hash_password
from src.models import ActivityEvent, Ticket, TicketAssignee, User, Watcher
from src.services import cycle_service, ticket_service

from .test_cycles import THURSDAY_W46, _seed, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _events(ticket_id: int, kind: str) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(ActivityEvent)
                .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == kind)
            )
        ).scalar_one()


async def _watchers(ticket_id: int) -> set[int]:
    async with SessionLocal() as db:
        return set(
            (await db.execute(select(Watcher.user_id).where(Watcher.ticket_id == ticket_id)))
            .scalars()
            .all()
        )


async def test_member_takes_an_unassigned_ticket_by_key(client, login, lead, alice, bob):
    (free,) = await _seed(lead, [("Free", "TODO", [])], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        r = await client.post(f"/api/v1/tickets/UL-{free}/take", headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["key"] == f"UL-{free}"
        assert body["assignees"] == [alice.id]
        assert body["status"] == "TODO"  # the status is left alone
        assert alice.id in await _watchers(free)
        assert await _events(free, "ASSIGNEE_CHANGE") == 1
        assert await _events(free, "STATUS_CHANGE") == 0

        # A re-take by the owner is a no-op success: 200 and no new event.
        again = await client.post(f"/api/v1/tickets/{free}/take", headers=auth)
        assert again.status_code == 200, again.text
        assert again.json()["assignees"] == [alice.id]
        assert await _events(free, "ASSIGNEE_CHANGE") == 1

        # Anyone else gets 409 already_taken, and nothing changes.
        bob_auth = await login(client, bob.username)
        taken = await client.post(f"/api/v1/tickets/UL-{free}/take", headers=bob_auth)
        assert taken.status_code == 409, taken.text
        assert taken.json()["code"] == "already_taken"
    async with SessionLocal() as db:
        owners = (
            (
                await db.execute(
                    select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == free)
                )
            )
            .scalars()
            .all()
        )
    assert owners == [alice.id]


async def test_take_refuses_closed_missing_and_malformed_tickets(client, login, lead, alice):
    (done,) = await _seed(lead, [("Shipped", "DONE", [])], THURSDAY_W46)
    with _travel(THURSDAY_W46):
        auth = await login(client, alice.username)
        closed = await client.post(f"/api/v1/tickets/UL-{done}/take", headers=auth)
        missing = await client.post("/api/v1/tickets/UL-99999/take", headers=auth)
        bad = await client.post("/api/v1/tickets/abc/take", headers=auth)
    assert (closed.status_code, closed.json()["code"]) == (409, "ticket_closed")
    assert (missing.status_code, missing.json()["code"]) == (404, "not_found")
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_ticket_key")
    assert await _events(done, "ASSIGNEE_CHANGE") == 0


async def test_unassigned_lists_only_open_ownerless_tickets_of_the_week(client, login, lead, alice):
    free, owned, done, blocked = await _seed(
        lead,
        [
            ("Free", "TODO", []),
            ("Owned", "TODO", [alice.id]),
            ("Done", "DONE", []),
            ("Blocked", "BLOCKED", []),
        ],
        THURSDAY_W46,
    )
    with _travel(THURSDAY_W46):
        async with SessionLocal() as db:  # a ticket outside every cycle never shows
            await ticket_service.create_ticket(
                db,
                actor=lead,
                title="Outside",
                body_md="",
                area="QA",
                status="TODO",
                priority="MEDIUM",
                type="TASK",
                assignees=[],
                labels=[],
                due_date=None,
            )
            await db.commit()
        auth = await login(client, alice.username)
        r = await client.get("/api/v1/cycles/current/unassigned", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["cycle"]["key"] == "2026-W46"
        assert [t["key"] for t in r.json()["items"]] == [f"UL-{free}", f"UL-{blocked}"]

        assert (await client.post(f"/api/v1/tickets/UL-{free}/take", headers=auth)).is_success
        after = await client.get("/api/v1/cycles/current/unassigned", headers=auth)
    assert [t["key"] for t in after.json()["items"]] == [f"UL-{blocked}"]
    assert owned and done  # seeded only to prove they are excluded


async def test_mcp_take_ticket_by_key_or_number(as_user, lead, alice, bob):
    first, second = await _seed(lead, [("One", "TODO", []), ("Two", "TODO", [])], THURSDAY_W46)
    as_user(alice)
    with _travel(THURSDAY_W46):
        a = await m.take_ticket(f"UL-{first}")
        b = await m.take_ticket(second)
        again = await m.take_ticket(f"ul-{first}")
        status = await m.cycle_status()
        as_user(bob)
        with pytest.raises(m.ToolError, match=re.escape("(code: already_taken)")):
            await m.take_ticket(first)
        with pytest.raises(m.ToolError, match=re.escape("(code: invalid_ticket_key)")):
            await m.take_ticket("abc")
    assert next(iter(a)) == "key" and a["key"] == f"UL-{first}"
    assert a["assignees"] == b["assignees"] == again["assignees"] == ["alice"]
    assert a["status"] == b["status"] == "TODO"
    assert await _events(first, "ASSIGNEE_CHANGE") == 1
    assert status["unassigned"] == []


async def test_two_members_racing_for_one_ticket_leave_one_winner(file_db):
    first, second = file_db
    async with first() as db:
        lead = User(username="lead", name="Lead", password_hash=hash_password("x"), role="lead")
        ann = User(username="ann", name="Ann", password_hash=hash_password("x"))
        ben = User(username="ben", name="Ben", password_hash=hash_password("x"))
        db.add_all([lead, ann, ben])
        await db.flush()
        t = await ticket_service.create_ticket(
            db,
            actor=lead,
            title="Contested",
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[],
            labels=[],
            due_date=None,
        )
        await db.commit()
        ticket_id = t.id

    async def _take(maker, user: User) -> str:
        async with maker() as db:
            try:
                await cycle_service.take_ticket(db, actor=user, ref=ticket_id, now=THURSDAY_W46)
                await db.commit()
                return "ok"
            except ConflictError as e:
                await db.rollback()
                return e.code

    results = await asyncio.gather(_take(first, ann), _take(second, ben))
    assert sorted(results) == ["already_taken", "ok"]
    async with first() as db:
        owners = (
            (
                await db.execute(
                    select(TicketAssignee.user_id).where(TicketAssignee.ticket_id == ticket_id)
                )
            )
            .scalars()
            .all()
        )
        ticket = await db.get(Ticket, ticket_id)
        assert ticket is not None and ticket.status == "TODO"
    winner = ann.id if results[0] == "ok" else ben.id
    assert owners == [winner]
