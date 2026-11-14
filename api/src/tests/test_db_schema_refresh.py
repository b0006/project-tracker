"""The database schema page keeps itself current (Phase 11, 11-04: D-02, D-07, D-14, DBV-03).

The worker's network job `db_schema_refresh` reads planktonic's `schema.prisma` from GitHub (a
fake one on `httpx.MockTransport`: no test reaches the network), anonymously without
`GITHUB_TOKEN`, and writes the generated Docs page only when the schema changed. Every failure
keeps the last good page and records a code.
"""

from __future__ import annotations

import asyncio
import copy
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

import httpx
import pytest
import time_machine
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from src.core import schema_doc
from src.core.config import Settings, settings
from src.core.db import SessionLocal
from src.core.errors import ConflictError, ForbiddenError, RateLimitedError
from src.core.schema_doc import GENERATOR_VERSION
from src.models import DbSchemaState, DocPage, DocPageVersion, ScheduledRun
from src.services import db_schema_service, docs_service
from src.worker import inbox, scheduler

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
from .github_helpers import URL as WEBHOOK
from .github_helpers import load_fixture, signed, webhook_secret  # noqa: F401 (a fixture)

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


async def test_a_page_over_the_page_cap_is_its_own_code_not_the_file_cap(
    monkeypatch, fake: FakeGitHub
):
    """Review IN-02: a small file whose page renders over `GENERATED_BODY_MAX` is
    `schema_page_too_long`, never `schema_too_large` (the 512 KB file cap)."""
    before = await good_run(monkeypatch, fake)
    fake.commit(SHA2)
    monkeypatch.setattr(
        schema_doc, "render", lambda *_a, **_k: "x" * (docs_service.GENERATED_BODY_MAX + 1)
    )
    await request_refresh(LATER)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "failed")]
    assert await page_facts() == before
    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.error) == ("error", "schema_page_too_long")
    assert st.handled_seq == st.request_seq == 1
    run = (await schema_runs())[-1]
    assert run.error == "DbSchemaRefreshError: schema_page_too_long"


async def test_an_uncoded_failure_is_internal_error_and_spends_the_request(
    monkeypatch, fake: FakeGitHub, client: AsyncClient, lead_auth
):
    """Review WR-01: a failure with no code (a lock, a renderer bug) still marks the request
    handled, so a later push or Resync asks again and the Resync button is not stuck."""
    before = await good_run(monkeypatch, fake)
    fake.commit(SHA2)

    def broken_render(*_args, **_kwargs):
        raise RuntimeError("renderer bug")

    monkeypatch.setattr(schema_doc, "render", broken_render)
    await request_refresh(LATER)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "failed")]
    assert await page_facts() == before
    st = await schema_state()
    assert st is not None
    assert (st.outcome, st.error, st.checked_at) == ("error", "internal_error", LATER)
    assert st.handled_seq == st.request_seq == 1
    run = (await schema_runs())[-1]
    assert run.error is not None and run.error.startswith("RuntimeError")

    # Nothing is pending, so the lead's status shows the code and a new Resync asks again.
    r = await client.get("/api/v1/github/status", headers=lead_auth)
    assert r.status_code == 200, r.text
    block = r.json()["db_schema"]
    assert (block["pending"], block["outcome"], block["error"]) == (
        False,
        "error",
        "internal_error",
    )
    await set_requested_at(NOW - timedelta(days=1))  # past the 30 s floor, whatever the clock
    r = await client.post(RESYNC, headers=lead_auth)
    assert r.status_code == 202, r.text
    assert r.json()["pending"] is True
    assert await seqs() == (2, 1)


async def test_an_uncoded_failure_that_cannot_be_recorded_still_raises_the_original(
    monkeypatch, fake: FakeGitHub
):
    """If even the error record fails, the run fails with the original exception (retried)."""

    def broken_render(*_args, **_kwargs):
        raise RuntimeError("renderer bug")

    async def locked(*_args, **_kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(schema_doc, "render", broken_render)
    monkeypatch.setattr(db_schema_service, "record_error", locked)
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("n:2026-11-11", "failed")]
    run = (await schema_runs())[-1]
    assert run.error == "RuntimeError: renderer bug"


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


