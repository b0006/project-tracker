"""The database schema page's state and rules (Phase 11, D-02, D-07, D-14).

The worker's network job `db_schema_refresh` keeps the read-only Docs page `generated/db-schema`
current from the product repository's Prisma schema (`DB_SCHEMA_REPO`, `DB_SCHEMA_BRANCH`,
`DB_SCHEMA_PATH`). This module holds what the job decides with the database; the GitHub calls,
the parse and the render happen in `worker/runners.refresh_db_schema` with no session open:

1. `begin_check` reads the one `db_schema_state` row (created on first use, like
   `telegram_state`) and whether the page exists, into a frozen `CheckPlan`; the runner commits.
2. The runner asks GitHub for the newest commit of the path and fetches the file only when the
   commit, `schema_doc.GENERATOR_VERSION`, the repo/branch/path key or the page's presence
   changed.
3. `finish_check` writes the page through `docs_service.write_generated_page` (the only writer;
   an unchanged schema writes nothing but the check time) and the state, or `record_error`
   writes the state alone with an error code: a failure never touches the last good page.

Requests: a push that may touch the file (`note_push`, in the inbox transaction) and the lead's
Resync (`request_refresh`, `POST /github/schema/resync`) `bump` `request_seq`; while a request is
pending (`request_seq > handled_seq`) it is not bumped again, so a burst of pushes gives one run.
A run marks every request up to the `request_seq` it read handled, success or not. The Resync
never calls GitHub (the worker does) and has a floor: nothing pending and the last request less
than `RESYNC_MIN_INTERVAL` ago is 429 `rate_limited` (D-16), so repeated clicks cannot spend
GitHub's anonymous quota. `status_view` is the lead's `db_schema` block on `GET /github/status`.

Only flushes; imports no HTTP client and no worker module. Counts and codes only: no message,
URL, header or GitHub response text is stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import schema_doc
from ..core.config import settings
from ..core.errors import ConflictError, RateLimitedError
from ..models import DbSchemaState, DocPage
from . import docs_service, github_parser
from .authz import Actor, require_lead

PAGE_PATH = "generated/db-schema"
JOB_NAME = "db_schema_refresh"

# Every code a failed check records (and the jobs view and the lead's status show).
ERROR_CODES = (
    "schema_not_found",
    "schema_too_large",
    "schema_not_text",
    "github_rate_limited",
    "github_token_rejected",
    "github_unavailable",
    "page_path_taken",
    # The file is under 512 KB but its page is over `docs_service.GENERATED_BODY_MAX` (IN-02).
    "schema_page_too_long",
    # A failure with no code of its own (a lock, a bug): recorded so the request is spent (WR-01).
    "internal_error",
)

# Codes whose scheduled run is not retried 60 s later (review IN-03): a retry inside the same
# rate-limit hour only spends more of the anonymous quota. The next push, Resync or nightly
# period tries again.
NO_RETRY_CODES = frozenset({"github_rate_limited"})

Outcome = Literal["updated", "unchanged"]

# The lead's Resync floor (D-16): with nothing pending, a new request this soon after the last one
# (a Resync or a push) is 429 `rate_limited`.
RESYNC_MIN_INTERVAL = timedelta(seconds=30)

OFF_DETAIL = "The DB schema page is off on this server: DB_SCHEMA_REPO is empty."
TOO_SOON_DETAIL = "Resync was asked for less than 30 seconds ago. Try again in a moment."


class DbSchemaRefreshError(Exception):
    """A failed check, carrying only its code (one of `ERROR_CODES`): `str()` is the code, so the
    scheduled run's stored error never holds GitHub's text, a URL or the token."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def enabled() -> bool:
    """The refresh is on when `DB_SCHEMA_REPO` is set (no token needed)."""
    return bool(settings.DB_SCHEMA_REPO)


def source_key() -> str:
    """The configured repo, branch and path joined with `|`: a change refetches the file."""
    return f"{settings.DB_SCHEMA_REPO}|{settings.DB_SCHEMA_BRANCH}|{settings.DB_SCHEMA_PATH}"


