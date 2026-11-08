"""Ticket doc links (Phase 5, 05-10: D-09, D-19, DOCS-01).

A `/docs/<path>#<anchor>` link in a ticket's description or comments is resolved on single-ticket
reads (GET and PATCH) into `doc_links`; list rows keep them empty.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from src.core.db import SessionLocal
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
