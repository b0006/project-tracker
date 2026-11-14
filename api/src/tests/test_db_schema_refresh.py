"""The database schema page keeps itself current (Phase 11, 11-04: D-02, D-07, D-14, DBV-03).

The worker's network job `db_schema_refresh` reads planktonic's `schema.prisma` from GitHub (a
fake one on `httpx.MockTransport`: no test reaches the network), anonymously without
`GITHUB_TOKEN`, and writes the generated Docs page only when the schema changed. Every failure
keeps the last good page and records a code.
"""

from __future__ import annotations

import asyncio

import pytest
import time_machine
from httpx import AsyncClient

from src.core.db import SessionLocal
from src.core.schema_doc import GENERATOR_VERSION
from src.models import DbSchemaState
from src.services import db_schema_service
from src.worker import scheduler

from .db_schema_helpers import COMMITTED_AT, NOW, PATH, REPO, SHA, FakeGitHub, enable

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
    from src.core.config import settings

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
