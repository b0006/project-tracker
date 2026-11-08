"""Team-page writes over REST (Phase 5, 05-07: D-01, D-03, D-05, D-07, D-14, D-19, D-20,
DOCS-02, DOCS-04).

A lead creates and saves team pages; every save is a version with its author; stale saves are
409 `stale_doc`; history can be listed, read and restored; repo pages refuse every write; a lead
page is 404 for a member on every read, and member writes are 403 before any lookup.
"""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import DocPageVersion

BASE = "/api/v1/docs"

LOGIN_BODY = "Intro text.\n\n## Flow\n\nThe user signs in.\n"


async def _create(client: AsyncClient, auth: dict, **body) -> dict:
    payload = {"path": "product/login", "title": "Login flow", "body_md": LOGIN_BODY, **body}
    r = await client.post(f"{BASE}/pages", json=payload, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _get(client: AsyncClient, auth: dict, path: str):
    return await client.get(f"{BASE}/pages/by-path/{path}", headers=auth)


async def _version_count(page_id: int) -> int:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(func.count())
                .select_from(DocPageVersion)
                .where(DocPageVersion.page_id == page_id)
            )
        ).scalar_one()


# ── Create (Task 1) ──────────────────────────────────────────────────────────


async def test_lead_creates_a_product_page_and_a_member_reads_version_1(
    client: AsyncClient, lead, lead_auth, member_auth
):
    created = await _create(client, lead_auth)
    assert created["path"] == "product/login"
    assert created["source"] == "team"
    assert created["kind"] == "page"
    assert created["version"] == 1
    assert created["revision"] == 1

    r = await _get(client, member_auth, "product/login")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == created["id"]
    assert body["title"] == "Login flow"
    assert body["source"] == "team"
    assert body["visibility"] == "team"
    assert body["version"] == 1
    assert body["author"] == {"id": lead.id, "username": "lead", "name": "Lead"}
    assert body["body_md"] == LOGIN_BODY
    assert "flow" in {s["anchor"] for s in body["sections"]}
    assert body["archived"] is False
    assert await _version_count(created["id"]) == 1

    tree = await client.get(f"{BASE}/tree", headers=member_auth)
    assert "product/login" in {row["path"] for row in tree.json()["pages"]}


async def test_member_cannot_create_a_page(client: AsyncClient, member_auth):
    r = await client.post(
        f"{BASE}/pages",
        json={"path": "product/login", "title": "Login flow", "body_md": "x"},
        headers=member_auth,
    )
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_a_taken_path_is_409(client: AsyncClient, lead_auth):
    await _create(client, lead_auth)
    r = await client.post(
        f"{BASE}/pages",
        json={"path": "product/login", "title": "Again", "body_md": "y"},
        headers=lead_auth,
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "doc_path_taken"


async def test_repo_roots_and_bad_paths_are_422(client: AsyncClient, lead_auth):
    for path in ("conventions/x", "tracker/x", "guides/x", "Product/x", "a/b/c/d/e", "product/"):
        r = await client.post(
            f"{BASE}/pages", json={"path": path, "title": "T", "body_md": "x"}, headers=lead_auth
        )
        assert r.status_code == 422, (path, r.text)
        assert r.json()["code"] == "invalid_doc_path", path


async def test_project_and_lead_roots_take_cyrillic_pages_as_written(
    client: AsyncClient, lead_auth, member_auth
):
    # The D-20 seed titles mix Cyrillic, Latin and an en dash on purpose (RUF001).
    title = "3 поток. ТЗ – Аналог Slack"  # noqa: RUF001
    body = "# Техническое задание\n\n## Цели\n\nСделать аналог «Slack» за три недели.\n"  # noqa: RUF001
    await _create(client, lead_auth, path="project/tz", title=title, body_md=body)
    r = await _get(client, member_auth, "project/tz")
    assert r.status_code == 200, r.text
    assert r.json()["title"] == title
    assert r.json()["body_md"] == body
    assert "цели" in {s["anchor"] for s in r.json()["sections"]}

    memo = await _create(
        client,
        lead_auth,
        path="lead/teamlead-memo",
        title="Памятка тимлида",
        body_md="Только для лидов.\n",
        visibility="lead",
    )
    assert memo["visibility"] == "lead"
    r = await _get(client, lead_auth, "lead/teamlead-memo")
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Памятка тимлида"
    r = await _get(client, member_auth, "lead/teamlead-memo")
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
