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
the stored snapshots (`mode="recompute_only"`).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from ..services import github_service
from ..services.authz import Actor
from ..services.github_service import ReconcileScope, TicketOutcome
from .scheduler import SessionFactory

if TYPE_CHECKING:
    from ..integrations.github_client import GitHubClient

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
    ticket is recomputed from the stored snapshots in a fresh session and committed. No new
    ticket is started once `budget_seconds` have passed (`incomplete`).
    """
    now = now or datetime.now(UTC)
    scope = await _read_scope(session_factory, actor=actor, ticket_ref=ticket_ref)
    result = ReconcileResult(mode="recompute_only")
    deadline = time.monotonic() + budget_seconds
    for ticket in scope.tickets:
        if time.monotonic() > deadline:
            result.incomplete = True
            break
        async with session_factory() as db:
            try:
                outcome = await github_service.recompute_stored(
                    db, ticket_id=ticket.ticket_id, now=now
                )
                await db.commit()
            except Exception:
                await db.rollback()
                if scope.single:
                    raise
                log.warning("reconcile of %s failed", ticket.key, exc_info=True)
                result.tickets_failed += 1
                continue
        result.record(outcome)
    return result
