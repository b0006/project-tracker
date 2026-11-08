"""Docs search over REST after a repo sync (Phase 5, 05-06: D-10, D-19, gate decision A4, DOCS-01).

FTS5 over two indexes (heading weight 5, text 1) with the ticket search's `fts_escape`: the
unstemmed `doc_sections_fts` with a prefix `*` on every term of 3+ characters, so Russian
inflections and partly typed words match, and the porter `doc_sections_stem_fts` with whole
words, so English inflections match (R2 WR-02). Hidden (lead-only) and
archived pages never reach the results. Snippets mark matches with U+0002 / U+0003.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from src.core.db import SessionLocal
from src.models import DocPage, DocPageVersion
from src.services import docs_service

REPO = Path(__file__).resolve().parents[3]
URL = "/api/v1/docs/search"
START, END = "\x02", "\x03"


@pytest.fixture
async def synced(_truncate) -> None:
    async with SessionLocal() as db:
        await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()


async def _search(client: AsyncClient, auth: dict, q: str, **params) -> list[dict]:
    r = await client.get(URL, params={"q": q, **params}, headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["q"] == q.strip()
    return body["hits"]


def _marked(snippet: str) -> list[str]:
    """The highlighted parts of a snippet."""
    out, rest = [], snippet
    while START in rest:
        _, _, after = rest.partition(START)
        part, _, rest = after.partition(END)
        out.append(part)
    return out


async def test_refresh_finds_the_single_flight_section(client: AsyncClient, synced, member_auth):
    hits = await _search(client, member_auth, "refresh")
    frontend = [h for h in hits if h["path"] == "conventions/frontend"]
    single_flight = next(h for h in frontend if h["heading"].startswith("3.6 Refresh"))
    assert single_flight["anchor"] == "36-refresh-single-flight-with-three-outcomes"
    assert single_flight["page_title"]
    assert single_flight["visibility"] == "team"
    assert set(single_flight) == {
        "path",
        "page_title",
        "anchor",
        "heading",
        "snippet",
        "visibility",
    }
    # A heading hit: it ranks among the sections whose heading says "refresh".
    position = hits.index(single_flight)
    assert all("refresh" in h["heading"].lower() for h in hits[: position + 1])


async def test_heading_matches_outrank_text_only_matches(client: AsyncClient, synced, member_auth):
    hits = await _search(client, member_auth, "refresh")
    in_heading = ["refresh" in h["heading"].lower() for h in hits]
    assert any(in_heading) and not all(in_heading)
    # Every heading hit comes before every text-only hit.
    first_text_only = in_heading.index(False)
    assert not any(in_heading[first_text_only:])


async def test_russian_inflection_matches_by_prefix(client: AsyncClient, synced, member_auth):
    hits = await _search(client, member_auth, "отчёт")
    setup = [h for h in hits if h["path"] == "guides/mcp-setup"]
    assert setup, "expected a hit in guides/mcp-setup"
    marked = [m.lower() for h in setup for m in _marked(h["snippet"])]
    # The bare form is not the only one found: «отчёта», «отчёты» … match the prefix.
    assert any(m.startswith("отчёт") and m != "отчёт" for m in marked), marked


@pytest.mark.parametrize("q", ["conventi", "migrati", "migratio", "authenticat", "refres"])
async def test_a_partly_typed_english_word_matches_by_prefix(
    client: AsyncClient, synced, member_auth, q: str
):
    """WR-01 (migration 0014): the prefix index is unstemmed, so the prefix is compared against
    whole words and a word typed halfway still finds its sections."""
    hits = await _search(client, member_auth, q)
    assert hits, q
    marked = [m.lower() for h in hits for m in _marked(h["snippet"])]
    assert any(m.startswith(q) for m in marked), (q, marked[:5])


async def test_every_snippet_marks_its_match(client: AsyncClient, synced, member_auth):
    for q in ("refresh", "отчёт", "worker"):
        hits = await _search(client, member_auth, q)
        assert hits, q
        for h in hits:
            assert START in h["snippet"] and END in h["snippet"], (q, h)
            assert h["snippet"].index(START) < h["snippet"].index(END)
            assert all(part for part in _marked(h["snippet"]))


@pytest.mark.parametrize(
    "q",
    [
        '"foo" OR (bar',
        "*",
        "NEAR(",
        "NEAR(refresh worker)",
        '"""',
        "a AND",
        "-x",
        "(((",
        "^refresh",
    ],
)
async def test_fts_syntax_in_the_query_never_raises(
    client: AsyncClient, synced, member_auth, q: str
):
    r = await client.get(URL, params={"q": q}, headers=member_auth)
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["hits"], list)


@pytest.mark.parametrize("q", ["a", " a ", "я"])
async def test_one_character_finds_nothing(client: AsyncClient, synced, member_auth, q: str):
    assert await _search(client, member_auth, q) == []


