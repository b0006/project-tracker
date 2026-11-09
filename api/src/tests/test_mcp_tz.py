"""MCP ТЗ coverage (Phase 5.3, D-09, TZ-05): `tz_coverage` reads the same `tz_service` model as
REST (`GET /api/v1/tz` and `GET /api/v1/tz/items`), wraps every item text and linked ticket title
as untrusted data, and writes nothing. Items reach these tests by direct inserts, as in
`test_tz_coverage.py`; the identity is monkeypatched, like the other MCP tests."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.mcp_server.serializers import UNTRUSTED_CLOSE, UNTRUSTED_OPEN
from src.models import TicketTzLink, TzItem

BASE = "/api/v1"


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _seed_items(rows: list[dict]) -> None:
    async with SessionLocal() as db:
        for row in rows:
            code = row["code"]
            db.add(
                TzItem(
                    code=code,
                    section=code.split("-")[1],
                    text=row.get("text", f"Требование {code}"),
                    optional=row.get("optional", False),
                    spec_line=row.get("spec_line"),
                    status=row.get("status", "NOT_STARTED"),
                )
            )
        await db.commit()


async def _link(ticket_id: int, code: str) -> None:
    async with SessionLocal() as db:
        item = (await db.execute(select(TzItem).where(TzItem.code == code))).scalar_one()
        db.add(TicketTzLink(ticket_id=ticket_id, tz_item_id=item.id))
        await db.commit()


async def _ticket(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/tickets", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client: AsyncClient, auth: dict, path: str) -> Any:
    r = await client.get(f"{BASE}{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def _is_wrapped(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value.startswith(UNTRUSTED_OPEN)
        and value.endswith(UNTRUSTED_CLOSE)
        and value.count(UNTRUSTED_OPEN) == 1
        and value.count(UNTRUSTED_CLOSE) == 1
    )


def _plain(value: Any) -> Any:
    """The MCP value with every wrapper stripped, to compare with the REST JSON."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if _is_wrapped(value):
        return value[len(UNTRUSTED_OPEN) : -len(UNTRUSTED_CLOSE)]
    return value


async def _call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Call a tool through the server, the way an AI client does, and return its JSON."""
    result = await m.mcp.call_tool(name, args)
    assert not result.is_error, result
    out = result.structured_content
    assert isinstance(out, dict)
    return out


async def _seed(client: AsyncClient, lead_auth: dict) -> dict:
    """Two CHAT items (one linked to a ticket), one FE item and one optional VOICE item."""
    await _seed_items(
        [
            {"code": "TZ-CHAT-03", "spec_line": 44, "text": "Создание каналов"},
            {"code": "TZ-CHAT-04", "spec_line": 45, "status": "DONE"},
            {"code": "TZ-FE-01", "spec_line": 190},
            {"code": "TZ-VOICE-01", "spec_line": 300, "optional": True},
        ]
    )
    t = await _ticket(client, lead_auth, title="Каналы", area="BACKEND", status="IN_PROGRESS")
    await _link(t["id"], "TZ-CHAT-03")
    return t


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_tz_coverage_matches_rest(
    as_user, client: AsyncClient, lead_auth, member, member_auth
):
    await _seed(client, lead_auth)

    as_user(member)
    out = await _call("tz_coverage", {})

    assert _plain(out) == await _get(client, member_auth, "/tz")
    assert out["scope"] == "required"
    assert out["overall"]["total"] == 3  # the optional VOICE item is out of scope
    assert out["overall"]["linked"] == 1
    assert [s["code"] for s in out["sections"]] == ["CHAT", "FE", "VOICE"]
    assert [u["code"] for u in out["uncovered"]] == ["TZ-CHAT-04", "TZ-FE-01"]
    assert all(_is_wrapped(u["text"]) for u in out["uncovered"])
    assert "items" not in out
