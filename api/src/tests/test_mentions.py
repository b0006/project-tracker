"""@username mentions in comments (MENT-01, D-20, D-21): the mentioned person's bell rings with
reason `mention` even when they do not watch the ticket, from REST and MCP, and the other
recipients keep `assigned` / `watching`."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import ActivityEvent, Notification, Ticket, User, Watcher
from src.services import mentions
from src.services.event_logger import log_event

from .conftest import _make_sub_lead


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _ticket(client: AsyncClient, auth: dict, **extra) -> int:
    r = await client.post(
        "/api/v1/tickets", json={"title": "t", "area": "FRONTEND", **extra}, headers=auth
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _comment(client: AsyncClient, auth: dict, tid: int, body: str) -> int:
    r = await client.post(f"/api/v1/tickets/{tid}/comments", json={"body_md": body}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _notes(user_id: int, kind: str | None = None) -> list[Notification]:
    async with SessionLocal() as db:
        stmt = select(Notification).where(Notification.user_id == user_id)
        if kind is not None:
            stmt = stmt.join(ActivityEvent, ActivityEvent.id == Notification.event_id).where(
                ActivityEvent.kind == kind
            )
        return list((await db.execute(stmt)).scalars().all())


async def _watches(user_id: int, tid: int) -> bool:
    async with SessionLocal() as db:
        return await db.get(Watcher, (user_id, tid)) is not None


async def _last_event(tid: int, kind: str) -> ActivityEvent:
    async with SessionLocal() as db:
        return (
            (
                await db.execute(
                    select(ActivityEvent)
                    .where(ActivityEvent.ticket_id == tid, ActivityEvent.kind == kind)
                    .order_by(ActivityEvent.id.desc())
                )
            )
            .scalars()
            .first()
        )


async def test_mention_rings_a_non_watcher_once_with_reason_mention(
    client, alice, alice_auth, bob, bob_auth
):
    tid = await _ticket(client, alice_auth)
    assert not await _watches(bob.id, tid)

    await _comment(client, alice_auth, tid, "thanks @bob")

    notes = await _notes(bob.id)
    assert len(notes) == 1 and notes[0].reason == "mention"
    assert not await _watches(bob.id, tid)  # a mention never subscribes (D-21)
    assert await _notes(alice.id) == []  # the author gets nothing

    ev = await _last_event(tid, "COMMENT_ADD")
    assert ev.payload_json["mentions"] == ["bob"]
    assert ev.payload_json["excerpt"] == "thanks @bob"

    r = await client.get("/api/v1/notifications", headers=bob_auth)
    assert r.status_code == 200
    assert [n["reason"] for n in r.json()] == ["mention"]


async def test_watchers_and_assignees_keep_their_reasons(
    client, alice, alice_auth, bob, carol, carol_auth, mk_user
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    dave = await mk_user("dave", "Dave")
    tid = await _ticket(client, alice_auth, assignees=[carol.id])
    w = await client.post(f"/api/v1/tickets/{tid}/watch", headers=await _auth(client, dave))
    assert w.status_code == 204
    before_carol = {n.id for n in await _notes(carol.id)}

    await _comment(client, alice_auth, tid, "ping @bob")

    assert [n.reason for n in await _notes(bob.id)] == ["mention"]
    assert [n.reason for n in await _notes(dave.id)] == ["watching"]
    new_carol = [n for n in await _notes(carol.id) if n.id not in before_carol]
    assert [n.reason for n in new_carol] == ["assigned"]


async def _auth(client: AsyncClient, user) -> dict:
    r = await client.post(
        "/api/v1/auth/login", json={"username": user.username, "password": "pw-12345678"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_a_plain_watcher_reads_as_watching(client, alice, alice_auth, bob, bob_auth):
    tid = await _ticket(client, alice_auth)
    await client.post(f"/api/v1/tickets/{tid}/watch", headers=bob_auth)
    r = await client.patch(f"/api/v1/tickets/{tid}", json={"title": "renamed"}, headers=alice_auth)
    assert r.status_code == 200
    rows = (await client.get("/api/v1/notifications", headers=bob_auth)).json()
    assert rows and all(n["reason"] == "watching" for n in rows)


async def test_mcp_add_comment_mentions_the_same_way(as_user, client, alice, alice_auth, bob):
    tid = await _ticket(client, alice_auth)
    as_user(alice)
    await m.add_comment(ticket=f"UL-{tid}", body_md="see this @bob")
    notes = await _notes(bob.id)
    assert len(notes) == 1 and notes[0].reason == "mention"
    assert not await _watches(bob.id, tid)


# --- resolver (Pitfall 10) ---------------------------------------------------------------------


async def _deactivate(user) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.is_active = False
        await db.commit()


async def test_resolver_drops_unknown_inactive_and_the_author(alice, bob, carol, mk_user):
    await _deactivate(carol)
    async with SessionLocal() as db:
        got = await mentions.resolve_mentions(
            db, "@alice @BOB @carol @nobody @bob", author_id=alice.id
        )
    assert got == {bob.id: "bob"}


async def test_resolver_retries_without_trailing_punctuation(alice, bob, carol, mk_user):
    dave = await mk_user("dave.", "Dave Dot")
    async with SessionLocal() as db:
        got = await mentions.resolve_mentions(
            db, "done, @bob. and @carol- and @dave. too", author_id=alice.id
        )
    # `dave.` exists as typed, so it wins over a retry; `bob.` and `carol-` fall back.
    assert got == {bob.id: "bob", carol.id: "carol", dave.id: "dave."}


async def test_resolver_returns_names_in_first_appearance_order(alice, bob, carol):
    async with SessionLocal() as db:
        got = await mentions.resolve_mentions(db, "@carol then @Bob", author_id=alice.id)
    assert list(got.values()) == ["carol", "bob"]


# --- fan-out (D-21) ----------------------------------------------------------------------------


async def test_watcher_who_is_mentioned_gets_one_mention(client, alice, alice_auth, bob, bob_auth):
    tid = await _ticket(client, alice_auth)
    await client.post(f"/api/v1/tickets/{tid}/watch", headers=bob_auth)
    await _comment(client, alice_auth, tid, "@bob look, @bob again, @BOB")
    notes = await _notes(bob.id, "COMMENT_ADD")
    assert [n.reason for n in notes] == ["mention"]


async def test_assignee_who_is_mentioned_gets_mention(client, alice, alice_auth, bob):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    tid = await _ticket(client, alice_auth, assignees=[bob.id])
    await _comment(client, alice_auth, tid, "@bob over to you")
    assert [n.reason for n in await _notes(bob.id, "COMMENT_ADD")] == ["mention"]


async def test_self_mention_and_code_ping_nobody(client, alice, alice_auth, bob):
    tid = await _ticket(client, alice_auth)
    await _comment(client, alice_auth, tid, "note to @alice: run `@bob`\n```\n@bob\n```")
    assert await _notes(alice.id) == []
    assert await _notes(bob.id) == []
    ev = await _last_event(tid, "COMMENT_ADD")
    assert ev.payload_json["mentions"] == []


async def test_notify_false_writes_nothing_even_with_extras(client, alice, alice_auth, bob):
    tid = await _ticket(client, alice_auth)
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, tid)
        await log_event(
            db,
            ticket=ticket,
            actor_id=None,
            kind="CYCLE_CHANGE",
            payload={},
            notify=False,
            extra_recipients={bob.id: "mention"},
        )
        await db.commit()
    assert await _notes(bob.id) == []


async def test_extras_never_notify_the_actor(client, alice, alice_auth, bob):
    tid = await _ticket(client, alice_auth)
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, tid)
        await log_event(
            db,
            ticket=ticket,
            actor_id=alice.id,
            kind="EDIT",
            payload={},
            extra_recipients={alice.id: "mention", bob.id: "mention"},
        )
        await db.commit()
    assert [n.reason for n in await _notes(alice.id)] == []
    assert [n.reason for n in await _notes(bob.id)] == ["mention"]


# --- edit diff (Pitfall 11) --------------------------------------------------------------------


async def test_edit_notifies_only_added_names(client, alice, alice_auth, bob, carol):
    tid = await _ticket(client, alice_auth)
    cid = await _comment(client, alice_auth, tid, "hi @bob")
    r = await client.patch(
        f"/api/v1/comments/{cid}", json={"body_md": "hi @bob and @carol"}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert [n.reason for n in await _notes(carol.id, "COMMENT_EDIT")] == ["mention"]
    assert await _notes(bob.id, "COMMENT_EDIT") == []
    ev = await _last_event(tid, "COMMENT_EDIT")
    assert ev.payload_json == {
        "comment_id": cid,
        "excerpt": "hi @bob and @carol",
        "mentions": ["carol"],
    }


async def test_typo_fix_pings_nobody_new(client, alice, alice_auth, bob):
    tid = await _ticket(client, alice_auth)
    cid = await _comment(client, alice_auth, tid, "hi @bob")
    r = await client.patch(
        f"/api/v1/comments/{cid}", json={"body_md": "hi @bob!"}, headers=alice_auth
    )
    assert r.status_code == 200
    assert await _notes(bob.id, "COMMENT_EDIT") == []
    ev = await _last_event(tid, "COMMENT_EDIT")
    assert ev.payload_json["mentions"] == []
    assert ev.payload_json["excerpt"] == "hi @bob!"


async def test_edit_excerpt_is_the_first_120_characters(client, alice, alice_auth):
    tid = await _ticket(client, alice_auth)
    cid = await _comment(client, alice_auth, tid, "short")
    body = "x" * 200
    await client.patch(f"/api/v1/comments/{cid}", json={"body_md": body}, headers=alice_auth)
    ev = await _last_event(tid, "COMMENT_EDIT")
    assert ev.payload_json["excerpt"] == "x" * 120


async def test_someone_else_still_cannot_edit(client, alice, alice_auth, bob, bob_auth):
    tid = await _ticket(client, alice_auth)
    cid = await _comment(client, alice_auth, tid, "hi")
    r = await client.patch(f"/api/v1/comments/{cid}", json={"body_md": "@bob"}, headers=bob_auth)
    assert r.status_code == 403
    assert await _notes(bob.id, "COMMENT_EDIT") == []


# --- existing callers keep their audience ------------------------------------------------------


async def test_status_change_reasons_and_silent_auto_add(
    client, alice, alice_auth, bob, carol, carol_auth
):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    tid = await _ticket(client, alice_auth, assignees=[bob.id])
    await client.post(f"/api/v1/tickets/{tid}/watch", headers=carol_auth)
    r = await client.patch(
        f"/api/v1/tickets/{tid}", json={"status": "IN_PROGRESS"}, headers=carol_auth
    )
    assert r.status_code == 200, r.text
    assert [n.reason for n in await _notes(bob.id, "STATUS_CHANGE")] == ["assigned"]
    assert [n.reason for n in await _notes(alice.id, "STATUS_CHANGE")] == ["watching"]
    assert await _notes(carol.id, "STATUS_CHANGE") == []  # the actor
    # The auto-add into the active week is bookkeeping: an event, no bell (D-22, Phase 2).
    assert await _last_event(tid, "CYCLE_CHANGE") is not None
    for user in (alice, bob, carol):
        assert await _notes(user.id, "CYCLE_CHANGE") == []


async def test_assignee_change_reasons(client, alice, alice_auth, bob, carol):
    # Phase 8: assigning someone else needs a sub-lead or a lead (D-01).
    await _make_sub_lead(alice)
    tid = await _ticket(client, alice_auth, assignees=[bob.id])
    r = await client.patch(
        f"/api/v1/tickets/{tid}", json={"assignees": [bob.id, carol.id]}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert [n.reason for n in await _notes(carol.id, "ASSIGNEE_CHANGE")] == ["assigned"]
    assert [n.reason for n in await _notes(bob.id, "ASSIGNEE_CHANGE")] == ["assigned"]
