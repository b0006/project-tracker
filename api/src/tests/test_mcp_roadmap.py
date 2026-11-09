"""MCP roadmap tools (Phase 5.2, D-10, D-13, RMAP-04): roadmap, list_phases and get_phase read
the same `roadmap_service` model as REST, with every user-authored string wrapped as untrusted
data, and write nothing. Called directly with the identity monkeypatched, like the other MCP
tests."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src import mcp_server as m
from src.core.db import SessionLocal
from src.mcp_server.serializers import UNTRUSTED_CLOSE, UNTRUSTED_OPEN
from src.models import ActivityEvent, Phase, PhaseLink, Ticket, TicketImport

BASE = "/api/v1"


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _writes() -> tuple[int, ...]:
    async with SessionLocal() as db:
        return tuple(
            [
                (await db.execute(select(func.count()).select_from(model))).scalar_one()
                for model in (Phase, PhaseLink, Ticket, TicketImport, ActivityEvent)
            ]
            + [(await db.execute(select(func.coalesce(func.sum(Phase.revision), 0)))).scalar_one()]
        )


def _is_wrapped(value: Any) -> bool:
    return (
        isinstance(value, str)
        and value.startswith(UNTRUSTED_OPEN)
        and value.endswith(UNTRUSTED_CLOSE)
        and value.count(UNTRUSTED_OPEN) == 1
        and value.count(UNTRUSTED_CLOSE) == 1
    )


def _plain(value: Any) -> Any:
    """The MCP value with every wrapper stripped and an empty wrapper read as null, so it can be
    compared with the REST JSON (where the same field is null or the bare string)."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if _is_wrapped(value):
        inner = value[len(UNTRUSTED_OPEN) : -len(UNTRUSTED_CLOSE)]
        return inner or None
    return value


def _rest(value: Any) -> Any:
    """The REST JSON with "" read as null, the other half of `_plain`'s rule."""
    if isinstance(value, dict):
        return {k: _rest(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rest(v) for v in value]
    return None if value == "" else value


async def _phase(client: AsyncClient, auth: dict, **body) -> dict:
    r = await client.post(f"{BASE}/phases", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client: AsyncClient, auth: dict, path: str) -> Any:
    r = await client.get(f"{BASE}{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_roadmap_matches_rest(
    as_user, client: AsyncClient, lead_auth, member, member_auth
):
    await _phase(
        client, lead_auth, num="1", title="Фундамент — монорепо, CI", area="INFRA", status="DONE"
    )
    await _phase(
        client,
        lead_auth,
        num="2",
        title="Вход — логин, сессии",
        area="FULLSTACK",
        depends_on=["1"],
        schedule="W2",
    )
    await _phase(client, lead_auth, num="999.1", title="Поиск по опечаткам", area="BACKEND")

    before = await _writes()
    as_user(member)
    out = await m.roadmap()
    assert await _writes() == before  # read-only

    rest = await _get(client, member_auth, "/roadmap")
    assert _plain(out) == _rest(rest)
    assert out["counts"] == {"TODO": 1, "IN_PROGRESS": 0, "DONE": 1, "backlog": 1}
    assert [p["num"] for p in out["open"]] == ["2"]
    assert [p["num"] for p in out["recently_closed"]] == ["1"]
    assert [p["num"] for p in out["backlog"]] == ["999.1"]

    two = out["open"][0]
    assert _is_wrapped(two["title"]) and _is_wrapped(two["theme"]) and _is_wrapped(two["schedule"])
    assert all(_is_wrapped(s) for s in two["scope"])
    assert two["depends_on"][0]["num"] == "1"  # numbers stay plain
    assert _is_wrapped(two["depends_on"][0]["title"])
    assert two["ready"] is True and two["status"] == "TODO" and two["area"] == "FULLSTACK"
    assert _is_wrapped(out["recently_closed"][0]["blocks"][0]["title"])
    backlog = out["backlog"][0]
    assert backlog["theme"] == UNTRUSTED_OPEN + UNTRUSTED_CLOSE  # null theme: empty wrapper
    assert backlog["scope"] == []


async def test_an_empty_roadmap_is_zero_counts_and_empty_lists(
    as_user, client: AsyncClient, member, member_auth
):
    as_user(member)
    out = await m.roadmap()
    assert out == await _get(client, member_auth, "/roadmap")
    assert out["counts"] == {"TODO": 0, "IN_PROGRESS": 0, "DONE": 0, "backlog": 0}
    assert out["open"] == out["recently_closed"] == out["backlog"] == []
