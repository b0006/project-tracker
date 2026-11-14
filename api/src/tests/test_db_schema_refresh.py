"""The database schema page keeps itself current (Phase 11, 11-04: D-02, D-07, D-14, DBV-03).

The worker's network job `db_schema_refresh` reads planktonic's `schema.prisma` from GitHub (a
fake one on `httpx.MockTransport`: no test reaches the network), anonymously without
`GITHUB_TOKEN`, and writes the generated Docs page only when the schema changed. Every failure
keeps the last good page and records a code.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

import httpx
import pytest
import time_machine
from httpx import AsyncClient
from sqlalchemy import select

from src.core import schema_doc
from src.core.config import settings
from src.core.db import SessionLocal
from src.core.schema_doc import GENERATOR_VERSION
from src.models import DbSchemaState, DocPage, DocPageVersion, ScheduledRun
from src.services import db_schema_service
from src.worker import scheduler

from .db_schema_helpers import (
    COMMITTED_AT,
    NOW,
    PATH,
    REPO,
    SHA,
    SHA2,
    FakeGitHub,
    contents_body,
    enable,
)

DOCS = "/api/v1/docs/pages/by-path"


async def run_due(now=NOW, *, client=None, only_schema: bool = False, monkeypatch=None):
    """`scheduler.run_due` at `now` (time pinned); with `only_schema` the registry holds only the
    schema job, so the other jobs' work stays out of the test."""
    if only_schema:
        assert monkeypatch is not None
        monkeypatch.setattr(
            scheduler, "JOBS", {"db_schema_refresh": scheduler.JOBS["db_schema_refresh"]}
        )
    with time_machine.travel(now, tick=False):
        return await scheduler.run_due(SessionLocal, now=now, client=client, stop=asyncio.Event())


async def schema_state() -> DbSchemaState | None:
    async with SessionLocal() as db:
        return await db.get(DbSchemaState, 1)


@pytest.fixture
def fake(monkeypatch) -> FakeGitHub:
    gh = FakeGitHub()
    enable(monkeypatch, gh)
    return gh


# ── Task 1: the tracer ───────────────────────────────────────────────────────


async def test_tracer_nightly_job_writes_the_generated_page(
    client: AsyncClient, member_auth, fake: FakeGitHub
):
    outcomes = await run_due()
    mine = [o for o in outcomes if o.job == "db_schema_refresh"]
    assert [(o.period_key, o.status) for o in mine] == [("n:2026-11-11", "done")]

    r = await client.get(f"{DOCS}/{db_schema_service.PAGE_PATH}", headers=member_auth)
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["source"] == "generated"
    assert page["title"] == "Database schema (planktonic)"
    assert "erDiagram" in page["body_md"]
    assert SHA[:7] in page["body_md"]
    assert "2026-11-10 18:30 UTC" in page["body_md"]

    assert fake.routes() == ["commits", "contents"]
    commits, contents = fake.requests
    assert {commits.url.host, contents.url.host} == {"api.github.com"}
    assert commits.url.path == f"/repos/{REPO}/commits"
    assert dict(commits.url.params) == {"path": PATH, "per_page": "1"}
    assert contents.url.path == f"/repos/{REPO}/contents/{PATH}"
    assert dict(contents.url.params) == {"ref": SHA}
    assert all("authorization" not in r.headers for r in fake.requests)

    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.error, st.commit_sha) == ("updated", None, SHA)
    assert st.generator_version == GENERATOR_VERSION
    assert st.commit_at == COMMITTED_AT
    assert st.checked_at == NOW and st.ok_at == NOW


async def test_off_when_the_repo_is_empty_runs_nothing_and_calls_nobody(monkeypatch):
    gh = FakeGitHub()
    enable(monkeypatch, gh)
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", "")
    outcomes = await run_due()
    assert [o for o in outcomes if o.job == "db_schema_refresh"] == []
    assert gh.requests == []
    assert await schema_state() is None


async def test_the_job_is_not_due_before_three_in_the_morning(monkeypatch, fake: FakeGitHub):
    early = NOW.replace(hour=23, minute=30).replace(day=10)  # 02:30 Moscow on the 11th
    outcomes = await run_due(early, only_schema=True, monkeypatch=monkeypatch)
    assert outcomes == []
    assert fake.requests == []


# ── Task 2: unchanged writes nothing, failures keep the page, hygiene ─────────

LATER = NOW + timedelta(hours=1)
TOKEN = "ghp_test_not_real_000"


