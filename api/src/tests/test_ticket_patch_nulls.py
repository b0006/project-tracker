"""CR-API-01: an explicit `null` for a non-nullable ticket field is a 422 at the schema boundary.

Before the fix, `{"labels": null}` was stored as JSON null and every later serialisation of the
ticket raised (GET /tickets became a 500 for the whole team), and `{"status": null}` and friends
hit `NOT NULL constraint failed` (an unhandled 500). `due_date` stays clearable with null.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient

NON_NULLABLE = ("title", "body_md", "area", "status", "priority", "type", "labels", "assignees")


async def _mk(client: AsyncClient, auth: dict) -> dict:
    body = {"title": "Null probe", "area": "BACKEND", "labels": ["keep"], "due_date": "2026-12-01"}
    r = await client.post("/api/v1/tickets", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.parametrize("field", NON_NULLABLE)
async def test_patch_null_is_422_and_lists_still_work(client: AsyncClient, alice_auth, field):
    t = await _mk(client, alice_auth)

    r = await client.patch(f"/api/v1/tickets/{t['key']}", json={field: None}, headers=alice_auth)
    assert r.status_code == 422, r.text

    # Nothing was written: the list, the ticket and its labels are intact.
    r = await client.get("/api/v1/tickets", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert [i["labels"] for i in r.json()["items"]] == [["keep"]]
    r = await client.get(f"/api/v1/tickets/{t['key']}", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()[field] == t[field]


@pytest.mark.parametrize("field", NON_NULLABLE)
async def test_bulk_patch_null_is_422(client: AsyncClient, alice_auth, field):
    t = await _mk(client, alice_auth)

    r = await client.patch(
        "/api/v1/tickets/bulk", json={"items": [{"id": t["id"], field: None}]}, headers=alice_auth
    )
    assert r.status_code == 422, r.text
    r = await client.get("/api/v1/tickets", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0][field] == t[field]


async def test_due_date_null_still_clears(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.patch(
        f"/api/v1/tickets/{t['key']}", json={"due_date": None}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["due_date"] is None
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": t["id"], "due_date": "2026-12-02"}]},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": t["id"], "due_date": None}]},
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/v1/tickets/{t['key']}", headers=alice_auth)).json()[
        "due_date"
    ] is None


async def test_omitted_fields_still_unchanged(client: AsyncClient, alice_auth):
    t = await _mk(client, alice_auth)
    r = await client.patch(f"/api/v1/tickets/{t['key']}", json={"title": "New"}, headers=alice_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "New"
    assert body["labels"] == ["keep"] and body["status"] == t["status"]


# ── WR-R2-02: rows stored before the fix still read ──────────────────────────────────────────

# What a pre-fix `{"labels": null}` patch left behind (JSON null; the column is NOT NULL, so a SQL
# NULL cannot be stored), plus other shapes a hand edit could leave.
POISONED = {
    "json null": ("null", []),
    "a string": ('"oops"', []),
    "an object": ('{"a": 1}', []),
    "mixed items": ('[1, "ok", null]', ["ok"]),
}


@pytest.mark.parametrize("name", list(POISONED))
async def test_a_poisoned_labels_row_still_lists(
    client: AsyncClient, alice_auth, monkeypatch, name
):
    from sqlalchemy import text

    from src import mcp_server as m
    from src.core.db import SessionLocal
    from src.models import User

    raw, expected = POISONED[name]
    t = await _mk(client, alice_auth)
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE tickets SET labels = :l WHERE id = :i"), {"l": raw, "i": t["id"]}
        )
        await db.commit()

    r = await client.get("/api/v1/tickets", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert [i["labels"] for i in r.json()["items"]] == [expected]
    r = await client.get(f"/api/v1/tickets/{t['key']}", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()["labels"] == expected
    r = await client.get("/api/v1/dashboard", headers=alice_auth)
    assert r.status_code == 200, r.text
    r = await client.get("/api/v1/labels", headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json() == expected

    async with SessionLocal() as db:
        alice = await db.get(User, t["reporter_id"])
    monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: alice.id)
    assert (await m.list_tickets())["items"][0]["labels"] == expected
    assert (await m.get_ticket(t["key"]))["labels"] == expected

    # The ticket can be repaired from the UI or MCP.
    r = await client.patch(
        f"/api/v1/tickets/{t['key']}", json={"labels": ["fixed"]}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["labels"] == ["fixed"]
