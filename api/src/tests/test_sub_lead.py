"""Phase 8: the sub-lead flag (`users.can_assign`) and the ticket assignment rule (ROLE-SUB-01..04).

A plain member may add or remove only themselves as an assignee (D-01); a lead, a member with
`can_assign` (a sub-lead) and `SYSTEM` may change anyone's assignment (D-03). The one check lives
in `ticket_service` (`authz.ensure_assignment_allowed`), so REST and MCP share it.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.core.errors import ForbiddenError
from src.models import ActivityEvent, Notification, Ticket, User
from src.services.authz import (
    ASSIGN_OTHERS_DETAIL,
    SYSTEM,
    can_assign_others,
    ensure_assignment_allowed,
)

from .test_cli import _cli, _row, _run


async def _create(client: AsyncClient, auth: dict, assignees: list[int] | None = None) -> dict:
    body = {"title": "Sub-lead rule", "area": "BACKEND", "assignees": assignees or []}
    r = await client.post("/api/v1/tickets", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _patch(client: AsyncClient, auth: dict, tid: int, body: dict):
    return await client.patch(f"/api/v1/tickets/{tid}", json=body, headers=auth)


async def _assignees(client: AsyncClient, auth: dict, tid: int) -> list[int]:
    r = await client.get(f"/api/v1/tickets/{tid}", headers=auth)
    assert r.status_code == 200, r.text
    return sorted(r.json()["assignees"])


async def _counts(tid: int) -> tuple[int, int]:
    async with SessionLocal() as db:
        changes = await db.scalar(
            select(func.count())
            .select_from(ActivityEvent)
            .where(ActivityEvent.ticket_id == tid, ActivityEvent.kind == "ASSIGNEE_CHANGE")
        )
        notes = await db.scalar(select(func.count()).select_from(Notification))
        return int(changes or 0), int(notes or 0)


def _forbidden(r) -> None:
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert r.json()["detail"] == ASSIGN_OTHERS_DETAIL


async def test_tracer_a_member_cannot_reassign_others_but_a_sub_lead_can(
    client: AsyncClient, lead_auth, member: User, member_auth, sub_lead_auth, mk_user
):
    other = await mk_user("other", "Other")
    t = await _create(client, lead_auth)
    tid = t["id"]

    # A plain member assigning someone else: 403, nothing written.
    before = await _counts(tid)
    _forbidden(await _patch(client, member_auth, tid, {"assignees": [other.id]}))
    assert await _assignees(client, lead_auth, tid) == []
    assert await _counts(tid) == before
    assert before[0] == 0  # no ASSIGNEE_CHANGE event

    # Assigning themselves is fine.
    r = await _patch(client, member_auth, tid, {"assignees": [member.id]})
    assert r.status_code == 200, r.text

    # A sub-lead may assign anyone.
    r = await _patch(client, sub_lead_auth, tid, {"assignees": [other.id, member.id]})
    assert r.status_code == 200, r.text
    assert await _assignees(client, lead_auth, tid) == sorted([other.id, member.id])

    # The member drops only themselves while another person stays: allowed.
    r = await _patch(client, member_auth, tid, {"assignees": [other.id]})
    assert r.status_code == 200, r.text
    assert await _assignees(client, lead_auth, tid) == [other.id]

    # The member adds themselves back next to another person: allowed.
    r = await _patch(client, member_auth, tid, {"assignees": [member.id, other.id]})
    assert r.status_code == 200, r.text
    # The same set reordered or duplicated: allowed (sets are compared).
    r = await _patch(client, member_auth, tid, {"assignees": [other.id, member.id, other.id]})
    assert r.status_code == 200, r.text
    # Another field on a ticket with other assignees: allowed.
    r = await _patch(client, member_auth, tid, {"title": "Edited by the member"})
    assert r.status_code == 200, r.text
    r = await _patch(client, member_auth, tid, {"assignees": [other.id]})
    assert r.status_code == 200, r.text

    # Replacing the other person with themselves drops `other`: 403, nothing written.
    before = await _counts(tid)
    _forbidden(await _patch(client, member_auth, tid, {"assignees": [member.id]}))
    assert await _assignees(client, lead_auth, tid) == [other.id]
    assert await _counts(tid) == before
    # Clearing the list drops `other` too.
    _forbidden(await _patch(client, member_auth, tid, {"assignees": []}))
    assert await _assignees(client, lead_auth, tid) == [other.id]


def _user(uid: int, *, role: str = "member", active: bool = True, flag: bool = False) -> User:
    return User(
        id=uid,
        username=f"u{uid}",
        name=f"U{uid}",
        password_hash="x",
        role=role,
        is_active=active,
        can_assign=flag,
    )


def test_can_assign_others_cases():
    assert can_assign_others(SYSTEM) is True
    assert can_assign_others(_user(1, role="lead")) is True
    assert can_assign_others(_user(2)) is False
    assert can_assign_others(_user(3, flag=True)) is True
    # A deactivated user is refused even with the flag or the lead role (Pitfall 4).
    assert can_assign_others(_user(4, active=False, flag=True)) is False
    assert can_assign_others(_user(5, role="lead", active=False)) is False


@pytest.mark.parametrize(
    ("before", "after"),
    [({2}, [2, 2]), (set(), [1]), ({1, 2}, [2]), ({1, 2}, [2, 1]), (set(), [])],
)
def test_ensure_assignment_allowed_compares_sets(before, after):
    ensure_assignment_allowed(_user(1), before, after)


@pytest.mark.parametrize(("before", "after"), [({2}, [1]), (set(), [2]), ({2}, [])])
def test_ensure_assignment_allowed_refuses_others(before, after):
    with pytest.raises(ForbiddenError) as e:
        ensure_assignment_allowed(_user(1), before, after)
    assert e.value.code == "forbidden"
    assert e.value.detail == ASSIGN_OTHERS_DETAIL
    # A sub-lead, a lead and SYSTEM pass the same change.
    ensure_assignment_allowed(_user(1, flag=True), before, after)
    ensure_assignment_allowed(_user(1, role="lead"), before, after)
    ensure_assignment_allowed(SYSTEM, before, after)


# ── Create (Task 2): the rule covers creation too ────────────────────────────────────────────


async def _ticket_count() -> int:
    async with SessionLocal() as db:
        return int(await db.scalar(select(func.count()).select_from(Ticket)) or 0)


async def test_a_member_cannot_create_a_ticket_for_someone_else(
    client: AsyncClient, lead_auth, member_auth, mk_user
):
    other = await mk_user("other", "Other")
    last = await _create(client, lead_auth)
    count = await _ticket_count()

    body = {"title": "For someone else", "area": "BACKEND", "assignees": [other.id]}
    _forbidden(await client.post("/api/v1/tickets", json=body, headers=member_auth))
    assert await _ticket_count() == count

    # The refused create took no id: the lead's next ticket gets the very next one.
    nxt = await _create(client, lead_auth)
    assert nxt["id"] == last["id"] + 1


async def test_a_member_may_create_for_themselves_or_nobody(
    client: AsyncClient, member: User, member_auth
):
    t = await _create(client, member_auth, [member.id])
    assert t["assignees"] == [member.id]
    t = await _create(client, member_auth, [])
    assert t["assignees"] == []


async def test_a_sub_lead_and_a_lead_may_create_for_anyone(
    client: AsyncClient, lead_auth, sub_lead_auth, mk_user
):
    other = await mk_user("other", "Other")
    for auth in (sub_lead_auth, lead_auth):
        t = await _create(client, auth, [other.id])
        assert t["assignees"] == [other.id]


def test_the_dev_seed_creates_the_demo_admin_as_the_lead(tmp_path: Path):
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    r = _cli(tmp_path, "seed")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _row(tmp_path, "admin")[2] == "lead"
    assert _row(tmp_path, "claude")[2] == "member"
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        assert conn.execute("SELECT count(*) FROM tickets").fetchone() == (5,)