async def page_facts() -> tuple[int, int, datetime, str] | None:
    """(current_version, revision, updated_at, current body) of the generated page."""
    async with SessionLocal() as db:
        page = (
            await db.execute(select(DocPage).where(DocPage.path == db_schema_service.PAGE_PATH))
        ).scalar_one_or_none()
        if page is None:
            return None
        body = (
            await db.execute(
                select(DocPageVersion.body_md).where(
                    DocPageVersion.page_id == page.id,
                    DocPageVersion.version == page.current_version,
                )
            )
        ).scalar_one()
        return page.current_version, page.revision, page.updated_at, body


async def request_refresh(now: datetime = NOW) -> None:
    async with SessionLocal() as db:
        await db_schema_service.bump(db, now=now)
        await db.commit()


async def schema_runs() -> list[ScheduledRun]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ScheduledRun)
            .where(ScheduledRun.job == "db_schema_refresh")
            .order_by(ScheduledRun.id)
        )
        return list(rows.scalars())


async def good_run(monkeypatch, fake: FakeGitHub) -> tuple[int, int, datetime, str]:
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("n:2026-11-11", "done")]
    facts = await page_facts()
    assert facts is not None
    fake.reset()
    return facts


async def test_an_unchanged_schema_writes_nothing_but_the_check_time(monkeypatch, fake: FakeGitHub):
    before = await good_run(monkeypatch, fake)
    await request_refresh(LATER)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "done")]
    assert fake.routes() == ["commits"]
    assert await page_facts() == before
    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.checked_at, st.ok_at) == ("unchanged", LATER, LATER)
    assert st.handled_seq == st.request_seq == 1


async def test_a_new_commit_with_the_same_file_changes_only_the_header(
    monkeypatch, fake: FakeGitHub
):
    before = await good_run(monkeypatch, fake)
    fake.commit(SHA2)
    await request_refresh(LATER)
    await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert fake.routes() == ["commits", "contents"]
    after = await page_facts()
    assert after is not None
    assert (after[0], after[1]) == (before[0] + 1, before[1] + 1)
    changed = [
        (a, b) for a, b in zip(before[3].splitlines(), after[3].splitlines(), strict=True) if a != b
    ]
    assert len(changed) == 1 and SHA[:7] in changed[0][0] and SHA2[:7] in changed[0][1]
    st = await schema_state()
    assert st is not None and (st.outcome, st.commit_sha) == ("updated", SHA2)


async def test_a_new_generator_version_refetches_the_same_commit(monkeypatch, fake: FakeGitHub):
    await good_run(monkeypatch, fake)
    monkeypatch.setattr(schema_doc, "GENERATOR_VERSION", GENERATOR_VERSION + 1)
    await request_refresh(LATER)
    await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert fake.routes() == ["commits", "contents"]
    st = await schema_state()
    assert st is not None and st.generator_version == GENERATOR_VERSION + 1


async def test_a_changed_path_refetches(monkeypatch, fake: FakeGitHub):
    await good_run(monkeypatch, fake)
    fake.path = "apps/api/prisma/other.prisma"
    monkeypatch.setattr(settings, "DB_SCHEMA_PATH", fake.path)
    await request_refresh(LATER)
    await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert fake.routes() == ["commits", "contents"]
    assert dict(fake.requests[0].url.params)["path"] == fake.path
    facts = await page_facts()
    assert facts is not None and "other.prisma" in facts[3]


NOT_BASE64 = "!!!! this is not base64 !!!!"
FAILURES = [
    pytest.param("commits", {"status": 404, "json": {"message": "Not Found"}}, False,
                 "schema_not_found", id="commits-404"),
    pytest.param("commits", {"json": []}, False, "schema_not_found", id="no-commit"),
    pytest.param("contents", {"status": 404, "json": {"message": "Not Found"}}, True,
                 "schema_not_found", id="contents-404"),
    pytest.param("contents", {"json": {"type": "file", "encoding": "base64", "size": 524289,
                                       "content": NOT_BASE64}}, True,
                 "schema_too_large", id="too-large-before-decoding"),
    pytest.param("contents", {"json": {"type": "dir", "size": 0}}, True,
                 "schema_not_text", id="a-directory"),
    pytest.param("contents", {"json": {"type": "file", "encoding": "base64", "size": 10,
                                       "content": NOT_BASE64}}, True,
                 "schema_not_text", id="bad-base64"),
    pytest.param("contents", {"json": contents_body(b"\xff\xfe model X {}")}, True,
                 "schema_not_text", id="not-utf8"),
    pytest.param("commits", {"status": 403, "json": {"message": "API rate limit exceeded"},
                             "headers": {"x-ratelimit-remaining": "0"}}, False,
                 "github_rate_limited", id="403-rate-limit"),
    pytest.param("commits", {"status": 429, "json": {}}, False,
                 "github_rate_limited", id="429"),
    pytest.param("commits", {"status": 401, "json": {}}, False,
                 "github_token_rejected", id="401"),
    pytest.param("commits", {"status": 500, "json": {}}, False,
                 "github_unavailable", id="500"),
    pytest.param("commits", {"error": httpx.ConnectError("connection refused")}, False,
                 "github_unavailable", id="transport-error"),
]  # fmt: skip


