"""Docs reads over REST after a repo sync (Phase 5, 05-01: D-01, D-03, D-07, D-08, D-19, DOCS-01).

The expected pages and headings are computed from the files on disk with the same glob and the
same parser, never hardcoded, so a new ADR or a doc edit never breaks these tests.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient
from markdown_it import MarkdownIt
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from src.core import doc_outline
from src.core.db import SessionLocal
from src.models import DocPage, DocPageVersion, User
from src.services import docs_service

REPO = Path(__file__).resolve().parents[3]
BASE = "/api/v1/docs"


async def _sync() -> docs_service.SyncResult:
    async with SessionLocal() as db:
        result = await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()
        return result


@pytest.fixture
async def synced(_truncate) -> docs_service.SyncResult:
    return await _sync()


def _adr_stems() -> list[str]:
    return sorted(p.name[:-3] for p in REPO.glob(doc_outline.ADR_GLOB))


def _md_headings(path: Path) -> list[tuple[int, str]]:
    """h1-h4 headings as markdown-it-py sees them (text children only), for comparison."""
    md = MarkdownIt("commonmark").enable("table").enable("strikethrough")
    tokens = md.parse(path.read_text(encoding="utf-8"))
    out = []
    for i, t in enumerate(tokens):
        if t.type == "heading_open" and int(t.tag[1]) <= 4:
            inline = tokens[i + 1]
            text = "".join(
                c.content for c in inline.children or [] if c.type in ("text", "code_inline")
            )
            out.append((int(t.tag[1]), text))
    return out


async def test_member_reads_the_architecture_page(client: AsyncClient, synced, member_auth):
    r = await client.get(f"{BASE}/pages/by-path/tracker/architecture", headers=member_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "repo"
    assert body["kind"] == "page"
    assert body["visibility"] == "team"
    assert body["title"] == "Architecture: Project Tracker"
    assert body["version"] == 1
    assert body["author"] is None
    assert body["archived"] is False
    by_anchor = {s["anchor"]: s for s in body["sections"]}
    assert by_anchor["data-model"]["level"] == 2
    assert by_anchor["deviations"]["level"] == 2
    assert by_anchor["data-model"]["heading"] == "Data model"
    assert all(1 <= s["level"] <= 4 for s in body["sections"])
    assert "## Data model" in body["body_md"]


async def test_tree_lists_every_repo_doc_at_its_fixed_path(
    client: AsyncClient, synced, member_auth
):
    r = await client.get(f"{BASE}/tree", headers=member_auth)
    assert r.status_code == 200, r.text
    rows = r.json()["pages"]
    expected = set(doc_outline.FIXED_BUNDLE.values()) | {
        f"tracker/adr/{stem}" for stem in _adr_stems()
    }
    assert {row["path"] for row in rows} == expected
    assert "tracker/adr/README" not in {row["path"] for row in rows}
    assert [row["path"] for row in rows] == sorted(row["path"] for row in rows)
    assert {row["source"] for row in rows} == {"repo"}
    assert set(rows[0]) == {
        "path",
        "title",
        "source",
        "kind",
        "status",
        "visibility",
        "spec_labels",
        "position",
    }
    kinds = {row["path"]: row["kind"] for row in rows}
    assert kinds["conventions/frontend"] == "page"
    assert all(kinds[f"tracker/adr/{s}"] == "adr" for s in _adr_stems())


async def test_fenced_hash_lines_are_not_sections(client: AsyncClient, synced, member_auth):
    source = REPO / "docs/pattern-library/backend-and-infra.md"
    r = await client.get(f"{BASE}/pages/by-path/conventions/backend-and-infra", headers=member_auth)
    assert r.status_code == 200, r.text
    got = [(s["level"], s["heading"]) for s in r.json()["sections"]]
    assert got == _md_headings(source)

    fenced, inside = set(), False
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            inside = not inside
        elif inside and line.lstrip().startswith("#"):
            fenced.add(line.lstrip().lstrip("#").strip())
    assert fenced, "the fixture file is expected to hold fenced '#' lines"
    assert not fenced & {heading for _, heading in got}


async def test_second_sync_writes_no_version_and_rebuilds_sections(synced):
    async with SessionLocal() as db:
        versions = (await db.execute(select(func.count(DocPageVersion.id)))).scalar_one()
    second = await _sync()
    assert second.created == 0
    assert second.updated == 0
    assert second.unchanged == synced.created
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count(DocPageVersion.id)))).scalar_one() == versions
        page = (
            await db.execute(select(DocPage).where(DocPage.path == "tracker/architecture"))
        ).scalar_one()
        assert page.current_version == 1
        assert page.revision == 1


async def test_unknown_path_is_404_and_malformed_path_is_422(
    client: AsyncClient, synced, member_auth
):
    r = await client.get(f"{BASE}/pages/by-path/product/nothing-here", headers=member_auth)
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"
    for bad in ("Tracker/x", "a/b/c/d/e", "tracker//x", "tracker/x_y"):
        r = await client.get(f"{BASE}/pages/by-path/{bad}", headers=member_auth)
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["code"] == "invalid_doc_path"


async def test_docs_routes_need_a_token(client: AsyncClient, synced):
    assert (await client.get(f"{BASE}/tree")).status_code == 401
    assert (await client.get(f"{BASE}/pages/by-path/tracker/architecture")).status_code == 401


async def _insert_lead_page() -> None:
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        page = DocPage(
            path="lead/teamlead-memo",
            title="Памятка тимлида",
            source="team",
            visibility="lead",
            spec_labels=[],
            current_version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(page)
        await db.flush()
        db.add(
            DocPageVersion(
                page_id=page.id,
                version=1,
                title=page.title,
                body_md="# Памятка тимлида\n\nТолько для лидов.\n",  # noqa: RUF001
                visibility="lead",
                spec_labels=[],
                created_at=now,
            )
        )
        await db.commit()


async def test_lead_page_is_hidden_from_members(
    client: AsyncClient, synced, lead: User, lead_auth, member_auth
):
    await _insert_lead_page()
    path = "lead/teamlead-memo"

    lead_tree = (await client.get(f"{BASE}/tree", headers=lead_auth)).json()["pages"]
    assert {"path": path, "visibility": "lead"}.items() <= next(
        row for row in lead_tree if row["path"] == path
    ).items()
    r = await client.get(f"{BASE}/pages/by-path/{path}", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json()["title"] == "Памятка тимлида"
    assert r.json()["visibility"] == "lead"

    member_tree = (await client.get(f"{BASE}/tree", headers=member_auth)).json()["pages"]
    assert path not in {row["path"] for row in member_tree}
    hidden = await client.get(f"{BASE}/pages/by-path/{path}", headers=member_auth)
    missing = await client.get(f"{BASE}/pages/by-path/lead/no-such-memo", headers=member_auth)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()


async def test_a_repo_page_can_never_be_lead_only(synced):
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        db.add(
            DocPage(
                path="guides/secret",
                title="Secret",
                source="repo",
                visibility="lead",
                spec_labels=[],
                created_at=now,
                updated_at=now,
            )
        )
        with pytest.raises(IntegrityError, match=r"ck_doc_pages_repo_visibility|CHECK"):
            await db.flush()
        await db.rollback()


def test_read_bundle_stays_inside_the_root(tmp_path: Path):
    (tmp_path / "docs/adr").mkdir(parents=True)
    outside = tmp_path.parent / f"{tmp_path.name}-outside.md"
    outside.write_text("# Outside\n", encoding="utf-8")
    (tmp_path / "docs/ARCHITECTURE.md").symlink_to(outside)
    (tmp_path / "docs/adr/0001-kept.md").write_text("## Context\n", encoding="utf-8")
    (tmp_path / "docs/adr/README.md").write_text("# Index\n", encoding="utf-8")
    files = doc_outline.read_bundle(tmp_path)
    assert [(f.relpath, f.path) for f in files] == [
        ("docs/adr/0001-kept.md", "tracker/adr/0001-kept")
    ]
