"""Phase 8: the sub-lead flag (`users.can_assign`) and the ticket assignment rule (ROLE-SUB-01..04).

A plain member may add or remove only themselves as an assignee (D-01); a lead, a member with
`can_assign` (a sub-lead) and `SYSTEM` may change anyone's assignment (D-03). The one check lives
in `ticket_service` (`authz.ensure_assignment_allowed`), so REST and MCP share it.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src import mcp_server as m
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


def test_can_assign_others_uses_the_one_lead_rule(monkeypatch):
    """IN-04: the lead half of the rule is `authz.is_lead` itself, so a change to who counts as a
    lead can never leave the assignment rule behind."""
    monkeypatch.setattr("src.services.authz.is_lead", lambda user: user.id == 2)
    assert can_assign_others(_user(2)) is True
    assert can_assign_others(_user(1, role="lead")) is False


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


def test_the_dev_seed_creates_the_demo_admin_as_a_sub_lead_not_a_lead(tmp_path: Path):
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    r = _cli(tmp_path, "seed")
    assert r.returncode == 0, r.stdout + r.stderr
    # T-08-A7: the known-password demo account never holds lead rights.
    assert _row(tmp_path, "admin")[2] == "member"
    assert _row(tmp_path, "claude")[2] == "member"
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        flags = dict(
            conn.execute("SELECT username, can_assign FROM users WHERE is_system = 0").fetchall()
        )
        assert flags == {"admin": 1, "claude": 0, "qa": 0}


def test_the_dev_seed_still_runs_when_an_old_admin_is_a_plain_member(tmp_path: Path):
    """IN-02: on a dev DB from before Phase 8 the demo `admin` is a plain member. The seed keeps
    the account as it is and the assignment rule as it is: it creates the demo tickets with only
    the assignees that member may set (itself), and says so."""
    r = _run(tmp_path, "-m", "alembic", "upgrade", "head")
    assert r.returncode == 0, r.stdout + r.stderr
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        conn.execute(
            "INSERT INTO users (username, name, password_hash, is_active, role, created_at, updated_at) "
            "VALUES ('admin', 'Admin', 'x', 1, 'member', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
        )
    r = _cli(tmp_path, "seed")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "may not assign other people" in r.stdout
    with sqlite3.connect(tmp_path / "cli.db") as conn:
        assert conn.execute("SELECT count(*) FROM tickets").fetchone() == (5,)
        admin_id, can_assign, role = conn.execute(
            "SELECT id, can_assign, role FROM users WHERE username = 'admin'"
        ).fetchone()
        assert (can_assign, role) == (0, "member")
        others = conn.execute(
            "SELECT count(*) FROM ticket_assignees WHERE user_id != ?", (admin_id,)
        ).fetchone()
        assert others == (0,)
        assert conn.execute("SELECT count(*) FROM tickets").fetchone() == (5,)


# ── 08-02: the lead sets the flag over REST (D-06, D-06a, D-07, D-10, D-11, D-12) ──────────────


async def _flag(uid: int) -> bool:
    async with SessionLocal() as db:
        row = await db.get(User, uid)
        assert row is not None
        return bool(row.can_assign)


async def _set_flag(client: AsyncClient, auth: dict, uid: int, value):
    return await client.patch(f"/api/v1/users/{uid}", json={"can_assign": value}, headers=auth)


async def test_tracer_the_lead_makes_a_sub_lead_who_may_then_assign_others(
    client: AsyncClient, lead_auth, member: User, member_auth, mk_user
):
    other = await mk_user("other", "Other")
    tid = (await _create(client, lead_auth))["id"]

    # A plain member cannot assign someone else.
    _forbidden(await _patch(client, member_auth, tid, {"assignees": [other.id]}))

    # The lead turns the flag on; the answer carries it.
    r = await _set_flag(client, lead_auth, member.id, True)
    assert r.status_code == 200, r.text
    assert r.json()["can_assign"] is True

    # The member's very next request sees it, with the same access token (read per request).
    r = await client.get("/api/v1/auth/me", headers=member_auth)
    assert r.status_code == 200, r.text
    assert r.json()["can_assign"] is True
    r = await _patch(client, member_auth, tid, {"assignees": [other.id]})
    assert r.status_code == 200, r.text
    assert await _assignees(client, lead_auth, tid) == [other.id]

    # The lead turns it off; the next change of someone else's assignment is refused again.
    r = await _set_flag(client, lead_auth, member.id, False)
    assert r.status_code == 200, r.text
    assert r.json()["can_assign"] is False
    _forbidden(await _patch(client, member_auth, tid, {"assignees": []}))
    assert await _assignees(client, lead_auth, tid) == [other.id]


async def test_a_member_cannot_make_themselves_a_sub_lead(
    client: AsyncClient, member: User, member_auth
):
    r = await _set_flag(client, member_auth, member.id, True)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _flag(member.id) is False


async def test_a_sub_lead_cannot_remove_their_own_flag_or_grant_it(
    client: AsyncClient, sub_lead: User, sub_lead_auth, member: User
):
    r = await _set_flag(client, sub_lead_auth, sub_lead.id, False)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    r = await _set_flag(client, sub_lead_auth, member.id, True)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"
    assert await _flag(sub_lead.id) is True
    assert await _flag(member.id) is False


async def test_can_assign_null_is_422(client: AsyncClient, lead_auth, sub_lead: User):
    r = await _set_flag(client, lead_auth, sub_lead.id, None)
    assert r.status_code == 422, r.text
    assert await _flag(sub_lead.id) is True


async def test_create_user_refuses_can_assign(client: AsyncClient, lead_auth):
    """IN-03: create does not take the flag (D-12), and says so with a 422 rather than
    creating a plain member in silence; nobody is created."""
    body = {"username": "newcomer", "name": "Newcomer", "can_assign": True}
    r = await client.post("/api/v1/users", json=body, headers=lead_auth)
    assert r.status_code == 422, r.text
    r = await client.get("/api/v1/users", headers=lead_auth)
    assert "newcomer" not in {u["username"] for u in r.json()}


async def test_create_user_refuses_unknown_keys(client: AsyncClient, lead_auth):
    body = {"username": "newcomer", "name": "Newcomer", "nickname": "nc"}
    r = await client.post("/api/v1/users", json=body, headers=lead_auth)
    assert r.status_code == 422, r.text
    # The known keys alone still create a plain member.
    body = {"username": "newcomer", "name": "Newcomer"}
    r = await client.post("/api/v1/users", json=body, headers=lead_auth)
    assert r.status_code == 201, r.text
    assert r.json()["user"]["can_assign"] is False
    assert await _flag(r.json()["user"]["id"]) is False


async def test_a_role_change_keeps_the_flag(client: AsyncClient, lead_auth, sub_lead: User):
    for role in ("lead", "member"):
        r = await client.patch(
            f"/api/v1/users/{sub_lead.id}/role", json={"role": role}, headers=lead_auth
        )
        assert r.status_code == 200, r.text
        assert r.json()["role"] == role
        assert r.json()["can_assign"] is True
    assert await _flag(sub_lead.id) is True


async def test_users_list_carries_can_assign(
    client: AsyncClient, member_auth, member: User, sub_lead: User, lead: User
):
    r = await client.get("/api/v1/users", headers=member_auth)
    assert r.status_code == 200, r.text
    by_id = {row["id"]: row for row in r.json()}
    assert all("can_assign" in row for row in r.json())
    assert by_id[sub_lead.id]["can_assign"] is True
    assert by_id[member.id]["can_assign"] is False
    assert by_id[lead.id]["can_assign"] is False


# ── 08-02: MCP whoami says who may assign others; the ticket tools follow the rule (D-07, D-10) ─


@pytest.fixture
def as_user(monkeypatch):
    """Act as the given user for MCP tool calls (like test_authz_matrix's fixture)."""

    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


@pytest.mark.parametrize(
    ("actor", "raw", "effective"),
    [("member", False, False), ("sub_lead", True, True), ("lead", False, True)],
)
async def test_whoami_says_who_may_assign_others(
    as_user, member: User, sub_lead: User, lead: User, actor, raw, effective
):
    # All three users exist, so the teammates list holds a lead, a sub-lead and a member.
    users = {"member": member, "sub_lead": sub_lead, "lead": lead}
    as_user(users[actor])
    r = await m.whoami()
    assert r["me"]["can_assign"] is raw
    assert r["me"]["can_assign_others"] is effective
    assert len(r["teammates"]) >= 3
    assert all(set(u) == {"id", "username", "name"} for u in r["teammates"])


async def test_mcp_update_ticket_refuses_a_member_reassigning_others(
    client: AsyncClient, lead_auth, member: User, as_user, mk_user
):
    other = await mk_user("other", "Other")
    tid = (await _create(client, lead_auth))["id"]
    as_user(member)
    with pytest.raises(Exception, match=re.escape("(code: forbidden)")):
        await m.update_ticket(ticket=tid, assignees=["other"])
    assert await _assignees(client, lead_auth, tid) == []
    # Adding only themselves is fine over MCP too.
    r = await m.update_ticket(ticket=tid, assignees=["me"])
    assert r["key"] == f"UL-{tid}"
    assert await _assignees(client, lead_auth, tid) == [member.id]
    assert other.id not in await _assignees(client, lead_auth, tid)
