"""The scheduled jobs' bodies (D-05, D-06, D-09, D-22, D-23).

DB jobs (`friday_drafts`, `prune`) run inside the scheduler's claim transaction and only flush;
`scheduler.run_due` commits the claim and the work together, or rolls both back.

Network jobs (`github_reconcile`, `github_delivery_sweep`) get the session factory instead: the
scheduler has already committed their `running` claim, and the runners open their own short
sessions around the GitHub calls, never one across them (Pitfall 8).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..integrations.github_client import GitHubClient
from ..models import Cycle, GithubDelivery, ScheduledRun, WeeklyReportSubmission
from ..services import notification_service, report_service
from ..services.authz import SYSTEM
from ..services.notification_service import REPORT_REMINDER
from . import runners
from .runners import SessionFactory

log = logging.getLogger("tracker.worker")

# Processed deliveries are only diagnostics after a month; scheduled runs only history after half
# a year (the Friday job never looks further back than last week).
DELIVERY_RETENTION = timedelta(days=30)
RUN_RETENTION = timedelta(days=180)


def reminder_link(cycle: Cycle) -> str:
    """The bell opens the member's report: `/report` for this week, the cycle key otherwise."""
    return "/report" if cycle.status == "active" else f"/report?cycle={cycle.key}"


async def friday_drafts(db: AsyncSession, *, cycle: Cycle, now: datetime) -> None:
    """Friday 15:00 `TEAM_TZ` (D-05): draft every roster member's report for `cycle` (an existing
    draft is never touched), then put one reminder in the bell of each member who has not
    submitted for it. Leads are never reminded, and neither is the built-in GitHub account."""
    # The key, never "current": a catch-up run on Monday must draft last week, not this one.
    await report_service.create_missing_drafts(db, actor=SYSTEM, cycle_ref=cycle.key, now=now)
    submitted = set(
        (
            await db.execute(
                select(WeeklyReportSubmission.user_id).where(
                    WeeklyReportSubmission.cycle_id == cycle.id
                )
            )
        )
        .scalars()
        .all()
    )
    link = reminder_link(cycle)
    for user in await report_service._active_users(db, "member"):
        # Belt and braces: the roster already leaves the system user out (D-18).
        if user.is_system or user.id in submitted:
            continue
        await notification_service.notify_user(
            db, user_id=user.id, reason=REPORT_REMINDER, link=link
        )


async def prune(db: AsyncSession, *, now: datetime) -> None:
    """Once per `TEAM_TZ` day (D-09): delete `done` and `ignored` deliveries received more than
    30 days ago and scheduled runs started more than 180 days ago. `pending` and `failed`
    deliveries are kept whatever their age: they still need work or a look."""
    await db.execute(
        delete(GithubDelivery).where(
            GithubDelivery.status.in_(("done", "ignored")),
            GithubDelivery.received_at < now - DELIVERY_RETENTION,
        )
    )
    await db.execute(delete(ScheduledRun).where(ScheduledRun.started_at < now - RUN_RETENTION))
    await db.flush()


async def github_reconcile(
    session_factory: SessionFactory,
    *,
    client: GitHubClient,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    """Nightly, after 03:00 `TEAM_TZ`, with a token (D-22): the lead's "Resync all" as `SYSTEM`,
    with a 600 s budget (nobody waits behind a proxy). Failed tickets are logged and left for
    the next night; a rejected token fails the run."""
    result = await runners.reconcile(
        session_factory,
        actor=SYSTEM,
        ticket_ref=None,
        client=client,
        now=now,
        budget_seconds=runners.OFFLINE_BUDGET_SECONDS,
        stop=stop,
    )
    log.info(
        "nightly reconcile: checked %s, moved %s, failed %s%s",
        result.tickets_checked,
        result.tickets_moved,
        result.tickets_failed,
        ", incomplete" if result.incomplete else "",
    )


async def github_delivery_sweep(
    session_factory: SessionFactory,
    *,
    client: GitHubClient,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    """Every UTC half-hour with a token, `GITHUB_HOOK_ID` and `GITHUB_HOOK_SCOPE` (D-23)."""
    await runners.sweep_deliveries(
        session_factory,
        client=client,
        scope=settings.GITHUB_HOOK_SCOPE,
        hook_id=settings.GITHUB_HOOK_ID,
        org=settings.GITHUB_ORG,
        now=now,
        stop=stop,
    )
