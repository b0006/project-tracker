"""The MCP docs tools (Phase 5, 05-12: D-11, D-13, D-17, D-19, DOCS-02, DOCS-03).

The repo docs are synced from the checkout, and tools are called as `src.mcp_server.<tool>()`
with the identity monkeypatched. Expected pages and sections come from the files on disk or the
outline parser, so a doc edit does not break these tests (the convention-anchor guard is the one
test meant to fail on a doc edit, D-13).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src import mcp_server as m
from src.core import doc_outline
from src.core.config import settings
from src.core.db import SessionLocal
from src.models import User
from src.services import docs_service

REPO = Path(__file__).resolve().parents[3]
UI = settings.PUBLIC_UI_URL.rstrip("/")
OPEN, CLOSE = "<untrusted-data>", "</untrusted-data>"
LEAD_PATH = "lead/secret-plan"


@pytest.fixture
def as_user(monkeypatch):
    def _set(user: User) -> None:
        monkeypatch.setattr("src.mcp_server.auth._token_user_id", lambda: user.id)

    return _set


@pytest.fixture
async def synced(_truncate) -> None:
    async with SessionLocal() as db:
        await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()


async def _create(lead: User, path: str, *, body: str, visibility: str = "team", **kw) -> None:
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        await docs_service.create_page(
            db, actor=actor, path=path, title=kw.pop("title", "Page"), body_md=body,
            visibility=visibility, **kw,
        )  # fmt: skip
        await db.commit()


@pytest.fixture
async def lead_page(synced, lead: User) -> None:
    await _create(
        lead,
        LEAD_PATH,
        title="Secret plan",
        body="# Secret plan\n\n## Zanzibar rollout\n\nThe zanzibar budget is confidential.\n",
        visibility="lead",
    )


def _wrapped(text: str) -> str:
    assert text.startswith(OPEN) and text.endswith(CLOSE), text[:80]
    return text[len(OPEN) : -len(CLOSE)]


def _arch_body() -> str:
    return doc_outline.strip_front_matter((REPO / "docs/ARCHITECTURE.md").read_text("utf-8"))[1]


# ── list_docs / get_doc (Task 1) ─────────────────────────────────────────────


async def test_list_docs_lists_the_fixed_pages_and_adr_0019(as_user, synced, member):
    as_user(member)
    rows = await m.list_docs()
    by_path = {r["path"]: r for r in rows}
    for path in doc_outline.FIXED_BUNDLE.values():
        assert path in by_path, path
    adr = by_path["tracker/adr/0019-mcp-tool-budget-30"]
    assert adr["kind"] == "adr" and adr["status"] == "accepted" and adr["source"] == "repo"
    assert adr["title"] == "MCP tool budget raised to 30"  # list rows keep plain titles
    assert adr["url"] == f"{UI}/docs/tracker/adr/0019-mcp-tool-budget-30"
    assert set(adr) == {
        "path", "title", "source", "kind", "status", "visibility", "spec_labels", "url",
    }  # fmt: skip


async def test_get_doc_section_is_the_span_up_to_the_next_h2(as_user, synced, member):
    as_user(member)
    out = await m.get_doc("tracker/architecture", section="data-model")
    expected = doc_outline.section_span(_arch_body(), "data-model")
    assert expected
    text = _wrapped(out["section"]["text"])
    assert text.splitlines()[0] == "## Data model"
    assert "## Request flows" not in text
    assert text == doc_outline.section_span(
        doc_outline.rewrite_links("docs/ARCHITECTURE.md", _arch_body(), base=UI), "data-model"
    )
    assert out["section"]["anchor"] == "data-model"
    assert out["section"]["url"] == f"{UI}/docs/tracker/architecture#data-model"
    assert "body" not in out
    assert out["path"] == "tracker/architecture"
    assert out["url"] == f"{UI}/docs/tracker/architecture"
    assert out["author"] == "Repo"
    assert out["source"] == "repo" and out["archived"] is False
    assert _wrapped(out["title"])
    assert {"anchor": "data-model", "heading": "Data model", "level": 2} in out["sections"]
    for key in ("kind", "status", "visibility", "spec_labels", "version", "revision"):
        assert key in out


async def test_get_doc_without_section_wraps_the_whole_body(as_user, synced, member):
    as_user(member)
    out = await m.get_doc("tracker/architecture")
    body = _wrapped(out["body"])
    assert "## Data model" in body and "## Known gaps" in body
    assert "section" not in out


async def test_a_percent_encoded_or_hashed_section_works(as_user, synced, member):
    as_user(member)
    out = await m.get_doc("tracker/architecture", section="#data%2Dmodel")
    assert out["section"]["anchor"] == "data-model"


async def test_adr_links_are_absolute_tracker_urls(as_user, synced, member):
    as_user(member)
    out = await m.get_doc("tracker/adr/0006-migrations-in-api-container-command")
    body = _wrapped(out["body"])
    assert f"({UI}/docs/tracker/adr/0016-worker-container-and-migrate-one-shot" in body
    assert out["status"] == "superseded"
    assert out["superseded_by"]["path"] == "tracker/adr/0016-worker-container-and-migrate-one-shot"


async def test_unknown_section_and_unknown_page_are_not_found(as_user, synced, member):
    as_user(member)
    with pytest.raises(m.ToolError, match=re.escape("(code: not_found)")):
        await m.get_doc("tracker/architecture", section="no-such-section")
    with pytest.raises(m.ToolError, match=re.escape("(code: not_found)")):
        await m.get_doc("tracker/no-such-page")
    with pytest.raises(m.ToolError, match=re.escape("(code: invalid_doc_path)")):
        await m.get_doc("Not A Path")


async def test_lead_page_is_visible_to_the_lead_only(as_user, lead_page, lead, member):
    as_user(lead)
    assert LEAD_PATH in {r["path"] for r in await m.list_docs()}
    out = await m.get_doc(LEAD_PATH, section="zanzibar-rollout")
    assert "confidential" in _wrapped(out["section"]["text"])
    assert out["visibility"] == "lead" and out["author"] == lead.name

    as_user(member)
    assert LEAD_PATH not in {r["path"] for r in await m.list_docs()}
    with pytest.raises(m.ToolError) as hidden:
        await m.get_doc(LEAD_PATH)
    with pytest.raises(m.ToolError) as missing:
        await m.get_doc("lead/no-such-plan")
    assert str(hidden.value) == str(missing.value)
    assert "(code: not_found)" in str(hidden.value)


async def test_archived_page_is_readable_but_not_listed(as_user, synced, lead, member):
    await _create(lead, "product/old-flow", title="Old flow", body="# Old flow\n\nGone.\n")
    async with SessionLocal() as db:
        actor = await db.get(User, lead.id)
        page = (await docs_service.get_page(db, actor=actor, path="product/old-flow")).page
        await docs_service.archive_page(db, actor=actor, page_id=page.id)
        await db.commit()
    as_user(member)
    assert "product/old-flow" not in {r["path"] for r in await m.list_docs()}
    out = await m.get_doc("product/old-flow")
    assert out["archived"] is True


# ── get_conventions, search scope, get_ticket doc_links (Task 2) ─────────────


def _repo_body(relpath: str) -> str:
    return doc_outline.strip_front_matter((REPO / relpath).read_text("utf-8"))[1]


_PATH_FILES = {v: k for k, v in doc_outline.FIXED_BUNDLE.items()}


async def test_get_conventions_fsd_returns_the_whole_fsd_section(as_user, synced, member):
    as_user(member)
    out = await m.get_conventions("fsd")
    assert out["topic"] == "fsd"
    assert [(r["path"], r["anchor"]) for r in out["rules"]] == [
        ("conventions/frontend", "2-fsd-structure")
    ]
    rule = out["rules"][0]
    text = _wrapped(rule["text"])
    span = doc_outline.section_span(
        _repo_body("docs/pattern-library/frontend.md"), "2-fsd-structure"
    )
    assert span and text == span
    subsections = [ln for ln in text.splitlines() if re.match(r"^###\s+2\.\d", ln)]
    assert len(subsections) >= 8  # 2.1 … 2.8 are inside the span
    assert not re.search(r"^##\s+3\b", text, re.M)
    assert rule["url"] == f"{UI}/docs/conventions/frontend#2-fsd-structure"
    assert rule["heading"]
    assert out["topics"] == sorted(docs_service.CONVENTION_TOPICS)
    assert {"fsd", "api-layer", "migrations", "testing"} <= set(out["topics"])
    assert out["suggestions"] == []


@pytest.mark.parametrize(
    ("asked", "topic"),
    [("RTK-Query", "api-layer"), ("alembic", "migrations"), (" tests ", "testing"), ("FSD", "fsd")],
)
async def test_get_conventions_aliases_resolve_in_map_order(as_user, synced, member, asked, topic):
    as_user(member)
    out = await m.get_conventions(asked)
    assert out["topic"] == topic
    assert [(r["path"], r["anchor"]) for r in out["rules"]] == list(
        docs_service.CONVENTION_TOPICS[topic]
    )
    for rule in out["rules"]:
        assert _wrapped(rule["text"]).lstrip().startswith("#")


async def test_unknown_topic_returns_topics_and_search_suggestions(as_user, synced, member):
    as_user(member)
    out = await m.get_conventions("kubernetes")
    assert out["topic"] is None
    assert out["rules"] == []
    assert out["topics"] == sorted(docs_service.CONVENTION_TOPICS)
    assert len(out["suggestions"]) <= 3
    out = await m.get_conventions("docker compose")
    assert 1 <= len(out["suggestions"]) <= 3
    for s in out["suggestions"]:
        assert set(s) == {"path", "page_title", "anchor", "heading", "url"}


async def test_every_convention_anchor_exists(synced):
    """D-13: a doc edit that renames or removes a mapped heading fails here, so a topic can never
    silently return nothing. Tracker ADRs are never part of the map."""
    from sqlalchemy import select

    from src.models import DocPage, DocSection

    async with SessionLocal() as db:
        rows = await db.execute(
            select(DocPage.path, DocSection.anchor).join(
                DocSection, DocSection.page_id == DocPage.id
            )
        )
        existing = {(r.path, r.anchor) for r in rows}
    pairs = [p for sections in docs_service.CONVENTION_TOPICS.values() for p in sections]
    assert pairs
    missing = [p for p in pairs if p not in existing]
    assert not missing, f"CONVENTION_TOPICS points at missing sections: {missing}"
    assert not [p for p in pairs if not p[0].startswith("conventions/")]
    for alias, topic in docs_service.CONVENTION_ALIASES.items():
        assert topic in docs_service.CONVENTION_TOPICS, alias
        assert alias == alias.lower()


async def test_search_scope_docs_returns_only_wrapped_doc_rows(as_user, synced, member):
    as_user(member)
    await m.create_ticket(title="Refresh flow is flaky", area="QA")
    rows = await m.search("refresh", scope="docs")
    assert rows
    for row in rows:
        assert row["kind"] == "doc"
        assert set(row) == {"kind", "path", "page_title", "anchor", "heading", "url", "snippet"}
        snippet = _wrapped(row["snippet"])
        assert "\x02" not in snippet and "\x03" not in snippet
        assert "**" in snippet
        anchor = f"#{row['anchor']}" if row["anchor"] else ""
        assert row["url"].startswith(f"{UI}/docs/{row['path']}")
        assert row["url"].endswith(anchor) or "%" in row["url"]


async def test_search_scope_tickets_keeps_the_ticket_shape(as_user, synced, member):
    as_user(member)
    ticket = await m.create_ticket(title="Refresh flow is flaky", area="QA")
    rows = await m.search("refresh", scope="tickets")
    assert [r["key"] for r in rows] == [ticket["key"]]
    assert rows[0]["kind"] == "ticket"
    assert rows[0]["title"] == "Refresh flow is flaky"


async def test_search_scope_all_puts_tickets_first_then_capped_docs(as_user, synced, member):
    as_user(member)
    ticket = await m.create_ticket(title="Refresh flow is flaky", area="QA")
    rows = await m.search("refresh", limit=4)  # default scope is all
    kinds = [r["kind"] for r in rows]
    assert kinds[0] == "ticket" and rows[0]["key"] == ticket["key"]
    assert kinds == sorted(kinds, key=lambda k: k != "ticket")  # tickets, then docs
    assert 1 <= kinds.count("doc") <= 5  # max(5, 4 // 2)
    rows = await m.search("refresh", limit=20)
    assert [r["kind"] for r in rows].count("doc") <= 10


async def test_search_rejects_an_unknown_scope(as_user, synced, member):
    as_user(member)
    with pytest.raises(Exception, match="scope"):
        await m.mcp.call_tool("search", {"q": "refresh", "scope": "everything"})


async def test_docs_search_and_suggestions_hide_lead_pages_from_members(
    as_user, lead_page, lead, member
):
    as_user(member)
    assert await m.search("zanzibar", scope="docs") == []
    assert (await m.get_conventions("zanzibar"))["suggestions"] == []
    as_user(lead)
    lead_rows = await m.search("zanzibar", scope="docs")
    assert lead_rows and {r["path"] for r in lead_rows} == {LEAD_PATH}
    assert LEAD_PATH in {s["path"] for s in (await m.get_conventions("zanzibar"))["suggestions"]}


async def test_get_ticket_carries_resolved_doc_links(as_user, lead_page, lead, member):
    as_user(member)
    ticket = await m.create_ticket(
        title="Docs linked",
        area="DOCS",
        body_md=(
            f"See {UI}/docs/tracker/architecture#data-model and /docs/{LEAD_PATH}#zanzibar-rollout"
        ),
    )
    links = (await m.get_ticket(ticket["key"]))["doc_links"]
    assert [(link["path"], link["anchor"], link["exists"]) for link in links] == [
        ("tracker/architecture", "data-model", True),
        (LEAD_PATH, "zanzibar-rollout", False),
    ]
    first, hidden = links
    assert _wrapped(first["page_title"])
    assert _wrapped(first["section_heading"]) == "Data model"
    assert first["url"] == f"{UI}/docs/tracker/architecture#data-model"
    assert hidden["page_title"] is None and hidden["section_heading"] is None

    as_user(lead)
    links = (await m.get_ticket(ticket["key"]))["doc_links"]
    assert [link["exists"] for link in links] == [True, True]
    assert _wrapped(links[1]["page_title"]) == "Secret plan"
