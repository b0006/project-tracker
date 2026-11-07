"""WR-08: `GET /tickets?order=` sorts only by allowlisted columns; anything else falls back to
`updated_at` instead of reaching ORM internals and crashing with a 500."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _mk(client: AsyncClient, auth: dict, title: str) -> int:
    r = await client.post("/api/v1/tickets", json={"title": title, "area": "QA"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.parametrize(
    "order",
    ["metadata", "-assignees", "__table__", "registry", "__class__", "_sa_class_manager", "-"],
)
async def test_non_column_order_falls_back_instead_of_500(client: AsyncClient, alice_auth, order):
    await _mk(client, alice_auth, "a")
    r = await client.get("/api/v1/tickets", params={"order": order}, headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 1


async def test_allowlisted_columns_still_sort(client: AsyncClient, alice_auth):
    for title in ("bravo", "alpha", "charlie"):
        await _mk(client, alice_auth, title)
    r = await client.get("/api/v1/tickets", params={"order": "title"}, headers=alice_auth)
    assert [t["title"] for t in r.json()["items"]] == ["alpha", "bravo", "charlie"]
    r = await client.get("/api/v1/tickets", params={"order": "-title"}, headers=alice_auth)
    assert [t["title"] for t in r.json()["items"]] == ["charlie", "bravo", "alpha"]
    r = await client.get("/api/v1/tickets", params={"order": "-id"}, headers=alice_auth)
    ids = [t["id"] for t in r.json()["items"]]
    assert ids == sorted(ids, reverse=True)
