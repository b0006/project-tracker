"""Generated doc pages (Phase 11, 11-03: D-04, D-09, D-11, D-12, DBV-04).

The database schema page is one more `doc_pages` row with `source = 'generated'`, written only by
`docs_service.write_generated_page`. Members read it like any page; every write path refuses it.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.core.errors import ConflictError, UnprocessableError
from src.models import DocPage, DocPageVersion
from src.services import docs_service

BASE = "/api/v1/docs"
PATH = "generated/db-schema"
TITLE = "Database schema (planktonic)"
SHA1 = "0123456789abcdef0123456789abcdef01234567"
SHA2 = "89abcdef0123456789abcdef0123456789abcdef"
BODY = (
    "# Database schema (planktonic)\n\n"
    "Generated from the product's schema. zebradiagram\n\n"
    "## Diagram\n\nerDiagram here.\n\n"
    "## Models\n\n### User\n\nThe user table.\n"
)
NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)


async def write_page(
    *,
    body: str = BODY,
    title: str = TITLE,
    sha: str = SHA1,
    path: str = PATH,
    now: datetime = NOW,
) -> str:
    """Write the generated page through the one writer and commit (tests own commits)."""
    async with SessionLocal() as db:
        outcome = await docs_service.write_generated_page(
            db, path=path, title=title, body_md=body, source_ref=sha, now=now
        )
        await db.commit()
    return outcome


async def _page_row(path: str = PATH) -> DocPage:
    async with SessionLocal() as db:
        return (await db.execute(select(DocPage).where(DocPage.path == path))).scalar_one()


async def _versions(page_id: int) -> list[DocPageVersion]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(DocPageVersion)
            .where(DocPageVersion.page_id == page_id)
            .order_by(DocPageVersion.version)
        )
        return list(rows.scalars())


# ── Task 1: the tracer and the writer ────────────────────────────────────────


async def test_tracer_generated_page_is_read_only_on_rest(
    client: AsyncClient, lead_auth, member_auth
):
    assert await write_page() == "created"

    r = await client.get(f"{BASE}/pages/by-path/{PATH}", headers=member_auth)
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["source"] == "generated"
    assert page["visibility"] == "team"
    assert page["kind"] == "page"
    assert page["title"] == TITLE
    assert page["body_md"] == BODY
    assert page["version"] == 1
    assert page["revision"] == 1
    assert page["author"] is None
    assert page["archived"] is False
    anchors = {s["anchor"] for s in page["sections"]}
    assert {"diagram", "models", "user"} <= anchors

    put = {"revision": page["revision"], "body_md": "Overwritten."}
    r = await client.put(f"{BASE}/pages/{page['id']}", json=put, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json() == {
        "detail": docs_service.GENERATED_READ_ONLY_DETAIL,
        "code": "doc_read_only",
    }
    assert "generated" in r.json()["detail"]

    r = await client.put(f"{BASE}/pages/{page['id']}", json=put, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"

    # Nothing was written by the refused saves.
    assert len(await _versions(page["id"])) == 1


async def test_writer_created_unchanged_updated():
    assert await write_page() == "created"
    row = await _page_row()
    assert (row.source, row.visibility, row.kind) == ("generated", "team", "page")
    assert (row.current_version, row.revision) == (1, 1)
    assert row.created_by is None and row.updated_by is None
    [v1] = await _versions(row.id)
    assert v1.author_id is None
    assert v1.source_ref == SHA1
    assert v1.change_note is None

    # The same title and body write nothing (even with a new sha: the content is what counts).
    assert await write_page(sha=SHA2) == "unchanged"
    row = await _page_row()
    assert (row.current_version, row.revision) == (1, 1)
    assert len(await _versions(row.id)) == 1

    new_body = BODY.replace("The user table.", "The user table, with roles.")
    assert await write_page(body=new_body, sha=SHA2) == "updated"
    row = await _page_row()
    assert (row.current_version, row.revision) == (2, 2)
    versions = await _versions(row.id)
    assert [v.version for v in versions] == [1, 2]
    assert versions[1].source_ref == SHA2
    assert versions[1].body_md == new_body
    assert versions[1].author_id is None

    # A new title alone is a change too.
    assert await write_page(body=new_body, title="Database schema (local file)") == "updated"
    row = await _page_row()
    assert row.title == "Database schema (local file)"
    assert (row.current_version, row.revision) == (3, 3)


async def test_writer_unarchives_an_archived_generated_page():
    await write_page()
    async with SessionLocal() as db:
        row = (await db.execute(select(DocPage).where(DocPage.path == PATH))).scalar_one()
        row.archived_at = NOW  # as a downgrade and re-upgrade would leave it
        await db.commit()
    assert await write_page() == "updated"
    row = await _page_row()
    assert row.archived_at is None
    assert (row.current_version, row.revision) == (1, 2)  # no new version, one revision bump
    assert len(await _versions(row.id)) == 1


async def test_writer_never_overwrites_a_team_page():
    # A team page at a generated path can only exist from before the root was reserved; the
    # writer refuses it rather than taking it over.
    async with SessionLocal() as db:
        db.add(
            DocPage(
                path=PATH,
                title="Lead notes",
                source="team",
                visibility="lead",
                spec_labels=[],
                created_at=NOW,
                updated_at=NOW,
            )
        )
        await db.commit()
    async with SessionLocal() as db:
        with pytest.raises(ConflictError) as e:
            await docs_service.write_generated_page(
                db, path=PATH, title=TITLE, body_md=BODY, source_ref=SHA1, now=NOW
            )
        assert e.value.code == "doc_path_taken"
    row = await _page_row()
    assert (row.source, row.title, row.visibility) == ("team", "Lead notes", "lead")


async def test_writer_refuses_a_path_outside_the_generated_root():
    for path in ("product/db-schema", "generated", "Generated/x", "tracker/db-schema"):
        async with SessionLocal() as db:
            with pytest.raises(ValueError):
                await docs_service.write_generated_page(
                    db, path=path, title=TITLE, body_md=BODY, source_ref=SHA1, now=NOW
                )


async def test_writer_caps_the_body_and_cuts_title_and_source_ref():
    async with SessionLocal() as db:
        with pytest.raises(UnprocessableError) as e:
            await docs_service.write_generated_page(
                db,
                path=PATH,
                title=TITLE,
                body_md="x" * (docs_service.GENERATED_BODY_MAX + 1),
                source_ref=SHA1,
                now=NOW,
            )
        assert e.value.code == "doc_too_long"
    assert await write_page(title="T" * 300, sha="a" * 100) == "created"
    row = await _page_row()
    assert len(row.title) == docs_service.TITLE_MAX
    [v1] = await _versions(row.id)
    assert v1.source_ref == "a" * 64