@pytest.mark.parametrize(("route", "answer", "new_commit", "code"), FAILURES)
async def test_a_failure_keeps_the_last_good_page_and_records_the_code(
    monkeypatch, fake: FakeGitHub, route, answer, new_commit, code
):
    before = await good_run(monkeypatch, fake)
    good = await schema_state()
    assert good is not None
    if new_commit:
        fake.commit(SHA2)
    fake.answer(route, **answer)
    await request_refresh(LATER)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "failed")]
    assert await page_facts() == before
    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.error, st.checked_at) == ("error", code, LATER)
    assert (st.commit_sha, st.commit_at, st.ok_at) == (good.commit_sha, good.commit_at, NOW)
    assert st.handled_seq == st.request_seq == 1
    run = (await schema_runs())[-1]
    assert (run.period_key, run.status) == ("r:1", "failed")
    assert run.error == f"DbSchemaRefreshError: {code}"


async def test_a_team_page_at_the_path_is_page_path_taken_and_stays(monkeypatch, fake):
    async with SessionLocal() as db:
        page = DocPage(
            path=db_schema_service.PAGE_PATH,
            title="Planted",
            source="team",
            kind="page",
            visibility="team",
            spec_labels=[],
            position=0,
            current_version=0,
            revision=1,
            created_at=NOW,
            updated_at=NOW,
        )
        db.add(page)
        await db.commit()
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [o.status for o in outcomes] == ["failed"]
    async with SessionLocal() as db:
        row = (
            await db.execute(select(DocPage).where(DocPage.path == db_schema_service.PAGE_PATH))
        ).scalar_one()
        assert (row.source, row.title, row.revision) == ("team", "Planted", 1)
    st = await schema_state()
    assert st is not None and (st.outcome, st.error) == ("error", "page_path_taken")


async def test_a_first_run_that_fails_leaves_no_page(monkeypatch, fake: FakeGitHub):
    fake.answer("commits", status=500, json={})
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("n:2026-11-11", "failed")]
    assert await page_facts() is None
    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.error, st.commit_sha, st.ok_at) == (
        "error",
        "github_unavailable",
        None,
        None,
    )


async def test_the_token_travels_only_in_the_header_and_never_reaches_a_log(
    monkeypatch, fake: FakeGitHub, caplog
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [o.status for o in outcomes] == ["done"]
    assert {r.headers["authorization"] for r in fake.requests} == {f"Bearer {TOKEN}"}

    fake.reset()
    fake.answer("commits", status=500, json={"message": TOKEN})
    await request_refresh(LATER)
    caplog.set_level(logging.DEBUG)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [o.status for o in outcomes] == ["failed"]
    text = caplog.text
    assert "github_unavailable" in text
    for secret in (TOKEN, "api.github.com", "/repos/", "Bearer"):
        assert secret not in text


class CountingFactory:
    """A session factory that counts the sessions open right now."""

    def __init__(self) -> None:
        self.open = 0

    def __call__(self):
        @asynccontextmanager
        async def session():
            self.open += 1
            try:
                async with SessionLocal() as db:
                    yield db
            finally:
                self.open -= 1

        return session()


async def test_no_session_is_open_while_github_is_called(monkeypatch, fake: FakeGitHub):
    factory = CountingFactory()
    seen: list[int] = []
    fake.on_request = lambda _request: seen.append(factory.open)
    monkeypatch.setattr(
        scheduler, "JOBS", {"db_schema_refresh": scheduler.JOBS["db_schema_refresh"]}
    )
    with time_machine.travel(NOW, tick=False):
        outcomes = await scheduler.run_due(factory, now=NOW, stop=asyncio.Event())
    assert [o.status for o in outcomes] == ["done"]
    assert seen == [0, 0]