async def test_limit_and_length_bounds(client: AsyncClient, synced, member_auth):
    assert (
        await client.get(URL, params={"q": "refresh", "limit": 51}, headers=member_auth)
    ).status_code == 422
    assert (
        await client.get(URL, params={"q": "refresh", "limit": 0}, headers=member_auth)
    ).status_code == 422
    assert (await client.get(URL, params={"q": "x" * 201}, headers=member_auth)).status_code == 422
    assert (await client.get(URL, params={"q": ""}, headers=member_auth)).status_code == 422
    assert len(await _search(client, member_auth, "the", limit=3)) == 3
    assert len(await _search(client, member_auth, "the")) == 20
    assert len(await _search(client, member_auth, "the", limit=50)) == 50


async def test_search_needs_a_token(client: AsyncClient, synced):
    assert (await client.get(URL, params={"q": "refresh"})).status_code == 401


async def test_archived_pages_never_appear(client: AsyncClient, synced, member_auth):
    assert any(
        h["path"] == "conventions/frontend" for h in await _search(client, member_auth, "refresh")
    )
    async with SessionLocal() as db:
        page = (
            await db.execute(select(DocPage).where(DocPage.path == "conventions/frontend"))
        ).scalar_one()
        page.archived_at = datetime.now(UTC)
        await db.commit()
    hits = await _search(client, member_auth, "refresh")
    assert all(h["path"] != "conventions/frontend" for h in hits)


async def _insert_lead_page(body_md: str) -> None:
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        page = DocPage(
            path="lead/search-memo",
            title="Search memo",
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
                body_md=body_md,
                visibility="lead",
                spec_labels=[],
                created_at=now,
            )
        )
        await db.flush()
        await docs_service.rebuild_team_sections(db)
        await db.commit()


async def test_lead_only_pages_are_found_by_leads_only(
    client: AsyncClient, synced, lead_auth, member_auth
):
    await _insert_lead_page("# Search memo\n\n## Zanzibarquux plan\n\nThe zanzibarquux rollout.\n")
    lead_hits = await _search(client, lead_auth, "zanzibarquux")
    assert lead_hits
    assert {h["path"] for h in lead_hits} == {"lead/search-memo"}
    assert {h["visibility"] for h in lead_hits} == {"lead"}
    assert await _search(client, member_auth, "zanzibarquux") == []


async def test_a_top_of_page_hit_keeps_an_empty_anchor(client: AsyncClient, synced, lead_auth):
    await _insert_lead_page("Quuxfrobnicate before any heading.\n\n## Later\n\nOther text.\n")
    hits = await _search(client, lead_auth, "quuxfrobnicate")
    assert [(h["path"], h["anchor"]) for h in hits] == [("lead/search-memo", "")]


async def _insert_team_page(path: str, body_md: str) -> None:
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        page = DocPage(
            path=path,
            title="Inflections",
            source="team",
            visibility="team",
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
                body_md=body_md,
                visibility="team",
                spec_labels=[],
                created_at=now,
            )
        )
        await db.flush()
        await docs_service.rebuild_team_sections(db)
        await db.commit()


_INFLECTIONS = (
    "# Inflections\n\n"
    "## Qwzx naming\n\nThe qwzx naming convention.\n\n"
    "## Qwzx shipping\n\nThe qwzx deploys and migrations.\n\n"
    "## Qwzx отчёты\n\nqwzx отчёта пишем в пятницу.\n"
)


@pytest.mark.parametrize(
    ("q", "heading", "marked"),
    [
        # R2 WR-02: a full word longer than the stored form, through the porter index.
        ("qwzx conventions", "Qwzx naming", "convention"),
        ("qwzx deployed", "Qwzx shipping", "deploys"),
        ("qwzx deploying", "Qwzx shipping", "deploys"),
        ("qwzx migration", "Qwzx shipping", "migrations"),
        # The prefix index still serves partly typed words, in English and Russian.
        ("qwzx migrati", "Qwzx shipping", "migrations"),
        ("qwzx conventi", "Qwzx naming", "convention"),
        ("qwzx отчёт", "Qwzx отчёты", "отчёты"),
    ],
)
async def test_inflected_and_partly_typed_words_both_match(
    client: AsyncClient, _truncate, member_auth, q: str, heading: str, marked: str
):
    await _insert_team_page("product/inflections", _INFLECTIONS)
    hits = await _search(client, member_auth, q)
    assert [h["heading"] for h in hits] == [heading], (q, hits)
    assert marked in [m.lower() for m in _marked(hits[0]["snippet"])], (q, hits[0]["snippet"])


async def test_a_section_found_by_both_indexes_is_one_hit(
    client: AsyncClient, _truncate, member_auth
):
    await _insert_team_page("product/inflections", _INFLECTIONS)
    # "deploys" matches as a prefix and as a stem: still one row.
    hits = await _search(client, member_auth, "deploys")
    assert [(h["path"], h["heading"]) for h in hits] == [("product/inflections", "Qwzx shipping")]
    # Every term must match (in either index): "qwzx" plus a word no section has finds nothing.
    assert await _search(client, member_auth, "qwzx zebrafish") == []
