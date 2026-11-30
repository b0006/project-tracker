"""Ticket doc links (Phase 5, 05-10: D-09, D-19, DOCS-01).

A `/docs/<path>#<anchor>` link in a ticket's description or comments is resolved on single-ticket
reads (GET and PATCH) into `doc_links`; list rows keep them empty.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import User
from src.services import docs_service

REPO = Path(__file__).resolve().parents[3]
TICKETS = "/api/v1/tickets"


@pytest.fixture
async def synced(_truncate) -> None:
    async with SessionLocal() as db:
        await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()


async def _ticket(client: AsyncClient, auth: dict, body_md: str = "") -> dict:
    r = await client.post(
        TICKETS, json={"title": "Linked", "area": "QA", "body_md": body_md}, headers=auth
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _links(client: AsyncClient, auth: dict, key: str) -> list[dict]:
    r = await client.get(f"{TICKETS}/{key}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["doc_links"]


DATA_MODEL = {
    "path": "tracker/architecture",
    "anchor": "data-model",
    "page_title": "Architecture: Project Tracker",
    "section_heading": "Data model",
    "exists": True,
}


async def test_a_description_link_resolves_to_its_page_and_section(
    client: AsyncClient, synced, member_auth
):
    t = await _ticket(
        client, member_auth, "Follow [the data model](/docs/tracker/architecture#data-model)."
    )
    assert await _links(client, member_auth, t["key"]) == [DATA_MODEL]


async def test_the_patch_response_carries_the_links(client: AsyncClient, synced, member_auth):
    t = await _ticket(client, member_auth)
    r = await client.patch(
        f"{TICKETS}/{t['key']}",
        json={"body_md": "See /docs/tracker/architecture#data-model"},
        headers=member_auth,
    )
    assert r.status_code == 200, r.text
    assert r.json()["doc_links"] == [DATA_MODEL]


async def test_list_rows_keep_doc_links_empty(client: AsyncClient, synced, member_auth):
    await _ticket(client, member_auth, "/docs/tracker/architecture#data-model")
    r = await client.get(TICKETS, headers=member_auth)
    assert r.status_code == 200, r.text
    rows = r.json()["items"]
    assert rows
    assert all(row["doc_links"] == [] for row in rows)


async def test_a_ticket_without_links_has_none(client: AsyncClient, synced, member_auth):
    t = await _ticket(client, member_auth, "Nothing to read here.")
    assert await _links(client, member_auth, t["key"]) == []


# ── Stale, hidden, encoded and foreign links (Task 2) ────────────────────────

MCP_ANCHOR = "1-получите-личный-токен"
MCP_HEADING = "1. Получите личный токен"


async def _team_page(client: AsyncClient, lead_auth: dict, **body) -> dict:
    payload = {"title": "Login flow", "body_md": "Intro.\n\n## Flow\n\nSteps.\n", **body}
    r = await client.post("/api/v1/docs/pages", json=payload, headers=lead_auth)
    assert r.status_code == 201, r.text
    return r.json()


async def test_an_absolute_link_on_the_ui_host_with_an_encoded_cyrillic_anchor_resolves(
    client: AsyncClient, synced, member_auth, monkeypatch
):
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", "https://ulbi.soadap.com/")
    encoded = quote(MCP_ANCHOR)
    t = await _ticket(
        client, member_auth, f"Setup: https://ulbi.soadap.com/docs/guides/mcp-setup#{encoded}"
    )
    [link] = await _links(client, member_auth, t["key"])
    assert link["path"] == "guides/mcp-setup"
    assert link["anchor"] == MCP_ANCHOR
    assert link["section_heading"] == MCP_HEADING
    assert link["exists"] is True


async def test_a_missing_section_keeps_the_page_title_and_a_missing_page_has_none(
    client: AsyncClient, synced, member_auth
):
    t = await _ticket(client, member_auth, "/docs/tracker/architecture#gone and /docs/product/nope")
    assert await _links(client, member_auth, t["key"]) == [
        {
            "path": "tracker/architecture",
            "anchor": "gone",
            "page_title": "Architecture: Project Tracker",
            "section_heading": None,
            "exists": False,
        },
        {
            "path": "product/nope",
            "anchor": None,
            "page_title": None,
            "section_heading": None,
            "exists": False,
        },
    ]


async def test_a_lead_only_page_is_missing_for_a_member_and_titled_for_the_lead(
    client: AsyncClient, lead_auth, member_auth
):
    await _team_page(
        client, lead_auth, path="lead/teamlead-memo", title="Памятка тимлида", visibility="lead"
    )
    t = await _ticket(client, member_auth, "See /docs/lead/teamlead-memo#flow")
    assert await _links(client, lead_auth, t["key"]) == [
        {
            "path": "lead/teamlead-memo",
            "anchor": "flow",
            "page_title": "Памятка тимлида",
            "section_heading": "Flow",
            "exists": True,
        }
    ]
    assert await _links(client, member_auth, t["key"]) == [
        {
            "path": "lead/teamlead-memo",
            "anchor": "flow",
            "page_title": None,
            "section_heading": None,
            "exists": False,
        }
    ]


async def test_an_archived_page_still_exists(client: AsyncClient, lead_auth, member_auth):
    page = await _team_page(client, lead_auth, path="product/login")
    r = await client.post(f"/api/v1/docs/pages/{page['id']}/archive", headers=lead_auth)
    assert r.status_code == 200, r.text
    t = await _ticket(client, member_auth, "/docs/product/login#flow")
    [link] = await _links(client, member_auth, t["key"])
    assert link["exists"] is True
    assert link["page_title"] == "Login flow"
    assert link["section_heading"] == "Flow"


async def test_links_are_deduplicated_in_order_description_first(
    client: AsyncClient, synced, member_auth
):
    t = await _ticket(
        client,
        member_auth,
        "/docs/tracker/architecture#data-model then /docs/tracker/architecture#data-model "
        "and (/docs/conventions/frontend)",
    )
    r = await client.post(
        f"{TICKETS}/{t['key']}/comments",
        json={
            "body_md": "[again](/docs/tracker/architecture#data-model) and /docs/guides/mcp-setup"
        },
        headers=member_auth,
    )
    assert r.status_code == 201, r.text
    links = await _links(client, member_auth, t["key"])
    assert [(x["path"], x["anchor"]) for x in links] == [
        ("tracker/architecture", "data-model"),
        ("conventions/frontend", None),
        ("guides/mcp-setup", None),
    ]


async def test_comments_come_oldest_first_and_at_most_twenty_links_are_kept(
    client: AsyncClient, member_auth
):
    t = await _ticket(client, member_auth, " ".join(f"/docs/product/p{i}" for i in range(15)))
    for body in (
        "/docs/product/c1 /docs/product/c2",
        "/docs/product/c3 /docs/product/c4",
        " ".join(f"/docs/product/c{i}" for i in range(5, 11)),
    ):
        r = await client.post(
            f"{TICKETS}/{t['key']}/comments", json={"body_md": body}, headers=member_auth
        )
        assert r.status_code == 201, r.text
    links = await _links(client, member_auth, t["key"])
    assert len(links) == docs_service.DOC_LINK_LIMIT == 20
    assert [x["path"] for x in links] == [f"product/p{i}" for i in range(15)] + [
        f"product/c{i}" for i in range(1, 6)
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://evil.example/docs/x", []),
        ("foo/docs/x", []),
        ("/docs/a/b/c/d/e", []),
        ("/docs/x/", [("x", None)]),
        ("/docs/a/b/c/d", [("a/b/c/d", None)]),
        ("see /docs/tracker/architecture#data-model.", [("tracker/architecture", "data-model")]),
        ("`/docs/x#y`", []),
        ("/docs/x#", [("x", None)]),
        ("/docs/Tracker/x", []),
        ("/docs/_new", []),
        ("<http://localhost:5173/docs/x#y>", [("x", "y")]),
    ],
)
def test_extraction_rules(text, expected, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", "http://localhost:5173")
    got = docs_service.extract_doc_links([text])
    assert [(r.path, r.anchor) for r in got] == expected


def test_only_the_configured_host_counts_as_absolute(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", "https://ulbi.soadap.com")
    assert docs_service.extract_doc_links(["http://localhost:5173/docs/x"]) == []
    got = docs_service.extract_doc_links(["https://ulbi.soadap.com/docs/x"])
    assert [(r.path, r.anchor) for r in got] == [("x", None)]


def test_a_former_ui_origin_still_counts_after_a_domain_move(monkeypatch):
    """2026-11-30: the tracker moved to tracker.planktonic.app. Ticket text written before links
    docs on https://ulbi.soadap.com; with that origin in PUBLIC_UI_FORMER_URLS it still counts,
    for both the Docs card and "Linked from"; any other host still does not."""
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", "https://tracker.planktonic.app")
    monkeypatch.setattr(settings, "PUBLIC_UI_FORMER_URLS", " https://ulbi.soadap.com/ ,")
    texts = [
        "old https://ulbi.soadap.com/docs/a#x, new https://tracker.planktonic.app/docs/b "
        "and https://evil.example/docs/c"
    ]
    got = docs_service.extract_doc_links(texts)
    assert [(r.path, r.anchor) for r in got] == [("a", "x"), ("b", None)]
    assert docs_service._links_to(texts, "a") and not docs_service._links_to(texts, "c")
    monkeypatch.setattr(settings, "PUBLIC_UI_FORMER_URLS", "")
    assert [r.path for r in docs_service.extract_doc_links(texts)] == ["b"]


# ── Linked from tickets (05-11 Task 3: D-09, D-19) ───────────────────────────


async def _backlinks(client: AsyncClient, auth: dict, page_id: int):
    return await client.get(f"/api/v1/docs/pages/{page_id}/linked-from", headers=auth)


async def _comment(client: AsyncClient, auth: dict, key: str, body_md: str) -> None:
    r = await client.post(f"{TICKETS}/{key}/comments", json={"body_md": body_md}, headers=auth)
    assert r.status_code == 201, r.text


async def test_linked_from_lists_description_and_comment_links_but_not_a_longer_path(
    client: AsyncClient, lead_auth, member_auth
):
    page = await _team_page(client, lead_auth, path="product/login")
    await _team_page(client, lead_auth, path="product/login-flow", title="Login flow 2")
    by_body = await _ticket(client, member_auth, "Read [the flow](/docs/product/login#flow).")
    by_comment = await _ticket(client, member_auth, "Nothing here.")
    await _comment(client, member_auth, by_comment["key"], "See /docs/product/login")
    near_miss = await _ticket(client, member_auth, "Only /docs/product/login-flow here.")
    await _comment(client, member_auth, near_miss["key"], "and /docs/product/login-flow#flow")
    await _ticket(
        client, member_auth, "Capitals /docs/Product/login and code `/docs/product/login`"
    )

    r = await _backlinks(client, member_auth, page["id"])
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert {i["id"] for i in items} == {by_body["id"], by_comment["id"]}
    row = next(i for i in items if i["id"] == by_body["id"])
    assert row == {"id": by_body["id"], "key": by_body["key"], "title": "Linked"}


async def test_an_absolute_link_on_the_ui_host_counts(
    client: AsyncClient, lead_auth, member_auth, monkeypatch
):
    monkeypatch.setattr(settings, "PUBLIC_UI_URL", "https://ulbi.soadap.com/")
    page = await _team_page(client, lead_auth, path="product/login")
    t = await _ticket(client, member_auth, "https://ulbi.soadap.com/docs/product/login#flow")
    await _ticket(client, member_auth, "https://evil.example/docs/product/login")
    items = (await _backlinks(client, member_auth, page["id"])).json()["items"]
    assert [i["id"] for i in items] == [t["id"]]


async def test_linked_from_is_newest_first_and_at_most_twenty(
    client: AsyncClient, lead_auth, member_auth
):
    page = await _team_page(client, lead_auth, path="product/login")
    tickets = [await _ticket(client, member_auth, "/docs/product/login") for _ in range(22)]
    # Touch the oldest one: it becomes the newest.
    r = await client.patch(
        f"{TICKETS}/{tickets[0]['key']}", json={"title": "Touched"}, headers=member_auth
    )
    assert r.status_code == 200, r.text
    items = (await _backlinks(client, member_auth, page["id"])).json()["items"]
    assert len(items) == docs_service.DOC_LINK_LIMIT == 20
    assert [i["id"] for i in items] == [tickets[0]["id"]] + [t["id"] for t in reversed(tickets[3:])]
    assert items[0]["title"] == "Touched"


async def test_a_page_nobody_links_has_no_backlinks(client: AsyncClient, lead_auth, member_auth):
    page = await _team_page(client, lead_auth, path="product/login")
    await _ticket(client, member_auth, "No links.")
    assert (await _backlinks(client, member_auth, page["id"])).json() == {"items": []}


async def test_a_lead_only_page_hides_its_backlinks_from_members(
    client: AsyncClient, lead_auth, member_auth
):
    page = await _team_page(client, lead_auth, path="lead/plan", visibility="lead")
    t = await _ticket(client, member_auth, "/docs/lead/plan")
    missing = await _backlinks(client, member_auth, 999_999)
    r = await _backlinks(client, member_auth, page["id"])
    assert r.status_code == 404, r.text
    assert r.json() == missing.json()
    lead_items = (await _backlinks(client, lead_auth, page["id"])).json()["items"]
    assert [i["id"] for i in lead_items] == [t["id"]]


async def test_linked_from_reads_candidates_in_bounded_batches(
    client: AsyncClient, lead_auth, member_auth, member
):
    """WR-04: candidates come in SQL-limited batches (`limit * 5`), so near misses newer than
    every real link (a common prefix) push the real ones into a later batch, never out of the
    result, and a comment link is confirmed from the comments only when the body does not."""
    page = await _team_page(client, lead_auth, path="product/login")
    real_body = await _ticket(client, member_auth, "/docs/product/login")
    real_comment = await _ticket(client, member_auth, "/docs/product/login-flow")
    await _comment(client, member_auth, real_comment["key"], "and /docs/product/login#flow")
    for _ in range(12):
        await _ticket(client, member_auth, "/docs/product/login-flow")
    async with SessionLocal() as db:
        actor = await db.get(User, member.id)
        got = await docs_service.list_backlinks(db, actor=actor, page_id=page["id"], limit=2)
        assert [b.id for b in got] == [real_comment["id"], real_body["id"]]
        one = await docs_service.list_backlinks(db, actor=actor, page_id=page["id"], limit=1)
        assert [b.id for b in one] == [real_comment["id"]]
