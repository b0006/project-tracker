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
from src.models import DocPage, DocPageVersion, DocSection, User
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


# ── ADR status and supersede links (D-03, D-14) ───────────────────────────────

ADR_0006 = "tracker/adr/0006-migrations-in-api-container-command"
ADR_0016 = "tracker/adr/0016-worker-container-and-migrate-one-shot"


def _front_title(path: Path) -> str:
    # An independent reading of the front matter: the `title:` line inside the leading block.
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---", path
    block = lines[1 : lines.index("---", 1)]
    return next(line.split(":", 1)[1].strip() for line in block if line.startswith("title:"))


async def test_adr_0006_is_superseded_by_0016_both_ways(client: AsyncClient, synced, member_auth):
    r = await client.get(f"{BASE}/pages/by-path/{ADR_0006}", headers=member_auth)
    assert r.status_code == 200, r.text
    old = r.json()
    assert old["kind"] == "adr"
    assert old["status"] == "superseded"
    assert old["superseded_by"] == {
        "path": ADR_0016,
        "title": _front_title(REPO / "docs/adr/0016-worker-container-and-migrate-one-shot.md"),
    }

    r = await client.get(f"{BASE}/pages/by-path/{ADR_0016}", headers=member_auth)
    new = r.json()
    assert new["status"] == "accepted"
    assert new["superseded_by"] is None
    assert new["supersedes"] == [{"path": ADR_0006, "title": old["title"]}]


async def test_every_adr_title_is_its_front_matter_title(client: AsyncClient, synced, member_auth):
    rows = (await client.get(f"{BASE}/tree", headers=member_auth)).json()["pages"]
    titles = {row["path"]: row["title"] for row in rows}
    statuses = {row["path"]: row["status"] for row in rows}
    for file in sorted(REPO.glob(doc_outline.ADR_GLOB)):
        path = f"tracker/adr/{file.name[:-3]}"
        assert titles[path] == _front_title(file), path
        assert statuses[path] in {"accepted", "proposed", "superseded"}, path


async def test_adr_front_matter_is_never_a_section(client: AsyncClient, synced, member_auth):
    async with SessionLocal() as db:
        headings = (
            await db.execute(
                select(DocSection.heading)
                .join(DocPage, DocPage.id == DocSection.page_id)
                .where(DocPage.kind == "adr")
            )
        ).scalars()
        stored = list(headings)
    assert stored
    for stem in _adr_stems():
        r = await client.get(f"{BASE}/pages/by-path/tracker/adr/{stem}", headers=member_auth)
        stored += [s["heading"] for s in r.json()["sections"]]
        assert not r.json()["body_md"].startswith("---"), stem
    assert not [h for h in stored if h.startswith(("id:", "deciders"))]


def test_adr_meta_parses_status_number_and_refuses_a_bogus_status():
    front, body = doc_outline.strip_front_matter(
        "---\nid: 0016\ntitle: T: with colon\nstatus: superseded by 0018\n---\n## Context\n"
    )
    assert front["id"] == "0016"
    assert front["title"] == "T: with colon"
    assert body == "## Context\n"
    meta = doc_outline.adr_meta("docs/adr/0016-x.md", front)
    assert meta == doc_outline.AdrMeta(
        number="0016", title="T: with colon", status="superseded", superseded_by_number="0018"
    )
    accepted = doc_outline.adr_meta("docs/adr/0007-y.md", {"title": "Y", "status": "accepted"})
    assert (accepted.number, accepted.status, accepted.superseded_by_number) == (
        "0007",
        "accepted",
        None,
    )
    with pytest.raises(ValueError, match=r"0009-z\.md"):
        doc_outline.adr_meta("docs/adr/0009-z.md", {"title": "Z", "status": "bogus"})
    assert doc_outline.repo_position("docs/adr/0016-x.md") == 16
    assert doc_outline.repo_position("docs/ARCHITECTURE.md") == list(
        doc_outline.FIXED_BUNDLE
    ).index("docs/ARCHITECTURE.md")


# ── Links between repo docs (D-17, gate decision "Links") ────────────────────


async def test_architecture_links_are_rewritten_on_read_not_in_history(
    client: AsyncClient, synced, member_auth
):
    assert "](adr/README.md)" in (REPO / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    r = await client.get(f"{BASE}/pages/by-path/tracker/architecture", headers=member_auth)
    body = r.json()["body_md"]
    assert "](/docs)" in body
    assert "adr/README.md)" not in body
    assert "](#deviations)" in body
    async with SessionLocal() as db:
        stored = (
            await db.execute(
                select(DocPageVersion.body_md)
                .join(DocPage, DocPage.id == DocPageVersion.page_id)
                .where(DocPage.path == "tracker/architecture")
            )
        ).scalar_one()
    assert "](adr/README.md)" in stored


async def test_adr_links_point_at_doc_pages(client: AsyncClient, synced, member_auth):
    r = await client.get(f"{BASE}/pages/by-path/{ADR_0006}", headers=member_auth)
    body = r.json()["body_md"]
    assert f"](/docs/{ADR_0016})" in body
    assert "](0016-worker-container-and-migrate-one-shot.md)" not in body


SRC = "docs/ARCHITECTURE.md"
BLOB = "https://github.com/ulbi-project-group-12/project-tracker/blob/main/"


def test_rewrite_links_leaves_code_and_external_links_alone():
    body = (
        "Code `[a](x.md)` and [real](https://example.com/x.md), [mail](mailto:a@b.c), "
        "[here](#data-model).\n\n```md\n[fenced](adr/0016-x.md)\n```\n"
    )
    assert doc_outline.rewrite_links(SRC, body) == body


def test_rewrite_links_maps_bundled_files_readme_and_fragments():
    body = (
        "[adr](adr/0016-x.md) [index](adr/README.md) "
        "[fe](pattern-library/frontend.md#2-fsd-structure) [mcp](../_docs/MCP-SETUP.md)\n"
    )
    assert doc_outline.rewrite_links(SRC, body) == (
        "[adr](/docs/tracker/adr/0016-x) [index](/docs) "
        "[fe](/docs/conventions/frontend#2-fsd-structure) [mcp](/docs/guides/mcp-setup)\n"
    )
    assert doc_outline.rewrite_links(SRC, "[a](adr/0016-x.md)", base="https://ulbi.example") == (
        "[a](https://ulbi.example/docs/tracker/adr/0016-x)"
    )


def test_rewrite_links_sends_other_repo_files_to_github_and_drops_escapes():
    body = "[compose](../deploy/compose.yml#L3) and [outside](../../CLAUDE.md) end\n"
    assert doc_outline.rewrite_links(SRC, body) == (
        f"[compose]({BLOB}deploy/compose.yml#L3) and outside end\n"
    )


def test_rewrite_links_keeps_titles_and_rewrites_reference_definitions():
    source = "docs/adr/0006-migrations-in-api-container-command.md"
    body = '[t](0016-x.md "Worker") and [ref][r]\n\n[r]: 0017-y.md\n'
    assert doc_outline.rewrite_links(source, body) == (
        '[t](/docs/tracker/adr/0016-x "Worker") and [ref][r]\n\n[r]: /docs/tracker/adr/0017-y\n'
    )