async def state(db: AsyncSession) -> DbSchemaState:
    """The `db_schema_state` row (`id = 1`), created on first use. Only flushes."""
    row = await db.get(DbSchemaState, 1)
    if row is not None:
        return row
    await db.execute(
        sqlite_insert(DbSchemaState)
        .values(id=1, request_seq=0, handled_seq=0)
        .on_conflict_do_nothing(index_elements=["id"])
    )
    row = await db.get(DbSchemaState, 1)
    assert row is not None
    return row


def pending(st: DbSchemaState) -> bool:
    """A refresh was asked for and no run has handled it yet."""
    return st.request_seq > st.handled_seq


async def bump(db: AsyncSession, *, now: datetime) -> bool:
    """Ask for a refresh. A request already pending is left as it is (bursts coalesce); True when
    this call added one. Only flushes."""
    st = await state(db)
    if pending(st):
        return False
    st.request_seq += 1
    st.requested_at = now
    await db.flush()
    return True


@dataclass(frozen=True)
class DbSchemaStatusView:
    """The lead's `db_schema` block (D-07, D-16): the configuration as the configured public
    names only (null while off), whether a check is waiting for the worker, and the last check:
    its time, outcome, error **code**, commit and the last success. Never a token, URL or body."""

    enabled: bool
    repo: str | None
    path: str | None
    branch: str | None
    page_path: str
    pending: bool
    requested_at: datetime | None
    checked_at: datetime | None
    outcome: str | None
    error: str | None
    commit_sha: str | None
    commit_at: datetime | None
    ok_at: datetime | None


def _view(st: DbSchemaState) -> DbSchemaStatusView:
    on = enabled()
    return DbSchemaStatusView(
        enabled=on,
        repo=settings.DB_SCHEMA_REPO if on else None,
        path=settings.DB_SCHEMA_PATH if on else None,
        branch=(settings.DB_SCHEMA_BRANCH or None) if on else None,
        page_path=PAGE_PATH,
        # While off the worker never runs the job, so nothing is waiting for it.
        pending=on and pending(st),
        requested_at=st.requested_at,
        checked_at=st.checked_at,
        outcome=st.outcome,
        error=st.error if st.error in ERROR_CODES else None,
        commit_sha=st.commit_sha,
        commit_at=st.commit_at,
        ok_at=st.ok_at,
    )


async def status_view(db: AsyncSession, *, actor: Actor) -> DbSchemaStatusView:
    """The lead's status block. `require_lead` first. Only flushes (it may create the row)."""
    require_lead(actor)
    return _view(await state(db))


async def request_refresh(db: AsyncSession, *, actor: Actor, now: datetime) -> DbSchemaStatusView:
    """The lead's Resync (D-16): ask the worker for a check, never GitHub. Checks in order: the
    role (403 `forbidden`, before anything else), the page is on (409 `db_schema_off`), a request
    already pending (answered as it is, nothing new asked), the floor (429 `rate_limited` when the
    last request is under `RESYNC_MIN_INTERVAL` old; nothing changes), then `bump`. Only
    flushes."""
    require_lead(actor)
    if not enabled():
        raise ConflictError("db_schema_off", OFF_DETAIL)
    st = await state(db)
    if pending(st):
        return _view(st)
    if st.requested_at is not None and now - st.requested_at < RESYNC_MIN_INTERVAL:
        raise RateLimitedError("rate_limited", TOO_SOON_DETAIL)
    await bump(db, now=now)
    return _view(st)


@dataclass(frozen=True)
class CheckPlan:
    """What a run read before it went to GitHub: the request it handles (`seq`), the settings,
    and the facts of the last good check that decide whether the file must be fetched."""

    seq: int
    repo: str
    branch: str | None
    path: str
    source_key: str
    commit_sha: str | None
    generator_version: int | None
    page_ok: bool

    def unchanged(self, commit_sha: str) -> bool:
        """The page is current for `commit_sha`: same commit, generator, settings, and the page
        is there (a deleted or archived page is rewritten)."""
        return (
            self.page_ok
            and self.commit_sha == commit_sha
            and self.generator_version == schema_doc.GENERATOR_VERSION
            and self.source_key == source_key()
        )


