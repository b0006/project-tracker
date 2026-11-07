"""CR-GAP-01: ticket keys are never reused.

`tickets.id` has no SQLite AUTOINCREMENT (adding it needs a table rebuild, which drops the FTS
triggers), so SQLite would hand a deleted top id to the next insert, and `UL-2` in a branch name,
a link or an AI client's memory would silently point at an unrelated ticket. `create_ticket`
assigns the id from the one-row `ticket_key_watermark` table instead (migration 0010).
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import text

from src.core.db import SessionLocal


async def _mk(client: AsyncClient, auth: dict, title: str) -> dict:
    r = await client.post("/api/v1/tickets", json={"title": title, "area": "BACKEND"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _delete(client: AsyncClient, auth: dict, key: str) -> None:
    r = await client.delete(f"/api/v1/tickets/{key}", headers=auth)
    assert r.status_code == 204, r.text


async def _high_water() -> int | None:
    async with SessionLocal() as db:
        return (
            await db.execute(text("SELECT high_water FROM ticket_key_watermark WHERE id = 1"))
        ).scalar_one_or_none()


async def test_deleting_the_newest_ticket_never_reuses_its_key(client: AsyncClient, alice_auth):
    assert (await _mk(client, alice_auth, "one"))["key"] == "UL-1"
    assert (await _mk(client, alice_auth, "two"))["key"] == "UL-2"
    await _delete(client, alice_auth, "UL-2")

    again = await _mk(client, alice_auth, "three")

    assert again["key"] == "UL-3"
    assert again["branch_name"].startswith("feat/UL-3-")
    r = await client.get("/api/v1/tickets/UL-2", headers=alice_auth)
    assert r.status_code == 404 and r.json()["code"] == "not_found"
    assert await _high_water() == 3


async def test_deleting_every_ticket_still_moves_forward(client: AsyncClient, alice_auth):
    for title in ("a", "b", "c"):
        await _mk(client, alice_auth, title)
    for key in ("UL-3", "UL-2", "UL-1"):
        await _delete(client, alice_auth, key)

    assert (await _mk(client, alice_auth, "d"))["key"] == "UL-4"


async def test_a_row_written_past_the_watermark_is_respected(
    client: AsyncClient, alice, alice_auth
):
    """The id is max(high_water, max(tickets.id)) + 1, so a row inserted without the service
    (a restore, a hand repair) can never collide with the next key."""
    await _mk(client, alice_auth, "first")
    async with SessionLocal() as db:
        await db.execute(
            text(
                "INSERT INTO tickets (id, title, body_md, area, status, priority, type, "
                "reporter_id, labels, created_at, updated_at) VALUES (40, 'by hand', '', "
                "'BACKEND', 'TODO', 'MEDIUM', 'TASK', :rid, '[]', datetime('now'), "
                "datetime('now'))"
            ),
            {"rid": alice.id},
        )
        await db.commit()

    assert (await _mk(client, alice_auth, "next"))["key"] == "UL-41"


async def test_the_service_path_uses_the_same_watermark(client: AsyncClient, alice, alice_auth):
    """MCP and the CLI create through `ticket_service.create_ticket` as well."""
    from src.services.ticket_service import create_ticket

    await _mk(client, alice_auth, "one")
    await _mk(client, alice_auth, "two")
    await _delete(client, alice_auth, "UL-2")
    async with SessionLocal() as db:
        t = await create_ticket(
            db,
            actor=alice,
            title="via service",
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
        assert t.id == 3