async def test_a_rate_limited_nightly_run_is_not_retried_but_other_failures_are(
    monkeypatch, fake: FakeGitHub
):
    """Review IN-03: a rate limit spends the period (no retry 60 s later inside the same hour);
    a 5xx is still retried. The next push or Resync asks again."""
    fake.answer("commits", status=429, json={})
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("n:2026-11-11", "failed")]
    run = (await schema_runs())[-1]
    assert run.attempts == scheduler.MAX_ATTEMPTS
    fake.reset()
    retry_at = NOW + scheduler.RETRY_AFTER + timedelta(minutes=1)
    assert await run_due(retry_at, only_schema=True, monkeypatch=monkeypatch) == []
    assert fake.requests == []

    # A push afterwards is a new request, so it runs (and here succeeds).
    await request_refresh(retry_at)
    outcomes = await run_due(retry_at, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "done")]


async def test_a_5xx_nightly_run_is_retried(monkeypatch, fake: FakeGitHub):
    fake.answer("commits", status=500, json={})
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [o.status for o in outcomes] == ["failed"]
    assert (await schema_runs())[-1].attempts == 1
    fake.reset()
    retry_at = NOW + scheduler.RETRY_AFTER + timedelta(minutes=1)
    outcomes = await run_due(retry_at, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("n:2026-11-11", "done")]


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


# ── Task 3: a push asks for a refresh ────────────────────────────────────────


def planktonic_push(*, touches: bool = True, full_name: str = REPO, ref: str = "refs/heads/main"):
    """The squash push fixture moved to planktonic, a commit listing the schema (or not)."""
    fixture = copy.deepcopy(load_fixture("push_default_branch_squash"))
    payload = fixture["payload"]
    payload["repository"]["full_name"] = full_name
    payload["repository"]["name"] = full_name.split("/", 1)[1]
    payload["repository"]["default_branch"] = "main"
    payload["ref"] = ref
    for commit in payload["commits"]:
        commit.update(added=[], removed=[], modified=[PATH if touches else "README.md"])
    return fixture


async def note(payload: dict) -> bool:
    async with SessionLocal() as db:
        bumped = await db_schema_service.note_push(db, payload, now=NOW)
        await db.commit()
    return bumped


async def seqs() -> tuple[int, int]:
    st = await schema_state()
    return (0, 0) if st is None else (st.request_seq, st.handled_seq)


async def test_a_push_to_the_default_branch_touching_the_schema_asks_once(fake: FakeGitHub):
    assert await note(planktonic_push()["payload"]) is True
    assert await seqs() == (1, 0)
    st = await schema_state()
    assert st is not None and st.requested_at == NOW
    assert await note(planktonic_push()["payload"]) is False  # already pending
    assert await seqs() == (1, 0)


async def test_the_repo_matches_case_insensitively(fake: FakeGitHub):
    push = planktonic_push(full_name="Ulbi-Project-Group-12/Planktonic")["payload"]
    assert await note(push) is True


@pytest.mark.parametrize(
    "push",
    [
        pytest.param(lambda: planktonic_push(full_name="ulbi-project-group-12/other"), id="repo"),
        pytest.param(lambda: planktonic_push(ref="refs/heads/feature"), id="branch"),
        pytest.param(lambda: planktonic_push(touches=False), id="other-file"),
    ],
)
async def test_other_pushes_do_not_ask(fake: FakeGitHub, push):
    assert await note(push()["payload"]) is False
    assert await seqs() == (0, 0)


async def test_a_configured_branch_is_the_only_one_that_counts(monkeypatch, fake: FakeGitHub):
    monkeypatch.setattr(settings, "DB_SCHEMA_BRANCH", "develop")
    assert await note(planktonic_push()["payload"]) is False
    assert await note(planktonic_push(ref="refs/heads/develop")["payload"]) is True


async def test_with_the_page_off_no_push_counts(monkeypatch, fake: FakeGitHub):
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", "")
    assert await note(planktonic_push()["payload"]) is False
    assert await schema_state() is None


async def test_no_default_branch_and_no_configured_branch_does_not_count(fake: FakeGitHub):
    payload = planktonic_push()["payload"]
    payload["repository"].pop("default_branch")
    assert await note(payload) is False


async def _deliver(client: AsyncClient, fixture: dict, guid: str) -> None:
    raw, headers = signed(fixture, guid=guid)
    r = await client.post(WEBHOOK, content=raw, headers=headers)
    assert r.status_code == 202, r.text


async def _drain(now: datetime) -> int:
    return await inbox.drain_once(SessionLocal, limit=10, stop=asyncio.Event(), now=now)


