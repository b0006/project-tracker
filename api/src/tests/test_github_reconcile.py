"""Resync (GH-06, D-22, D-24): `POST /github/resync` → `worker/runners.reconcile`.

Without `GITHUB_TOKEN` (the suite default) the resync recomputes each ticket from the stored
`ticket_git_links` snapshots (`mode: recompute_only`): a ticket that missed a move catches up,
credited to the driving PR's author and labelled `via: reconcile`; a protected ticket (BLOCKED,
WONTFIX, IDEA, DONE) is reported in `held` and left alone; running it again changes nothing.

Lead only, checked first in `github_service.reconcile_scope` (a member gets 403 even for a
missing ticket); a malformed key is 422, a missing ticket 404.

Links are seeded directly, like `test_github_development.py`.
"""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import ActivityEvent, Ticket, User
from src.services import ticket_service

from .test_github_development import _pr, _set, _ticket

URL = "/api/v1/github/resync"
BOB_GH = 2002


async def _status(ticket_id: int) -> str:
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        assert ticket is not None
        return ticket.status


async def _set_status(ticket_id: int, status: str, actor: User) -> None:
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        me = await db.get(User, actor.id)
        await ticket_service.update_ticket(db, actor=me, ticket=ticket, patch={"status": status})
        await db.commit()


async def _moves(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "STATUS_CHANGE")
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _resync(client: AsyncClient, auth: dict, body: dict[str, Any]) -> dict:
    r = await client.post(URL, json=body, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


async def _bobs_ready_pr(ticket_id: int, number: int = 7, **fields: Any) -> None:
    await _pr(ticket_id, number, author_login="bob-dev", author_github_id=BOB_GH, **fields)


async def test_a_missed_move_catches_up_from_stored_data_credited_to_the_pr_author(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User
):
    await _set(bob.id, github_login="bob-dev", github_user_id=BOB_GH)
    a = await _ticket(lead)
    await _bobs_ready_pr(a)  # an open ready PR is stored, but the ticket is still TODO
    assert await _status(a) == "TODO"

    body = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert body == {
        "mode": "recompute_only",
        "tickets_checked": 1,
        "tickets_moved": 1,
        "tickets_failed": 0,
        "incomplete": False,
        "moved": [{"key": f"UL-{a}", "from_status": "TODO", "to_status": "IN_REVIEW"}],
        "held": [],
    }
    assert await _status(a) == "IN_REVIEW"
    (move,) = await _moves(a)
    assert move.actor_id == bob.id  # the PR author, not the lead who pressed resync
    assert move.payload_json["source"] == "github"
    assert move.payload_json["via"] == "reconcile"
    assert (move.payload_json["from"], move.payload_json["to"]) == ("TODO", "IN_REVIEW")


async def test_resync_twice_gives_no_second_status_change(
    client: AsyncClient, lead: User, lead_auth: dict, bob: User
):
    await _set(bob.id, github_login="bob-dev", github_user_id=BOB_GH)
    a = await _ticket(lead)
    await _bobs_ready_pr(a)
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    again = await _resync(client, lead_auth, {"ticket": f"UL-{a}"})

    assert again["tickets_checked"] == 1
    assert again["tickets_moved"] == 0
    assert again["moved"] == [] and again["held"] == []
    assert len(await _moves(a)) == 1


async def test_an_unmapped_author_is_credited_to_the_github_account(
    client: AsyncClient, lead: User, lead_auth: dict
):
    a = await _ticket(lead)
    await _pr(a, 3, author_login="stranger", author_github_id=9999)
    await _resync(client, lead_auth, {"ticket": f"UL-{a}"})
    (move,) = await _moves(a)
    async with SessionLocal() as db:
        actor = await db.get(User, move.actor_id)
        assert actor is not None and actor.is_system


async def test_a_protected_ticket_is_held_and_unchanged(
    client: AsyncClient, lead: User, lead_auth: dict
):
    b = await _ticket(lead)
    await _set_status(b, "BLOCKED", lead)
    await _pr(b, 9, state="merged", merged_at=None)  # merged into main: DONE would be due
    before = len(await _moves(b))

    body = await _resync(client, lead_auth, {"ticket": f"UL-{b}"})

    assert body["held"] == [{"key": f"UL-{b}", "status": "BLOCKED"}]
    assert body["moved"] == [] and body["tickets_moved"] == 0
    assert await _status(b) == "BLOCKED"
    assert len(await _moves(b)) == before


async def test_a_protected_ticket_already_where_its_links_point_is_not_held(
    client: AsyncClient, lead: User, lead_auth: dict
):
    d = await _ticket(lead)
    await _pr(d, 4, state="merged")
    await _set_status(d, "DONE", lead)
    body = await _resync(client, lead_auth, {"ticket": f"UL-{d}"})
    assert body["held"] == [] and body["moved"] == []


async def test_a_ticket_without_links_is_checked_and_left_alone(
    client: AsyncClient, lead: User, lead_auth: dict
):
    t = await _ticket(lead)
    body = await _resync(client, lead_auth, {"ticket": str(t)})
    assert (body["tickets_checked"], body["tickets_moved"]) == (1, 0)
    assert await _status(t) == "TODO"


async def test_resync_all_covers_open_linked_tickets_only(
    client: AsyncClient, lead: User, lead_auth: dict
):
    behind = await _ticket(lead)
    await _pr(behind, 1)
    done = await _ticket(lead)
    await _pr(done, 2)
    await _set_status(done, "DONE", lead)
    unlinked = await _ticket(lead)

    body = await _resync(client, lead_auth, {})

    assert body["tickets_checked"] == 1  # DONE and link-less tickets are out of scope
    assert body["moved"] == [
        {"key": f"UL-{behind}", "from_status": "TODO", "to_status": "IN_REVIEW"}
    ]
    assert await _status(done) == "DONE"
    assert await _status(unlinked) == "TODO"


async def test_a_member_is_forbidden_even_for_a_missing_ticket(
    client: AsyncClient, member_auth: dict
):
    for body in ({"ticket": "UL-999999"}, {"ticket": "UL-x"}, {}):
        r = await client.post(URL, json=body, headers=member_auth)
        assert r.status_code == 403, r.text
        assert r.json()["code"] == "forbidden"


async def test_a_malformed_key_is_422_and_a_missing_ticket_404(
    client: AsyncClient, lead_auth: dict
):
    r = await client.post(URL, json={"ticket": "UL-x"}, headers=lead_auth)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_ticket_key"
    r = await client.post(URL, json={"ticket": "UL-999999"}, headers=lead_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    r = await client.post(URL, json={"ticket": "UL-" + "1" * 40}, headers=lead_auth)
    assert r.status_code == 422, r.text


async def test_resync_needs_a_session(client: AsyncClient):
    r = await client.post(URL, json={})
    assert r.status_code == 401
