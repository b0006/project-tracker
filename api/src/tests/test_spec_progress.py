"""Spec progress (DASH-04; D-17, edge rows 17, 18, 22): every `spec:*` label across all tickets,
closed (DONE or WONTFIX) over total, from one `json_each` query guarded against legacy values.
Phase 5 (D-15, D-19): each row carries the doc pages the caller may read that carry the label."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from src import mcp_server as m
from src.core.db import SessionLocal
from src.mcp_server.serializers import UNTRUSTED_CLOSE, UNTRUSTED_OPEN
from src.models import User
from src.services import docs_service, team_query_service
from src.services.authz import SYSTEM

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


async def _specs(actor=None) -> list[team_query_service.SpecRow]:
    async with SessionLocal() as db:
        actor = SYSTEM if actor is None else await db.get(User, actor.id)
        return await team_query_service.spec_progress(db, actor=actor)


async def _doc(lead, path: str, *, labels: list[str], title: str = "Page", **kw) -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = await docs_service.create_page(
            db, actor=actor, path=path, title=title, body_md=f"# {title}\n\nText.\n",
            spec_labels=labels, **kw,
        )  # fmt: skip
        await db.commit()
        return page.id


async def _archive(lead, page_id: int) -> None:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        await docs_service.archive_page(db, actor=actor, page_id=page_id)
        await db.commit()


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
        {"label": "spec:login", "closed": 2, "total": 3, "docs": []},
        {"label": "spec:pay", "closed": 1, "total": 1, "docs": []},
    ]


# ── Architecture pages per spec (D-15) ───────────────────────────────────────


def _unwrap(text: str) -> str:
    assert text.startswith(UNTRUSTED_OPEN) and text.endswith(UNTRUSTED_CLOSE), text
    return text[len(UNTRUSTED_OPEN) : -len(UNTRUSTED_CLOSE)]


async def test_a_spec_row_carries_its_architecture_page(client, lead, alice, login, as_user):
    with _travel(FRIDAY):
        await _ticket(alice, "login form", status="TODO", labels=["spec:login"])
        await _doc(lead, "product/login", labels=["spec:login"], title="Вход в систему")
        rest = await _rest(client, login, alice, "/specs/progress")
        as_user(alice)
        mcp = await m.spec_progress()
    doc = {"path": "product/login", "title": "Вход в систему", "kind": "page", "status": None}
    assert rest["items"] == [{"label": "spec:login", "closed": 0, "total": 1, "docs": [doc]}]
    # MCP: the same rows, the page title wrapped as untrusted data (people wrote it)
    title = mcp["items"][0]["docs"][0]["title"]
    assert _unwrap(title) == "Вход в систему"
    mcp["items"][0]["docs"][0]["title"] = _unwrap(title)
    assert mcp == rest


async def test_plain_pages_come_first_then_adrs_each_by_path(lead, alice):
    with _travel(FRIDAY):
        await _ticket(alice, "t", status="TODO", labels=["spec:login"])
        await _doc(lead, "product/adr-login", labels=["spec:login"], status="accepted")
        await _doc(lead, "product/z-login", labels=["spec:login"])
        await _doc(lead, "product/a-login", labels=["spec:login", "spec:other"])
        rows = await _specs(alice)
    by_label = {r.label: r for r in rows}
    assert [(d.path, d.kind, d.status) for d in by_label["spec:login"].docs] == [
        ("product/a-login", "page", None),
        ("product/z-login", "page", None),
        ("product/adr-login", "adr", "accepted"),
    ]
    assert [d.path for d in by_label["spec:other"].docs] == ["product/a-login"]


async def test_a_label_only_pages_carry_is_a_zero_row_sorted_last(lead, alice):
    with _travel(FRIDAY):
        await _ticket(alice, "done", status="DONE", labels=["spec:auth"])
        await _ticket(alice, "open", status="TODO", labels=["spec:login"])
        await _doc(lead, "product/payments", labels=["spec:payments"], title="Payments")
        rows = await _specs(alice)
    assert [(r.label, r.closed, r.total, [d.path for d in r.docs]) for r in rows] == [
        ("spec:login", 0, 1, []),
        ("spec:auth", 1, 1, []),
        ("spec:payments", 0, 0, ["product/payments"]),
    ]


async def test_an_archived_page_is_not_listed(lead, alice):
    with _travel(FRIDAY):
        await _ticket(alice, "t", status="TODO", labels=["spec:login"])
        await _doc(lead, "product/login", labels=["spec:login"])
        old = await _doc(lead, "product/login-old", labels=["spec:login"])
        gone = await _doc(lead, "product/gone", labels=["spec:gone"])
        await _archive(lead, old)
        await _archive(lead, gone)
        rows = await _specs(alice)
    assert [(r.label, [d.path for d in r.docs]) for r in rows] == [
        ("spec:login", ["product/login"])
    ]


async def test_lead_only_pages_reach_the_lead_only(client, lead, alice, login, as_user):
    """D-19: the docs rows go through `visible_clause`. A label only lead-only pages carry is no
    row at all for a member; on a label with tickets the member sees only the team page."""
    with _travel(FRIDAY):
        await _ticket(alice, "t", status="TODO", labels=["spec:login"])
        await _doc(lead, "product/login", labels=["spec:login"], title="Login")
        await _doc(lead, "lead/login-notes", labels=["spec:login"], visibility="lead")
        await _doc(lead, "lead/plan", labels=["spec:secret-plan"], visibility="lead")
        member_rest = await _rest(client, login, alice, "/specs/progress")
        as_user(alice)
        member_mcp = await m.spec_progress()
        lead_rest = await _rest(client, login, lead, "/specs/progress")
        as_user(lead)
        lead_mcp = await m.spec_progress()

    def _paths(body: dict) -> list[tuple[str, list[str]]]:
        return [(r["label"], [d["path"] for d in r["docs"]]) for r in body["items"]]

    assert _paths(member_rest) == _paths(member_mcp) == [("spec:login", ["product/login"])]
    assert (
        _paths(lead_rest)
        == _paths(lead_mcp)
        == [
            ("spec:login", ["lead/login-notes", "product/login"]),
            ("spec:secret-plan", ["lead/plan"]),
        ]
    )