@pytest.mark.usefixtures("webhook_secret")
async def test_a_signed_push_drained_by_the_inbox_refreshes_the_page(
    client: AsyncClient, monkeypatch, fake: FakeGitHub
):
    await good_run(monkeypatch, fake)  # the nightly period is done
    fake.commit(SHA2)
    await _deliver(client, planktonic_push(), "11111111-0000-4000-8000-000000000001")
    assert fake.requests == []  # the webhook and the inbox never call GitHub
    assert await _drain(LATER) == 1
    assert fake.requests == []
    assert await seqs() == (1, 0)

    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [("r:1", "done")]
    assert fake.routes() == ["commits", "contents"]
    facts = await page_facts()
    assert facts is not None and SHA2[:7] in facts[3]
    assert await seqs() == (1, 1)


@pytest.mark.usefixtures("webhook_secret")
async def test_a_burst_of_pushes_gives_one_request_and_one_run(
    client: AsyncClient, monkeypatch, fake: FakeGitHub
):
    await good_run(monkeypatch, fake)
    await _deliver(client, planktonic_push(), "11111111-0000-4000-8000-000000000002")
    await _deliver(client, planktonic_push(), "11111111-0000-4000-8000-000000000003")
    assert await _drain(LATER) == 2
    assert await seqs() == (1, 0)
    outcomes = await run_due(LATER, only_schema=True, monkeypatch=monkeypatch)
    assert [o.period_key for o in outcomes] == ["r:1"]
    assert fake.routes() == ["commits"]
    again = await run_due(LATER + timedelta(minutes=1), only_schema=True, monkeypatch=monkeypatch)
    assert again == []


async def test_a_request_the_nightly_run_already_handled_makes_no_call(
    monkeypatch, fake: FakeGitHub
):
    """The nightly period and a pending request due in one tick: one GitHub check, not two."""
    await request_refresh(NOW)
    outcomes = await run_due(only_schema=True, monkeypatch=monkeypatch)
    assert [(o.period_key, o.status) for o in outcomes] == [
        ("n:2026-11-11", "done"),
        ("r:1", "done"),
    ]
    assert fake.routes() == ["commits", "contents"]
    assert await seqs() == (1, 1)


# ── Settings: validated at start (D-15) ──────────────────────────────────────


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("DB_SCHEMA_REPO", "planktonic"),
        ("DB_SCHEMA_REPO", "owner/.."),
        ("DB_SCHEMA_REPO", "https://github.com/owner/repo"),
        ("DB_SCHEMA_PATH", "/apps/schema.prisma"),
        ("DB_SCHEMA_PATH", "apps/../schema.prisma"),
        ("DB_SCHEMA_PATH", "apps//schema.prisma"),
        ("DB_SCHEMA_PATH", "apps/schema prisma"),
        ("DB_SCHEMA_PATH", "a" * 256),
        ("DB_SCHEMA_BRANCH", "feat/../x"),
        ("DB_SCHEMA_BRANCH", "ma\nin"),
        ("DB_SCHEMA_BRANCH", "x\x00y"),
        ("DB_SCHEMA_BRANCH", "b" * 256),
        ("DB_SCHEMA_BRANCH", "/main"),
    ],
)
def test_bad_db_schema_settings_stop_the_start(key: str, value: str):
    with pytest.raises(ValidationError) as info:
        Settings(**{key: value})
    assert key in str(info.value)


def test_good_db_schema_settings_and_the_off_switch():
    on = Settings(DB_SCHEMA_REPO=" ulbi-project-group-12/planktonic ", DB_SCHEMA_BRANCH="feat/x")
    assert (on.DB_SCHEMA_REPO, on.DB_SCHEMA_BRANCH) == (
        "ulbi-project-group-12/planktonic",
        "feat/x",
    )
    assert on.DB_SCHEMA_PATH == "apps/api/prisma/schema.prisma"
    assert Settings(DB_SCHEMA_REPO="").DB_SCHEMA_REPO == ""
    with pytest.raises(ValidationError):
        Settings(DB_SCHEMA_REPO="o/r", DB_SCHEMA_PATH="")
    assert Settings(DB_SCHEMA_REPO="", DB_SCHEMA_PATH="").DB_SCHEMA_PATH == ""


# ── 11-06: the lead's Resync guards (D-16, T-11-30, T-11-31) ─────────────────

RESYNC = "/api/v1/github/schema/resync"


async def lead_resync(actor, now: datetime):
    async with SessionLocal() as db:
        view = await db_schema_service.request_refresh(db, actor=actor, now=now)
        await db.commit()
    return view


async def mark_handled() -> None:
    """What a worker run does to the counters, without a run."""
    async with SessionLocal() as db:
        st = await db_schema_service.state(db)
        st.handled_seq = st.request_seq
        await db.commit()


