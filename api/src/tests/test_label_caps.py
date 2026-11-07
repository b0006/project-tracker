"""WR-API-02: labels are capped at the schema boundary (create, patch, bulk, MCP): at most 20
labels, each 1 to 50 characters after trimming. Blank labels are dropped and duplicates collapse,
as before; patch now normalises the same way create does."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from mcp.server.mcpserver.exceptions import ToolError

from src import mcp_server as m
from src.schemas.ticket import LABEL_MAX_LEN, LABELS_MAX

from .conftest import _mk_user


def test_limits():
    assert (LABELS_MAX, LABEL_MAX_LEN) == (20, 50)


async def _mk(client: AsyncClient, auth: dict, **extra) -> dict:
    r = await client.post(
        "/api/v1/tickets", json={"title": "L", "area": "BACKEND", **extra}, headers=auth
    )
    return r


TOO_MANY = [f"l{i}" for i in range(LABELS_MAX + 1)]
TOO_LONG = ["x" * (LABEL_MAX_LEN + 1)]


@pytest.mark.parametrize("labels", [TOO_MANY, TOO_LONG])
async def test_create_rejects(client: AsyncClient, alice_auth, labels):
    r = await _mk(client, alice_auth, labels=labels)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_input"


async def test_create_accepts_the_limits_and_normalises(client: AsyncClient, alice_auth):
    labels = [f"  l{i}  " for i in range(LABELS_MAX)] + ["l0", "   ", ""]
    r = await _mk(client, alice_auth, labels=labels)
    assert r.status_code == 201, r.text
    assert r.json()["labels"] == [f"l{i}" for i in range(LABELS_MAX)]
    r = await _mk(client, alice_auth, labels=["  " + "y" * LABEL_MAX_LEN + "  "])
    assert r.status_code == 201, r.text
    assert r.json()["labels"] == ["y" * LABEL_MAX_LEN]


@pytest.mark.parametrize("labels", [TOO_MANY, TOO_LONG])
async def test_patch_and_bulk_reject(client: AsyncClient, alice_auth, labels):
    t = (await _mk(client, alice_auth)).json()
    r = await client.patch(
        f"/api/v1/tickets/{t['key']}", json={"labels": labels}, headers=alice_auth
    )
    assert r.status_code == 422, r.text
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": t["id"], "labels": labels}]},
        headers=alice_auth,
    )
    assert r.status_code == 422, r.text
    r = await client.get(f"/api/v1/tickets/{t['key']}", headers=alice_auth)
    assert r.json()["labels"] == []


async def test_patch_normalises_like_create(client: AsyncClient, alice_auth):
    t = (await _mk(client, alice_auth)).json()
    r = await client.patch(
        f"/api/v1/tickets/{t['key']}", json={"labels": [" a ", "a", "", "b"]}, headers=alice_auth
    )
    assert r.status_code == 200, r.text
    assert r.json()["labels"] == ["a", "b"]


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id if user else None)

    return _set


@pytest.mark.parametrize("labels", [TOO_MANY, TOO_LONG])
async def test_mcp_create_and_update_reject(as_user, labels):
    alice = await _mk_user("alice", "Alice")
    as_user(alice)
    with pytest.raises(ToolError, match="labels"):
        await m.create_ticket(title="L", area="QA", labels=labels)
    t = await m.create_ticket(title="L", area="QA")
    with pytest.raises(ToolError, match="labels"):
        await m.update_ticket(t["id"], labels=labels)
