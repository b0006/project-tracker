"""Spec progress (DASH-04; D-17, edge rows 17, 18, 22): every `spec:*` label across all tickets,
closed (DONE or WONTFIX) over total, from one `json_each` query guarded against legacy values."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from src import mcp_server as m
from src.core.db import SessionLocal
from src.services import team_query_service

from .test_team_status import FRIDAY, _rest, _ticket, _travel


@pytest.fixture
def as_user(monkeypatch):
    def _set(user):
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


async def _raw_labels(ticket_id: int, raw_json: str) -> None:
    """Write a labels value the API would refuse (a legacy row), as raw JSON text."""
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE tickets SET labels = :v WHERE id = :id"), {"v": raw_json, "id": ticket_id}
        )
        await db.commit()


async def _specs() -> list[team_query_service.SpecRow]:
    async with SessionLocal() as db:
        return await team_query_service.spec_progress(db)


async def _fixtures(alice) -> None:
    await _ticket(alice, "a", status="DONE", labels=["spec:login", "x"])
    await _ticket(alice, "b", status="TODO", labels=["spec:login"])
    twice = await _ticket(alice, "c", status="WONTFIX", labels=["spec:login"])
    await _raw_labels(twice, '["spec:login", "spec:login"]')  # counted once
    null = await _ticket(alice, "d", status="TODO")
    await _raw_labels(null, "null")
    legacy = await _ticket(alice, "e", status="TODO")
    await _raw_labels(legacy, '"spec:bad"')  # a string, not an array
    await _ticket(alice, "f", status="TODO", labels=["Spec:Login"])  # not the lowercase prefix
    await _ticket(alice, "g", status="WONTFIX", labels=["spec:pay"])
    mixed = await _ticket(alice, "h", status="TODO")
    await _raw_labels(mixed, '[1, {"spec": "x"}, null]')  # non-text items


async def test_closed_over_total_per_exact_label(alice):
    with _travel(FRIDAY):
        await _fixtures(alice)
        rows = await _specs()
    assert [(r.label, r.closed, r.total) for r in rows] == [
        ("spec:login", 2, 3),
        ("spec:pay", 1, 1),
    ]


async def test_open_specs_first_most_open_first_then_label(alice):
    with _travel(FRIDAY):
        await _ticket(alice, "1", status="DONE", labels=["spec:done"])
        await _ticket(alice, "2", status="TODO", labels=["spec:b"])
        await _ticket(alice, "3", status="TODO", labels=["spec:a"])
        await _ticket(alice, "4", status="IN_PROGRESS", labels=["spec:many"])
        await _ticket(alice, "5", status="TODO", labels=["spec:many"])
        await _ticket(alice, "6", status="DONE", labels=["spec:a"])
        rows = await _specs()
    assert [r.label for r in rows] == ["spec:many", "spec:a", "spec:b", "spec:done"]


async def test_no_spec_labels_is_an_empty_list(client, alice, login):
    with _travel(FRIDAY):
        await _ticket(alice, "plain", labels=["frontend"])
        body = await _rest(client, login, alice, "/specs/progress")
    assert body == {"items": []}


async def test_rest_and_mcp_return_the_same_items(client, alice, login, as_user):
    with _travel(FRIDAY):
        await _fixtures(alice)
        rest = await _rest(client, login, alice, "/specs/progress")
        as_user(alice)
        mcp = await m.spec_progress()
    assert mcp == rest
    assert rest["items"] == [
        {"label": "spec:login", "closed": 2, "total": 3},
        {"label": "spec:pay", "closed": 1, "total": 1},
    ]
