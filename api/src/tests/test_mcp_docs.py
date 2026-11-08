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
