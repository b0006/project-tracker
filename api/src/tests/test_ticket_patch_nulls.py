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
