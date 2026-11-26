"""Adapters that talk to GitHub (D-22, RESEARCH Pattern 8, Pitfall 8).

Every runner here follows one shape: read what it needs in one short session and commit; then
do the network work with **no session open**; then write, one short transaction per unit (a
ticket). A session never stays open across an await on the network: every transaction is
BEGIN IMMEDIATE (`core/db.py`), so a session held during a slow GitHub call would block the
webhook receiver, MCP and the UI, and fail them past `busy_timeout`.

Like the CLI and the worker loop, these are adapters: they own `commit()` / `rollback()`; the
services they call (`github_service`) stay flush-only and import no HTTP client.

`reconcile` is the resync every recovery path reuses (REST `POST /github/resync`, later the CLI
and the nightly job). Without a client (no `GITHUB_TOKEN`, D-24) it recomputes each ticket from
the stored snapshots (`mode="recompute_only"`). With one it fetches every linked PR (pull,
reviews, check suites and combined status for the head sha) and branch with bounded concurrency
and no session open, converts the answers with the `github_parser.*_from_rest` functions, and
only then applies them ticket by ticket (`mode="fetched"`). Resync all also lists the open PRs
of every known repo (`list_open_pulls`) and applies the ones its scope did not cover, so a PR
whose `opened` delivery was lost gets linked by key. A ticket is not started when it would
likely end past the budget (40 s behind the proxy, 600 s for the CLI and the nightly job), and
the result then says `incomplete`.

Shutdown (WR-06): the worker passes its `stop` event to `reconcile` and `sweep_deliveries`. Once it
is set, in-flight GitHub requests are cancelled, no further ticket is written and no further
redelivery is requested, and the runner raises `Interrupted`, so SIGTERM ends a 10-minute nightly
run within Docker's 30 s grace period. Every ticket already written stays committed. REST and the
CLI pass no event.

`refresh_db_schema` (Phase 11, D-02, D-14) keeps the generated Docs page `generated/db-schema`
current: it reads `db_schema_service.begin_check` in one short session, then with no session
asks GitHub for the newest commit of `DB_SCHEMA_PATH`, fetches the file only when something
changed, parses and renders it, and writes the page and the state in one more short session.

Errors: a one-ticket resync raises the first GitHub error before anything is written, so it
changes nothing (the REST adapter maps it to a 502 code). Resync all counts a ticket whose fetch
failed (`tickets_failed`) and goes on, except a rejected token (401), which aborts the whole run
before any write. Logs carry ticket keys and error codes only, never a token, header or body.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core import prisma_schema, schema_doc
from ..core.errors import ConflictError, UnprocessableError
from ..integrations.github_client import (
    FileRefused,
    GitHubClient,
    GitHubError,
    GitHubForbidden,
    GitHubNotFound,
    GitHubRateLimited,
    GitHubTokenRejected,
    GitHubUnavailable,
    GitHubUnprocessable,
    HookDelivery,
    InvalidRepoError,
)
from ..models import GithubDelivery
from ..services import db_schema_service, github_parser, github_service
from ..services.authz import Actor
from ..services.github_parser import PrSnapshot
from ..services.github_service import (
    FetchedBranch,
    FetchedPr,
    FetchedTicket,
    ReconcileScope,
    ScopeBranch,
    ScopePr,
    ScopeTicket,
    TicketOutcome,
)
from .errors import Interrupted

log = logging.getLogger("tracker.worker")

# Defined here, not imported from `scheduler`: the scheduler's jobs call these runners.
SessionFactory = async_sessionmaker[AsyncSession]

# A monotonic clock in seconds (`time.monotonic`; tests pass a fake one).
Clock = Callable[[], float]
# The budget of the runs nobody waits on behind a proxy: the CLI and the nightly job.
OFFLINE_BUDGET_SECONDS = 600.0


def _check_stop(stop: asyncio.Event | None) -> None:
    if stop is not None and stop.is_set():
        raise Interrupted()


async def _until_stopped[T](work: Coroutine[Any, Any, T], stop: asyncio.Event | None) -> T:
    """Await `work` (network only, no session open), or cancel it and raise `Interrupted` as soon
    as `stop` is set, so one slow GitHub request cannot outlast the shutdown grace period."""
    if stop is None:
        return await work
    if stop.is_set():
        work.close()
        raise Interrupted()
    task = asyncio.ensure_future(work)
    waiter = asyncio.ensure_future(stop.wait())
    try:
        await asyncio.wait({task, waiter}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        waiter.cancel()
        if not task.done():
            task.cancel()
            # Whatever the cancelled work raises on its way out is moot: the run is interrupted.
            await asyncio.gather(task, return_exceptions=True)
    if task.cancelled():
        raise Interrupted()
    return task.result()


@dataclass
class ReconcileResult:
    """What one reconcile did. `incomplete` is true when the time budget ran out before every
    ticket in the scope was checked (the nightly job finishes the rest). A ticket counts once
    however many units touched it (its own links, then a discovered PR naming it)."""

    mode: Literal["fetched", "recompute_only"]
    tickets_checked: int = 0
    tickets_moved: int = 0
    tickets_failed: int = 0
    incomplete: bool = False
    moved: list[TicketOutcome] = field(default_factory=list)
    held: list[TicketOutcome] = field(default_factory=list)
    _checked: set[int] = field(default_factory=set, repr=False)

    def record(self, outcome: TicketOutcome) -> None:
        tid = outcome.ticket_id
        if tid not in self._checked:
            self._checked.add(tid)
            self.tickets_checked += 1
        prev = next((o for o in self.moved if o.ticket_id == tid), None)
        if outcome.moved is not None:
            self.held = [o for o in self.held if o.ticket_id != tid]
            if prev is None:
                self.tickets_moved += 1
                self.moved.append(outcome)
            elif prev.moved is not None:  # moved twice in one run: report first → last
                merged = replace(outcome, moved=(prev.moved[0], outcome.moved[1]))
                self.moved[self.moved.index(prev)] = merged
        elif outcome.held is not None and prev is None:
            if all(o.ticket_id != tid for o in self.held):
                self.held.append(outcome)


async def _read_scope(
    session_factory: SessionFactory, *, actor: Actor, ticket_ref: str | int | None
) -> ReconcileScope:
    async with session_factory() as db:
        scope = await github_service.reconcile_scope(db, actor=actor, ticket_ref=ticket_ref)
        await db.commit()
    return scope


# ── Fetching (no session is open in this section) ─────────────────────────────────────────


async def fetch_pr(client: GitHubClient, repo: str, number: int) -> PrSnapshot:
    """`GET /pulls/{number}` as the webhook snapshot. Call it with no session open. An answer
    the parser cannot read counts as GitHub being unavailable (never echoed)."""
    pull = await client.get_pull(repo, number)
    try:
        return github_parser.pr_snapshot_from_rest(pull)
    except ValueError:
        raise GitHubUnavailable(status=200) from None


_MISSING: Any = object()  # a CI call answered 404: no CI answer for this PR (IN-02 R2)


class _Fetcher:
    """Fetches the scope's links, each PR and branch once even when tickets share it, with at
    most `concurrency` GitHub requests in flight."""

    def __init__(self, client: GitHubClient, concurrency: int) -> None:
        self._client = client
        self._sem = asyncio.Semaphore(max(1, concurrency))
        self._prs: dict[tuple[str, int], asyncio.Task[FetchedPr | None]] = {}
        self._branches: dict[tuple[str, str], asyncio.Task[FetchedBranch | None]] = {}
        self._repos: dict[str, asyncio.Task[bool]] = {}

    async def call[T](self, fn: Callable[[], Awaitable[T]]) -> T:
        async with self._sem:
            return await fn()

    async def _pr(self, pr: ScopePr) -> FetchedPr | None:
        c = self._client
        try:
            try:
                snap = await self.call(lambda: fetch_pr(c, pr.repo, pr.number))
            except GitHubNotFound:
                # Deleted, transferred, or in a repository the token cannot see (WR-05): keep
                # the stored snapshot and go on with the ticket's other links.
                log.warning("reconcile skipped %s#%s: not visible to the token", pr.repo, pr.number)
                return None
            # The PR itself answered, so its state applies even when a side call 404s (IN-02
            # R2; e.g. a head commit GitHub no longer resolves): no reviews, or no CI answer
            # (`ci_complete=False`, so the stored CI stays), instead of dropping the merge.
            reviews = await self._unless_missing(
                lambda: c.list_reviews(pr.repo, pr.number), [], pr, "reviews"
            )
            # The CI answer is no newer than this: `replace_ci` keeps stored entries updated
            # after it (a suite the worker applied while this run was still fetching, WR-02 R2).
            fetched_at = datetime.now(UTC)
            suites = await self._unless_missing(
                lambda: c.check_suites(pr.repo, snap.head_sha), _MISSING, pr, "check suites"
            )
            status = await self._unless_missing(
                lambda: c.combined_status(pr.repo, snap.head_sha), _MISSING, pr, "status"
            )
        except InvalidRepoError:
            # A stored value GitHub would not accept in a path: keep what we have.
            log.warning("reconcile skipped %s#%s: not a valid GitHub path", pr.repo, pr.number)
            return None
        # A 404 side gives no facts; the other side's facts are folded in, never replaced.
        ci_complete = suites is not None and suites is not _MISSING and status is not _MISSING
        suites = None if suites is _MISSING else suites
        status = None if status is _MISSING else status
        try:
            review_facts = github_parser.review_facts_from_rest(
                pr.repo, pr.number, reviews, pr=snap
            )
            ci = github_parser.ci_facts_from_rest(pr.repo, snap.head_sha, suites, status)
        except ValueError:
            raise GitHubUnavailable(status=200) from None
        return FetchedPr(
            snapshot=snap,
            reviews=tuple(review_facts),
            ci=tuple(ci),
            ci_complete=ci_complete,
            fetched_at=fetched_at,
        )

    async def _unless_missing[T, D](
        self, fn: Callable[[], Awaitable[T]], default: D, pr: ScopePr, what: str
    ) -> T | D:
        try:
            return await self.call(fn)
        except GitHubNotFound:
            log.warning("reconcile: %s of %s#%s answered 404", what, pr.repo, pr.number)
            return default

    def _repo_visible(self, repo: str) -> asyncio.Task[bool]:
        """Whether the token can see `repo`, asked once per run and only when a branch 404s."""
        key = repo.lower()
        if key not in self._repos:
            c = self._client
            self._repos[key] = asyncio.ensure_future(self.call(lambda: c.repo_visible(repo)))
        return self._repos[key]

    async def _branch(self, branch: ScopeBranch) -> FetchedBranch | None:
        c = self._client
        try:
            exists = await self.call(lambda: c.branch_exists(branch.repo, branch.ref))
            # A 404 is "deleted" only in a repository the token can see (WR-05): otherwise a
            # token scoped to other repositories would close every live branch link nightly.
            if not exists and not await self._repo_visible(branch.repo):
                log.warning("reconcile skipped the branches of %s: not visible", branch.repo)
                return None
        except InvalidRepoError:
            log.warning("reconcile skipped a branch of %s: not a valid GitHub path", branch.repo)
            return None
        return FetchedBranch(repo=branch.repo, ref=branch.ref, exists=exists)

    async def ticket(self, ticket: ScopeTicket) -> FetchedTicket:
        """Everything for one ticket, or the first GitHub error (a rejected token first)."""
        pr_tasks = []
        for p in ticket.prs:
            if (p.repo, p.number) not in self._prs:
                self._prs[(p.repo, p.number)] = asyncio.ensure_future(self._pr(p))
            pr_tasks.append(self._prs[(p.repo, p.number)])
        branch_tasks = []
        for b in ticket.branches:
            if (b.repo, b.ref) not in self._branches:
                self._branches[(b.repo, b.ref)] = asyncio.ensure_future(self._branch(b))
            branch_tasks.append(self._branches[(b.repo, b.ref)])
        results = await asyncio.gather(*pr_tasks, *branch_tasks, return_exceptions=True)
        errors = [r for r in results if isinstance(r, BaseException)]
        if errors:
            raise next((e for e in errors if isinstance(e, GitHubTokenRejected)), errors[0])
        prs = tuple(r for r in results[: len(pr_tasks)] if isinstance(r, FetchedPr))
        branches = tuple(r for r in results[len(pr_tasks) :] if isinstance(r, FetchedBranch))
        return FetchedTicket(ticket_id=ticket.ticket_id, prs=prs, branches=branches)

    def discard(self) -> None:
        """Cancel what is still running after an abort and mark finished errors as seen, so
        nothing outlives the run or logs "exception was never retrieved"."""
        for task in (*self._prs.values(), *self._branches.values(), *self._repos.values()):
            if not task.done():
                task.cancel()
            elif not task.cancelled():
                task.exception()


def _first_error(group: BaseExceptionGroup) -> BaseException:
    errors = list(group.exceptions)
    return next((e for e in errors if isinstance(e, GitHubTokenRejected)), errors[0])


async def _fetch_scope(
    fetcher: _Fetcher,
    scope: ReconcileScope,
    result: ReconcileResult,
    *,
    deadline: float,
    concurrency: int,
    clock: Clock,
) -> list[tuple[ScopeTicket, FetchedTicket]]:
    """Fetch the scope's tickets, up to `concurrency` at once, until the budget runs out.

    The budget is checked before each ticket starts: a ticket is not started when it would
    likely end past the deadline (now + the slowest ticket so far), so the call stays inside
    the proxy timeout (T-04-25). A one-ticket scope raises its error; otherwise a failed ticket
    is counted and the run goes on, except a rejected token, which raises."""
    fetched: list[tuple[ScopeTicket, FetchedTicket]] = []
    pending = deque(scope.tickets)
    slowest = 0.0

    async def worker() -> None:
        nonlocal slowest
        while pending:
            if clock() + slowest > deadline:
                result.incomplete = True
                return
            ticket = pending.popleft()
            started = clock()
            try:
                answer = await fetcher.ticket(ticket)
            except GitHubError as exc:
                if scope.single or isinstance(exc, GitHubTokenRejected):
                    raise
                log.warning("reconcile of %s failed: %s", ticket.key, exc.code)
                result.tickets_failed += 1
                continue
            finally:
                slowest = max(slowest, clock() - started)
            fetched.append((ticket, answer))

    try:
        async with asyncio.TaskGroup() as group:
            for _ in range(min(max(1, concurrency), len(scope.tickets))):
                group.create_task(worker())
    except BaseExceptionGroup as group_error:
        raise _first_error(group_error) from None
    # Keep the scope order whatever order the answers came in.
    order = {t.ticket_id: i for i, t in enumerate(scope.tickets)}
    return sorted(fetched, key=lambda pair: order[pair[0].ticket_id])


async def _discover(
    fetcher: _Fetcher, client: GitHubClient, scope: ReconcileScope
) -> list[PrSnapshot]:
    """Resync all: the open PRs of every known repo that the scope does not already cover, so
    a PR whose `opened` delivery was lost (beyond the redelivery window) gets linked by key
    (RESEARCH Pattern 8 step 2). A rejected token raises; any other error skips that repo."""
    covered = {(p.repo.lower(), p.number) for t in scope.tickets for p in t.prs}

    async def one(repo: str) -> list[PrSnapshot]:
        try:
            pulls = await fetcher.call(lambda: client.list_open_pulls(repo))
        except GitHubTokenRejected:
            raise
        except (GitHubError, InvalidRepoError) as exc:
            log.warning(
                "reconcile could not list the open PRs of %s: %s",
                repo,
                getattr(exc, "code", "invalid_repo"),
            )
            return []
        snaps: list[PrSnapshot] = []
        for pull in pulls:
            try:
                snap = github_parser.pr_snapshot_from_rest(pull)
            except ValueError:
                log.warning("reconcile skipped an unreadable open PR of %s", repo)
                continue
            if snap.repo.lower() != repo.lower() or (repo.lower(), snap.number) in covered:
                continue
            snaps.append(snap)
        return snaps

    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(one(repo)) for repo in scope.repos]
    except BaseExceptionGroup as group_error:
        raise _first_error(group_error) from None
    return [snap for task in tasks for snap in task.result()]


# ── The runner ───────────────────────────────────────────────────────────────────────────────


async def _apply_each(
    session_factory: SessionFactory,
    scope: ReconcileScope,
    result: ReconcileResult,
    units: list[tuple[ScopeTicket, Callable[..., Awaitable[TicketOutcome]]]],
    *,
    deadline: float | None,
    clock: Clock,
    stop: asyncio.Event | None = None,
) -> None:
    """Run each unit in its own fresh session and commit it (one short transaction per ticket).
    A one-ticket scope raises; otherwise a failed unit is rolled back, counted and skipped.
    `stop` is checked before each unit: the units already committed stay."""
    for ticket, unit in units:
        _check_stop(stop)
        if deadline is not None and clock() > deadline:
            result.incomplete = True
            break
        async with session_factory() as db:
            try:
                outcome = await unit(db)
                await db.commit()
            except Exception:
                await db.rollback()
                if scope.single:
                    raise
                log.warning("reconcile of %s failed", ticket.key, exc_info=True)
                result.tickets_failed += 1
                continue
        result.record(outcome)


async def _apply_discovered(
    session_factory: SessionFactory,
    result: ReconcileResult,
    snaps: list[PrSnapshot],
    *,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    """Each discovered PR in its own short transaction; a failure is counted and skipped."""
    for snap in snaps:
        _check_stop(stop)
        async with session_factory() as db:
            try:
                outcomes = await github_service.apply_discovered(db, snap=snap, now=now)
                await db.commit()
            except Exception:
                await db.rollback()
                log.warning("reconcile of %s#%s failed", snap.repo, snap.number, exc_info=True)
                result.tickets_failed += 1
                continue
        for outcome in outcomes:
            result.record(outcome)


async def reconcile(
    session_factory: SessionFactory,
    *,
    actor: Actor,
    ticket_ref: str | int | None,
    client: GitHubClient | None,
    now: datetime | None = None,
    budget_seconds: float = 40.0,
    concurrency: int = 4,
    clock: Clock = time.monotonic,
    stop: asyncio.Event | None = None,
) -> ReconcileResult:
    """Resync one ticket (`ticket_ref`) or every open ticket with links (`None`).

    The scope is read (and authorized: lead or SYSTEM) in its own session. Without a client each
    ticket is recomputed from the stored snapshots; with one, the scope is fetched first (no
    session open, at most `concurrency` requests in flight), together with the open PRs of
    every known repo for resync all, and then applied. Either way each ticket (and each
    discovered PR) is written in a fresh session and committed on its own. No new ticket is
    started once it would end past `budget_seconds` (`incomplete`). `clock` is
    `time.monotonic`; tests pass a fake one. When `stop` (the worker's shutdown event) is set,
    the fetches are cancelled, no further unit is written and `Interrupted` is raised.
    """
    at = now or datetime.now(UTC)
    scope = await _read_scope(session_factory, actor=actor, ticket_ref=ticket_ref)
    deadline = clock() + budget_seconds
    if client is None:
        result = ReconcileResult(mode="recompute_only")
        units = [
            (
                t,
                lambda db, tid=t.ticket_id: github_service.recompute_stored(
                    db, ticket_id=tid, now=at
                ),
            )
            for t in scope.tickets
        ]
        await _apply_each(
            session_factory, scope, result, units, deadline=deadline, clock=clock, stop=stop
        )
        return result

    result = ReconcileResult(mode="fetched")
    fetcher = _Fetcher(client, concurrency)
    try:
        discovered = (
            [] if scope.single else await _until_stopped(_discover(fetcher, client, scope), stop)
        )
        fetched = await _until_stopped(
            _fetch_scope(
                fetcher, scope, result, deadline=deadline, concurrency=concurrency, clock=clock
            ),
            stop,
        )
    finally:
        fetcher.discard()
    units = [
        (
            t,
            lambda db, f=f: github_service.apply_reconciled(
                db, ticket_id=f.ticket_id, fetched=f, now=at
            ),
        )
        for t, f in fetched
    ]
    # Every fetch is done: the writes are short and all run, even past the budget (not past a
    # shutdown: `stop` is checked before each one).
    await _apply_each(session_factory, scope, result, units, deadline=None, clock=clock, stop=stop)
    await _apply_discovered(session_factory, result, discovered, now=at, stop=stop)
    return result


# ── The missed-delivery sweep (D-23, RESEARCH Pattern 9) ───────────────────────────────────

# GitHub redelivers only the last 3 days; secondary rate limits make 20 POSTs per run plenty
# (a run every 30 minutes); a delivery GitHub tried in the last 30 minutes (often our previous
# sweep's redelivery) may still be on its way.
SWEEP_WINDOW = timedelta(days=3)
SWEEP_MAX_REDELIVERIES = 20
SWEEP_QUIET = timedelta(minutes=30)
_GUID_LOOKUP_CHUNK = 500
# Our receiver's deterministic refusals (WR-04): 400 `invalid_delivery`, 413 `payload_too_large`,
# 415 `unsupported_media_type`. A redelivery gets the same answer, so such a guid is never asked
# for again. 401 and 503 stay eligible: a fixed secret makes them succeed.
SWEEP_PERMANENT_STATUSES = frozenset({400, 413, 415})
# Redeliveries per guid before the sweep gives up on it, so failing guids cannot crowd newer
# misses out of the 20-a-run cap for three days. A guid's own redelivery is an attempt younger
# than `SWEEP_QUIET` at the next half-hourly sweep, so a guid is redelivered about once an hour:
# the cap covers about six hours of outage, not three (IN-03 R2). 401 and 503 attempts count too
# (a botched secret rotation); a longer outage is healed only by the nightly reconcile.
SWEEP_MAX_REDELIVERIES_PER_GUID = 6


@dataclass
class SweepResult:
    """What one sweep did: `listed` attempts read back to the window, `eligible` guids (not in
    the inbox, no 2xx attempt, none younger than 30 min, not given up), `given_up` guids skipped
    for good (our receiver refused the newest attempt deterministically, or the guid was already
    redelivered `SWEEP_MAX_REDELIVERIES_PER_GUID` times), `redelivered` (GitHub accepted the
    request) and `failed` (GitHub refused one; the rest went on)."""

    listed: int = 0
    eligible: int = 0
    given_up: int = 0
    redelivered: int = 0
    failed: int = 0


def _newest(tries: list[HookDelivery]) -> HookDelivery:
    return max(tries, key=lambda t: (t.delivered_at, int(t.id)))


def _given_up(tries: list[HookDelivery]) -> bool:
    """A guid the sweep no longer asks for (WR-04)."""
    return (
        _newest(tries).status_code in SWEEP_PERMANENT_STATUSES
        or sum(t.redelivery for t in tries) >= SWEEP_MAX_REDELIVERIES_PER_GUID
    )


async def _known_guids(session_factory: SessionFactory, guids: list[str]) -> set[str]:
    """The guids already in `github_deliveries`, in one short read transaction."""
    known: set[str] = set()
    async with session_factory() as db:
        for i in range(0, len(guids), _GUID_LOOKUP_CHUNK):
            chunk = guids[i : i + _GUID_LOOKUP_CHUNK]
            rows = await db.execute(
                select(GithubDelivery.delivery_id).where(GithubDelivery.delivery_id.in_(chunk))
            )
            known.update(rows.scalars())
        await db.commit()
    return known


async def sweep_deliveries(
    session_factory: SessionFactory,
    *,
    client: GitHubClient,
    scope: str,
    hook_id: str,
    org: str | None,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> SweepResult:
    """Ask GitHub to redeliver what it failed to deliver to us (D-23).

    Lists the hook's deliveries newest first back to `now - 3 days` (no session open), groups
    the attempts by guid and keeps a guid only when it has no 2xx attempt and no attempt younger
    than 30 minutes, and gives up on a guid our receiver refused deterministically (400, 413,
    415) or that was already redelivered `SWEEP_MAX_REDELIVERIES_PER_GUID` times (WR-04); one
    short read drops the guids the inbox already has. Then up to
    `SWEEP_MAX_REDELIVERIES` guids, oldest first (they leave GitHub's window first), are
    redelivered through their newest attempt id. A rejected token, a missing permission or a
    rate limit ends the run (raised); a refused single redelivery is counted and the rest go on.
    `stop` (the worker's shutdown event) cancels the listing and ends the redeliveries early with
    `Interrupted`.
    """
    attempts = await _until_stopped(
        client.list_deliveries(scope, hook_id, since=now - SWEEP_WINDOW, org=org), stop
    )
    result = SweepResult(listed=len(attempts))
    by_guid: dict[str, list[HookDelivery]] = {}
    for attempt in attempts:
        by_guid.setdefault(attempt.guid, []).append(attempt)
    missed = {
        guid: tries
        for guid, tries in by_guid.items()
        if not any(200 <= t.status_code < 300 for t in tries)
        and all(t.delivered_at <= now - SWEEP_QUIET for t in tries)
    }
    candidates = {guid: tries for guid, tries in missed.items() if not _given_up(tries)}
    result.given_up = len(missed) - len(candidates)
    known = await _known_guids(session_factory, sorted(candidates)) if candidates else set()
    eligible = sorted(
        (_newest(tries) for guid, tries in candidates.items() if guid not in known),
        key=lambda t: (min(x.delivered_at for x in by_guid[t.guid]), int(t.id)),
    )
    result.eligible = len(eligible)
    for newest in eligible[:SWEEP_MAX_REDELIVERIES]:
        try:
            await _until_stopped(client.redeliver(scope, hook_id, newest.id, org=org), stop)
        except (GitHubTokenRejected, GitHubForbidden, GitHubRateLimited):
            raise
        except GitHubError as exc:
            log.warning("redelivery of %s refused: %s", newest.guid, exc.code)
            result.failed += 1
            continue
        result.redelivered += 1
    log.info(
        "delivery sweep: %s attempts, %s eligible, %s given up, %s redelivered, %s refused",
        result.listed,
        result.eligible,
        result.given_up,
        result.redelivered,
        result.failed,
    )
    return result


# ── Org invite (D-20) ─────────────────────────────────────────────────────────────────────


InviteStatus = Literal["invited", "already_member", "failed"]
InviteReason = Literal["user_not_found", "forbidden", "rate_limited", "other", "no_token"]


@dataclass(frozen=True)
class InviteOutcome:
    """What happened to one org invite. `reason` is set only for `failed`."""

    status: InviteStatus
    reason: InviteReason | None = None


NO_TOKEN = InviteOutcome("failed", "no_token")


async def invite_to_org(client: GitHubClient, *, org: str, login: str) -> InviteOutcome:
    """Invite `login` to `org` as a direct member (D-20, RESEARCH Pattern 10). Takes no session:
    the adapter calls it after committing the handle, with nothing open (Pitfall 8).

    `GET /users/{login}` (404 → `user_not_found`) → `GET /orgs/{org}/members/{login}` (204 →
    `already_member`) → `POST /orgs/{org}/invitations` (201 → `invited`). A 401 or a 403 that is
    not a rate limit is `forbidden` (the token's remedy), a 429 or rate-limited 403
    `rate_limited`, a 422 and anything else `other`. One attempt, never a retry (T-04-41), and it
    never raises for a GitHub-side failure. Logs the error code only."""
    try:
        account = await client.get_user(login)
        if account is None:
            return InviteOutcome("failed", "user_not_found")
        invitee = account.get("id")
        if type(invitee) is not int or invitee < 1:
            return InviteOutcome("failed", "other")
        if await client.is_member(org, login):
            return InviteOutcome("already_member")
        await client.invite(org, invitee)
    except (GitHubTokenRejected, GitHubForbidden) as exc:
        log.warning("org invite failed: %s", exc.code)
        return InviteOutcome("failed", "forbidden")
    except GitHubRateLimited as exc:
        log.warning("org invite failed: %s", exc.code)
        return InviteOutcome("failed", "rate_limited")
    except GitHubUnprocessable:
        log.warning("org invite failed: github_unprocessable")
        return InviteOutcome("failed", "other")
    except (GitHubError, InvalidRepoError) as exc:
        log.warning("org invite failed: %s", getattr(exc, "code", "invalid_login"))
        return InviteOutcome("failed", "other")
    return InviteOutcome("invited")


# ── The database schema page (Phase 11) ─────────────────────────────────────


@dataclass(frozen=True)
class DbSchemaResult:
    """A good check: `updated` or `unchanged`, and the commit it saw."""

    outcome: str
    commit_sha: str


def _db_schema_code(exc: BaseException) -> str | None:
    """The `db_schema_service.ERROR_CODES` code of a failed check, or None for an unexpected
    exception (a bug: it propagates as it is)."""
    if isinstance(exc, db_schema_service.DbSchemaRefreshError | FileRefused):
        return exc.code
    if isinstance(exc, GitHubNotFound):
        return "schema_not_found"
    if isinstance(exc, GitHubRateLimited):
        return "github_rate_limited"
    if isinstance(exc, GitHubTokenRejected | GitHubForbidden):
        return "github_token_rejected"
    if isinstance(exc, GitHubError | InvalidRepoError):
        return "github_unavailable"
    if isinstance(exc, ConflictError) and exc.code == "doc_path_taken":
        return "page_path_taken"
    if isinstance(exc, UnprocessableError) and exc.code == "doc_too_long":
        # The file passed the 512 KB cap, but the page it renders to is over the page cap
        # (review IN-02): its own code, so the lead is not told the file is too big.
        return "schema_page_too_long"
    return None


async def refresh_db_schema(
    session_factory: SessionFactory,
    *,
    client: GitHubClient,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> DbSchemaResult:
    """One check of the schema page. Read, then GitHub with no session open, then one short write
    (RESEARCH Pattern 8).

    A failure never touches the page: a fresh short session records the code in
    `db_schema_state` (`record_error`), one warning line names the code, and
    `DbSchemaRefreshError(code)` is raised (its text is the code only), so the scheduled run is
    `failed` without any GitHub text, URL or token. `Interrupted` (SIGTERM) propagates as is.

    An unexpected exception (a lock, a bug in the renderer: no code of its own) is recorded as
    `internal_error` and then re-raised as it is, so its traceback is logged. Recording it marks
    the request handled (review WR-01): otherwise `handled_seq` would stay below `request_seq`,
    later pushes and Resyncs would be dropped as "already pending" and the button would stay
    disabled until a nightly check succeeded."""
    async with session_factory() as db:
        plan = await db_schema_service.begin_check(db)
        await db.commit()
    try:
        return await _check_db_schema(session_factory, plan, client=client, now=now, stop=stop)
    except Interrupted:
        raise
    except Exception as exc:
        code = _db_schema_code(exc)
        if code is None:
            await _record_uncoded_failure(session_factory, plan, now=now)
            raise
    async with session_factory() as db:
        await db_schema_service.record_error(db, plan=plan, code=code, now=now)
        await db.commit()
    log.warning("db schema check failed: %s", code)
    raise db_schema_service.DbSchemaRefreshError(code)


async def _record_uncoded_failure(
    session_factory: SessionFactory, plan: db_schema_service.CheckPlan, *, now: datetime
) -> None:
    """Record `internal_error` for a failure that has no code, so the request is spent. Best
    effort: if even this write fails (the database is still locked), it is logged by class only
    and the caller re-raises the original exception; the run's retry then tries again."""
    try:
        async with session_factory() as db:
            await db_schema_service.record_error(db, plan=plan, code="internal_error", now=now)
            await db.commit()
    except Exception as record_exc:  # the original exception is the one to raise
        log.warning("db schema check: could not record the failure: %s", type(record_exc).__name__)
    else:
        log.warning("db schema check failed: internal_error")


async def _check_db_schema(
    session_factory: SessionFactory,
    plan: db_schema_service.CheckPlan,
    *,
    client: GitHubClient,
    now: datetime,
    stop: asyncio.Event | None,
) -> DbSchemaResult:
    commit = await _until_stopped(
        client.latest_commit_for_path(plan.repo, plan.path, ref=plan.branch), stop
    )
    if commit is None:
        raise db_schema_service.DbSchemaRefreshError("schema_not_found")
    body: str | None = None
    blob: str | None = None
    if not plan.unchanged(commit.sha):
        file = await _until_stopped(
            client.get_file(
                plan.repo, plan.path, commit.sha, max_bytes=prisma_schema.MAX_SCHEMA_BYTES
            ),
            stop,
        )
        blob = file.sha
        source = schema_doc.SourceInfo(
            plan.repo, plan.path, commit.sha, commit.committed_at, folder=file.folder
        )
        body = schema_doc.render(prisma_schema.parse(file.text), source=source)
    _check_stop(stop)
    async with session_factory() as db:
        try:
            outcome = await db_schema_service.finish_check(
                db,
                plan=plan,
                now=now,
                commit_sha=commit.sha,
                commit_at=commit.committed_at,
                blob_sha=blob,
                body_md=body,
            )
            await db.commit()
        except BaseException:
            await db.rollback()
            raise
    return DbSchemaResult(outcome=outcome, commit_sha=commit.sha)