async def set_requested_at(at: datetime) -> None:
    async with SessionLocal() as db:
        st = await db_schema_service.state(db)
        st.requested_at = at
        await db.commit()


@pytest.mark.parametrize("who", ["member", "sub_lead"])
@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
async def test_only_a_lead_asks_and_the_role_comes_before_the_off_check(
    member, sub_lead, monkeypatch, who: str, on: bool
):
    actor = {"member": member, "sub_lead": sub_lead}[who]
    monkeypatch.setattr(settings, "DB_SCHEMA_REPO", REPO if on else "")
    with pytest.raises(ForbiddenError):
        await lead_resync(actor, NOW)
    assert await schema_state() is None  # nothing read or written before the role
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await db_schema_service.status_view(db, actor=actor)


@pytest.mark.parametrize("who", ["member", "sub_lead"])
async def test_a_member_or_sub_lead_gets_403_over_rest(
    client: AsyncClient, member_auth, sub_lead_auth, fake: FakeGitHub, who: str
):
    headers = {"member": member_auth, "sub_lead": sub_lead_auth}[who]
    r = await client.post(RESYNC, headers=headers)
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")
    assert await seqs() == (0, 0)


async def test_a_lead_with_the_page_off_gets_409_and_nothing_is_asked(
    client: AsyncClient, lead_auth, lead
):
    assert settings.DB_SCHEMA_REPO == ""
    await request_refresh(NOW)  # a row exists, so "unchanged" is measurable
    before = await seqs()
    r = await client.post(RESYNC, headers=lead_auth)
    assert r.status_code == 409, r.text
    assert r.json() == {
        "detail": "The DB schema page is off on this server: DB_SCHEMA_REPO is empty.",
        "code": "db_schema_off",
    }
    assert await seqs() == before
    with pytest.raises(ConflictError):
        await lead_resync(lead, NOW)


async def test_resyncs_while_one_is_pending_ask_once(
    client: AsyncClient, lead_auth, fake: FakeGitHub
):
    first = await client.post(RESYNC, headers=lead_auth)
    second = await client.post(RESYNC, headers=lead_auth)
    assert (first.status_code, second.status_code) == (202, 202)
    assert first.json()["pending"] is True and second.json() == first.json()
    assert await seqs() == (1, 0)
    assert fake.requests == []


async def test_the_floor_refuses_a_resync_under_30_seconds_and_allows_one_after(
    lead, fake: FakeGitHub
):
    view = await lead_resync(lead, NOW)
    assert view.pending is True and view.requested_at == NOW
    await mark_handled()

    with pytest.raises(RateLimitedError) as info:
        await lead_resync(lead, NOW + timedelta(seconds=10))
    assert info.value.code == "rate_limited"
    assert info.value.detail == (
        "Resync was asked for less than 30 seconds ago. Try again in a moment."
    )
    st = await schema_state()
    assert st is not None and (st.request_seq, st.handled_seq, st.requested_at) == (1, 1, NOW)

    later = NOW + db_schema_service.RESYNC_MIN_INTERVAL + timedelta(seconds=1)
    view = await lead_resync(lead, later)
    assert (view.pending, view.requested_at) == (True, later)
    assert await seqs() == (2, 1)


async def test_the_floor_is_a_429_over_rest_and_changes_nothing(
    client: AsyncClient, lead_auth, fake: FakeGitHub
):
    assert (await client.post(RESYNC, headers=lead_auth)).status_code == 202
    await mark_handled()
    st = await schema_state()
    assert st is not None
    asked_at = st.requested_at
    r = await client.post(RESYNC, headers=lead_auth)
    assert (r.status_code, r.json()["code"]) == (429, "rate_limited")
    st = await schema_state()
    assert st is not None and (st.request_seq, st.handled_seq, st.requested_at) == (
        1,
        1,
        asked_at,
    )

    # 31 seconds later (moved back in the row rather than in time, so the session stays valid).
    assert asked_at is not None
    await set_requested_at(asked_at - timedelta(seconds=31))
    r = await client.post(RESYNC, headers=lead_auth)
    assert r.status_code == 202, r.text
    assert r.json()["pending"] is True
    assert await seqs() == (2, 1)


async def test_a_push_request_also_starts_the_floor(lead, fake: FakeGitHub):
    assert await note(planktonic_push()["payload"]) is True  # requested_at = NOW
    await mark_handled()
    with pytest.raises(RateLimitedError):
        await lead_resync(lead, NOW + timedelta(seconds=10))
    view = await lead_resync(lead, NOW + timedelta(seconds=31))
    assert view.pending is True
    assert await seqs() == (2, 1)
