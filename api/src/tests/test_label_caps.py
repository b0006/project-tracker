"""WR-API-02 / WR-R2-01: a ticket takes at most 20 labels, each 1 to 50 characters after
trimming (422 `invalid_labels`, create, patch, bulk and MCP). Blank labels are dropped and
duplicates collapse; patch normalises the same way create does. A ticket stored over the limits
before they existed is not locked: a patch may keep what it has as long as the list does not
grow, and only new labels must meet the length rule. The schema keeps a loose hard cap (200 x
200) against oversized requests."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import text

from src import mcp_server as m
from src.core.db import SessionLocal
from src.schemas.ticket import LABEL_HARD_MAX_LEN, LABELS_HARD_MAX
from src.services.ticket_service import LABEL_MAX_LEN, LABELS_MAX

from .conftest import _mk_user


def test_limits():
    assert (LABELS_MAX, LABEL_MAX_LEN) == (20, 50)
    assert (LABELS_HARD_MAX, LABEL_HARD_MAX_LEN) == (200, 200)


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
    assert r.json()["code"] == "invalid_labels"
    assert str(LABELS_MAX if labels is TOO_MANY else LABEL_MAX_LEN) in r.json()["detail"]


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
    assert r.json()["code"] == "invalid_labels"
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": t["id"], "labels": labels}]},
        headers=alice_auth,
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_labels"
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


# ── WR-R2-01: tickets stored over the limits are not locked ──────────────────────────────────

LEGACY = [f"l{i}" for i in range(25)]
LEGACY_LONG = "z" * 80


async def _store_labels(ticket_id: int, labels: list[str]) -> None:
    """Write labels past the policy, as rows stored before the caps existed."""
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE tickets SET labels = :l WHERE id = :i"),
            {"l": json.dumps(labels), "i": ticket_id},
        )
        await db.commit()


async def test_a_legacy_ticket_can_lose_labels_one_at_a_time(client: AsyncClient, alice_auth):
    t = (await _mk(client, alice_auth)).json()
    await _store_labels(t["id"], LEGACY)
    url = f"/api/v1/tickets/{t['key']}"
    r = await client.patch(url, json={"labels": LEGACY[:24]}, headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()["labels"] == LEGACY[:24]
    # Swapping one label for another keeps the count and is allowed too.
    r = await client.patch(url, json={"labels": [*LEGACY[:23], "new"]}, headers=alice_auth)
    assert r.status_code == 200, r.text
    # Growing past the current count is not.
    r = await client.patch(
        url, json={"labels": [*LEGACY[:23], "new", "x", "y"]}, headers=alice_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_labels"
    # Other fields never look at the labels.
    r = await client.patch(url, json={"status": "IN_REVIEW"}, headers=alice_auth)
    assert r.status_code == 200, r.text


async def test_a_legacy_long_label_can_stay_while_others_change(client: AsyncClient, alice_auth):
    t = (await _mk(client, alice_auth)).json()
    await _store_labels(t["id"], [LEGACY_LONG, "a"])
    url = f"/api/v1/tickets/{t['key']}"
    r = await client.patch(url, json={"labels": [LEGACY_LONG, "a", "b"]}, headers=alice_auth)
    assert r.status_code == 200, r.text
    assert r.json()["labels"] == [LEGACY_LONG, "a", "b"]
    # A NEW long label is still rejected.
    r = await client.patch(
        url, json={"labels": [LEGACY_LONG, "y" * (LABEL_MAX_LEN + 1)]}, headers=alice_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_labels"


async def test_bulk_and_mcp_can_trim_a_legacy_ticket(client: AsyncClient, alice_auth, as_user):
    t = (await _mk(client, alice_auth)).json()
    other = (await _mk(client, alice_auth)).json()
    await _store_labels(t["id"], LEGACY)
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={
            "items": [
                {"id": t["id"], "labels": LEGACY[:22]},
                {"id": other["id"], "priority": "HIGH"},
            ]
        },
        headers=alice_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated"] == 2
    from src.models import User

    async with SessionLocal() as db:
        alice = await db.get(User, t["reporter_id"])
    as_user(alice)
    out = await m.update_ticket(t["id"], labels=LEGACY[:20])
    assert out["labels"] == LEGACY[:20]
    with pytest.raises(ToolError, match="invalid_labels"):
        await m.update_ticket(t["id"], labels=[*LEGACY[:20], "one more"])


async def test_a_rejected_bulk_changes_nothing(client: AsyncClient, alice_auth):
    a = (await _mk(client, alice_auth)).json()
    b = (await _mk(client, alice_auth)).json()
    r = await client.patch(
        "/api/v1/tickets/bulk",
        json={"items": [{"id": a["id"], "priority": "HIGH"}, {"id": b["id"], "labels": TOO_MANY}]},
        headers=alice_auth,
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_labels"
    r = await client.get(f"/api/v1/tickets/{a['key']}", headers=alice_auth)
    assert r.json()["priority"] == "MEDIUM"


@pytest.mark.parametrize(
    "labels",
    [[f"l{i}" for i in range(LABELS_HARD_MAX + 1)], ["w" * (LABEL_HARD_MAX_LEN + 1)]],
)
async def test_the_schema_hard_cap_still_applies(client: AsyncClient, alice_auth, labels):
    t = (await _mk(client, alice_auth)).json()
    await _store_labels(t["id"], [f"l{i}" for i in range(LABELS_HARD_MAX + 5)])
    r = await client.patch(
        f"/api/v1/tickets/{t['key']}", json={"labels": labels}, headers=alice_auth
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_labels"