async def begin_check(db: AsyncSession) -> CheckPlan:
    """Read the state and the page's presence for one run. Only flushes (it may create the row)."""
    st = await state(db)
    page = (await db.execute(select(DocPage).where(DocPage.path == PAGE_PATH))).scalar_one_or_none()
    page_ok = (
        page is not None
        and page.source == docs_service.GENERATED_SOURCE
        and page.archived_at is None
        and page.current_version > 0
    )
    return CheckPlan(
        seq=st.request_seq,
        repo=settings.DB_SCHEMA_REPO,
        branch=settings.DB_SCHEMA_BRANCH or None,
        path=settings.DB_SCHEMA_PATH,
        source_key=st.source_key or "",
        commit_sha=st.commit_sha,
        generator_version=st.generator_version,
        page_ok=page_ok,
    )


def _handled(st: DbSchemaState, plan: CheckPlan) -> None:
    st.handled_seq = max(st.handled_seq, plan.seq)


async def finish_check(
    db: AsyncSession,
    *,
    plan: CheckPlan,
    now: datetime,
    commit_sha: str,
    commit_at: datetime | None,
    blob_sha: str | None,
    body_md: str | None,
) -> Outcome:
    """Record a good check. `body_md` None means the schema is unchanged (nothing fetched): no
    page write. Otherwise the page is written through `write_generated_page` (a body equal to the
    current one still writes no version). Raises the writer's `doc_path_taken` / `doc_too_long`
    for the runner to map. Only flushes."""
    outcome: Outcome = "unchanged"
    if body_md is not None:
        written = await docs_service.write_generated_page(
            db,
            path=PAGE_PATH,
            title=schema_doc.page_title(plan.repo),
            body_md=body_md,
            source_ref=commit_sha,
            now=now,
        )
        outcome = "unchanged" if written == "unchanged" else "updated"
    st = await state(db)
    st.checked_at = now
    st.ok_at = now
    st.outcome = outcome
    st.error = None
    st.commit_sha = commit_sha
    if body_md is not None:
        st.commit_at = commit_at
        st.blob_sha = blob_sha
    st.source_key = source_key()
    st.generator_version = schema_doc.GENERATOR_VERSION
    _handled(st, plan)
    await db.flush()
    return outcome


async def record_error(db: AsyncSession, *, plan: CheckPlan, code: str, now: datetime) -> None:
    """Record a failed check: the time, outcome `error` and the code. The page and the last good
    commit facts stay as they are; the request is handled (the nightly run tries again). Only
    flushes."""
    if code not in ERROR_CODES:
        code = "internal_error"
    st = await state(db)
    st.checked_at = now
    st.outcome = "error"
    st.error = code
    _handled(st, plan)
    await db.flush()


async def note_push(db: AsyncSession, payload: dict[str, Any], *, now: datetime) -> bool:
    """A stored `push` delivery, in the inbox transaction: ask for a refresh when it went to
    `DB_SCHEMA_REPO` (case-insensitive) on `DB_SCHEMA_BRANCH` (or the payload's default branch)
    and `push_touches` says `yes` or `unknown`. Payload fields are only compared with the
    settings, never used to build a request. No network. True when a request was added."""
    if not enabled():
        return False
    repo = payload.get("repository")
    repo = repo if isinstance(repo, dict) else {}
    full_name = repo.get("full_name")
    if not isinstance(full_name, str) or full_name.casefold() != settings.DB_SCHEMA_REPO.casefold():
        return False
    branch = settings.DB_SCHEMA_BRANCH or repo.get("default_branch")
    if not isinstance(branch, str) or not branch or payload.get("ref") != f"refs/heads/{branch}":
        return False
    if github_parser.push_touches(payload, path=settings.DB_SCHEMA_PATH) == "no":
        return False
    return await bump(db, now=now)


async def apply_local_file(db: AsyncSession, *, body_md: str, title: str, now: datetime) -> Outcome:
    """The dev CLI's `db-schema-refresh --file`: write the page from a local file (no commit) and
    record it with `source_key = "file"` and no commit or generator facts, so the next real check
    always refetches. Only flushes."""
    written = await docs_service.write_generated_page(
        db, path=PAGE_PATH, title=title, body_md=body_md, source_ref=None, now=now
    )
    outcome: Outcome = "unchanged" if written == "unchanged" else "updated"
    st = await state(db)
    st.checked_at = now
    st.ok_at = now
    st.outcome = outcome
    st.error = None
    st.source_key = "file"
    st.commit_sha = None
    st.commit_at = None
    st.blob_sha = None
    st.generator_version = None
    await db.flush()
    return outcome
