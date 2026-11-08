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
only then applies them ticket by ticket (`mode="fetched"`).

Errors: a one-ticket resync raises the first GitHub error before anything is written, so it
changes nothing (the REST adapter maps it to a 502 code). Resync all counts a ticket whose fetch
failed (`tickets_failed`) and goes on, except a rejected token (401), which aborts the whole run
before any write. Logs carry ticket keys and error codes only, never a token, header or body.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from ..integrations.github_client import (
    GitHubClient,
    GitHubError,
    GitHubTokenRejected,
    GitHubUnavailable,
    InvalidRepoError,
)
from ..services import github_parser, github_service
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
from .scheduler import SessionFactory

log = logging.getLogger("tracker.worker")


@dataclass
class ReconcileResult:
    """What one reconcile did. `incomplete` is true when the time budget ran out before every
    ticket in the scope was checked (the nightly job finishes the rest)."""

    mode: Literal["fetched", "recompute_only"]
    tickets_checked: int = 0
    tickets_moved: int = 0
    tickets_failed: int = 0
    incomplete: bool = False
    moved: list[TicketOutcome] = field(default_factory=list)
    held: list[TicketOutcome] = field(default_factory=list)

    def record(self, outcome: TicketOutcome) -> None:
        self.tickets_checked += 1
        if outcome.moved is not None:
            self.tickets_moved += 1
            self.moved.append(outcome)
        elif outcome.held is not None:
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


class _Fetcher:
    """Fetches the scope's links, each PR and branch once even when tickets share it, with at
    most `concurrency` GitHub requests in flight."""

    def __init__(self, client: GitHubClient, concurrency: int) -> None:
        self._client = client
        self._sem = asyncio.Semaphore(max(1, concurrency))
        self._prs: dict[tuple[str, int], asyncio.Task[FetchedPr | None]] = {}
        self._branches: dict[tuple[str, str], asyncio.Task[FetchedBranch | None]] = {}

    async def _call[T](self, fn: Callable[[], Awaitable[T]]) -> T:
        async with self._sem:
            return await fn()

    async def _pr(self, pr: ScopePr) -> FetchedPr | None:
        c = self._client
        try:
            snap = await self._call(lambda: fetch_pr(c, pr.repo, pr.number))
            reviews = await self._call(lambda: c.list_reviews(pr.repo, pr.number))
            suites = await self._call(lambda: c.check_suites(pr.repo, snap.head_sha))
            status = await self._call(lambda: c.combined_status(pr.repo, snap.head_sha))
        except InvalidRepoError:
            # A stored value GitHub would not accept in a path: keep what we have.
            log.warning("reconcile skipped %s#%s: not a valid GitHub path", pr.repo, pr.number)
            return None
        try:
            review_facts = github_parser.review_facts_from_rest(
                pr.repo, pr.number, reviews, pr=snap
            )
            ci = github_parser.ci_facts_from_rest(pr.repo, snap.head_sha, suites, status)
        except ValueError:
            raise GitHubUnavailable(status=200) from None
        return FetchedPr(snapshot=snap, reviews=tuple(review_facts), ci=tuple(ci))

    async def _branch(self, branch: ScopeBranch) -> FetchedBranch | None:
        c = self._client
        try:
            exists = await self._call(lambda: c.branch_exists(branch.repo, branch.ref))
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


async def _fetch_scope(
    client: GitHubClient,
    scope: ReconcileScope,
    result: ReconcileResult,
    *,
    deadline: float,
    concurrency: int,
) -> list[tuple[ScopeTicket, FetchedTicket]]:
    """Fetch the scope a few tickets at a time until the deadline. A one-ticket scope raises its
    error; otherwise a failed ticket is counted and a rejected token raises."""
    fetcher = _Fetcher(client, concurrency)
    fetched: list[tuple[ScopeTicket, FetchedTicket]] = []
    pending = list(scope.tickets)
    step = max(1, concurrency)
    while pending:
        if time.monotonic() > deadline:
            result.incomplete = True
            break
        chunk, pending = pending[:step], pending[step:]
        answers = await asyncio.gather(*(fetcher.ticket(t) for t in chunk), return_exceptions=True)
        for ticket, answer in zip(chunk, answers, strict=True):
            if isinstance(answer, FetchedTicket):
                fetched.append((ticket, answer))
                continue
            if scope.single or isinstance(answer, GitHubTokenRejected):
                raise answer
            if not isinstance(answer, GitHubError):
                raise answer
            log.warning("reconcile of %s failed: %s", ticket.key, answer.code)
            result.tickets_failed += 1
    return fetched


# ── The runner ───────────────────────────────────────────────────────────────────────────────


async def _apply_each(
    session_factory: SessionFactory,
    scope: ReconcileScope,
    result: ReconcileResult,
    units: list[tuple[ScopeTicket, Callable[..., Awaitable[TicketOutcome]]]],
    *,
    deadline: float | None,
) -> None:
    """Run each unit in its own fresh session and commit it (one short transaction per ticket).
    A one-ticket scope raises; otherwise a failed unit is rolled back, counted and skipped."""
    for ticket, unit in units:
        if deadline is not None and time.monotonic() > deadline:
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


async def reconcile(
    session_factory: SessionFactory,
    *,
    actor: Actor,
    ticket_ref: str | int | None,
    client: GitHubClient | None,
    now: datetime | None = None,
    budget_seconds: float = 40.0,
    concurrency: int = 4,
) -> ReconcileResult:
    """Resync one ticket (`ticket_ref`) or every open ticket with links (`None`).

    The scope is read (and authorized: lead or SYSTEM) in its own session. Without a client each
    ticket is recomputed from the stored snapshots; with one, the scope is fetched first (no
    session open, at most `concurrency` requests in flight) and then applied. Either way each
    ticket is written in a fresh session and committed on its own. No new ticket is started
    once `budget_seconds` have passed (`incomplete`).
    """
    at = now or datetime.now(UTC)
    scope = await _read_scope(session_factory, actor=actor, ticket_ref=ticket_ref)
    deadline = time.monotonic() + budget_seconds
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
        await _apply_each(session_factory, scope, result, units, deadline=deadline)
        return result

    result = ReconcileResult(mode="fetched")
    fetched = await _fetch_scope(client, scope, result, deadline=deadline, concurrency=concurrency)
    units = [
        (
            t,
            lambda db, f=f: github_service.apply_reconciled(
                db, ticket_id=f.ticket_id, fetched=f, now=at
            ),
        )
        for t, f in fetched
    ]
    # Every fetch is done: the writes are short and all run, even past the budget.
    await _apply_each(session_factory, scope, result, units, deadline=None)
    return result
