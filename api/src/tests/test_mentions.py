"""@username mentions in comments (MENT-01, D-20, D-21): the mentioned person's bell rings with
reason `mention` even when they do not watch the ticket, from REST and MCP, and the other
recipients keep `assigned` / `watching`."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.models import ActivityEvent, Notification, Watcher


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
