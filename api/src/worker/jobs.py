"""The scheduled jobs' bodies (D-05, D-06, D-09, D-22, D-23).

DB jobs (`friday_drafts`, `daily_reminder`, `meeting_notify`, `prune`, `pr_digest`) run inside the scheduler's claim transaction and only flush;
`scheduler.run_due` commits the claim and the work together, or rolls both back.

Network jobs (`github_reconcile`, `github_delivery_sweep`, `db_schema_refresh`) get the session
factory instead: the
scheduler has already committed their `running` claim, and the runners open their own short
sessions around the GitHub calls, never one across them (Pitfall 8).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..integrations.github_client import GitHubClient
from ..models import (
    AuthLink,
    Cycle,
    DailyPost,
    GithubDelivery,
    MeetingNotice,
    OutboundEmail,
    OutboundTelegram,
    ScheduledRun,
    TelegramLinkToken,
    WeeklyReportSubmission,
)
from ..services import (
    github_service,
    meeting_notify_service,
    notification_service,
    pr_digest_service,
    report_service,
)
from ..services.authz import SYSTEM
from ..services.notification_service import DAILY_REMINDER, REPORT_REMINDER
from . import runners
from .runners import SessionFactory

log = logging.getLogger("tracker.worker")

# Processed deliveries are only diagnostics after a month; scheduled runs only history after half
# a year (the Friday job never looks further back than last week).
DELIVERY_RETENTION = timedelta(days=30)
RUN_RETENTION = timedelta(days=180)
# Phase 7 (D-20, A18): the minute `meeting_notify` job claims 1,440 runs a day, kept 2 days; its
# dedupe ledger is kept 30 days (far longer than any notice or reminder can be re-planned).
NOTIFY_RUN_RETENTION = timedelta(days=2)
NOTICE_RETENTION = timedelta(days=30)
# Sign-in and confirmation links live 15 minutes to 48 hours; a week of rows is plenty for the
# per-address caps and an audit look (D-06). Sent or failed mail has no body left (D-13).
LINK_RETENTION = timedelta(days=7)
OUTBOX_RETENTION = timedelta(days=7)
# Phase 6 (D-02, D-04): Telegram link tokens live 30 minutes and outbound rows lose their body at
# the final outcome, so the same week covers both.
TELEGRAM_FINISHED_STATUSES = ("sent", "failed", "skipped")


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
    for user in await report_service.active_roster(db, "member"):  # never the system user
        if user.id in submitted:
            continue
        await notification_service.notify_user(
            db, user_id=user.id, reason=REPORT_REMINDER, link=link
        )


async def daily_reminder(db: AsyncSession, *, day: date, now: datetime) -> None:
    """A weekday once `DAILY_DUE_TIME` has passed (D-16): one `daily_reminder` bell notice (link
    `/daily`) for each active roster member with no daily post on `day`. Leads are never reminded,
    and neither is the built-in GitHub account. A post saved later keeps the notice. Flush only."""
    posted = set(
        (await db.execute(select(DailyPost.user_id).where(DailyPost.day == day))).scalars().all()
    )
    for user in await report_service.active_roster(db, "member"):  # never the system user
        if user.id in posted:
            continue
        await notification_service.notify_user(
            db, user_id=user.id, reason=DAILY_REMINDER, link="/daily"
        )


async def meeting_notify(db: AsyncSession, *, now: datetime) -> None:
    """Every UTC minute (Phase 7, D-20): the meeting notices (`meeting_notify_service.run`).
    Flush only: the claim, the ledger rows and the notices commit together."""
    await meeting_notify_service.run(db, now=now)


async def pr_digest(db: AsyncSession, *, now: datetime) -> None:
    """Every `TEAM_TZ` hour (Phase 12, D-03): the leads' PR digests (`pr_digest_service.run`).
    Flush only: the claim, the subscriptions and the queued rows commit together."""
    await pr_digest_service.run(db, now=now)


async def prune(db: AsyncSession, *, now: datetime) -> None:
    """Once per `TEAM_TZ` day (D-09): delete `done` and `ignored` deliveries received more than
    30 days ago and scheduled runs started more than 180 days ago. `pending` and `failed`
    deliveries are kept whatever their age: they still need work or a look.

    Phase 5.1 (D-06, D-13): also `auth_links` created more than 7 days ago, used or not, and
    `sent` or `failed` outbox rows created more than 7 days ago. `pending` mail is kept: it still
    waits for a key or the provider's quota reset.

    Phase 6 (D-02, D-04): also `telegram_link_tokens` created more than 7 days ago, used or not,
    and `sent`, `failed` or `skipped` Telegram outbound rows created more than 7 days ago.
    `pending` and `sending` rows are kept whatever their age (they wait for quiet hours, a token
    or a lease to expire), and `telegram_state` is never touched.

    Phase 7 (D-20, A18): also `meeting_notify` runs started more than 2 days ago (every other
    job keeps the 180-day rule) and `meeting_notices` ledger rows created more than 30 days ago
    whose occurrence date is more than 30 days past (R1 IN-02).

    Phase 12 (D-04, D-17): also stored PRs that are closed or merged and that GitHub last
    touched more than 30 days ago (`github_service.prune_pull_requests`, so this module never
    names the model). Open PRs are kept whatever their age; Telegram destinations and
    subscriptions are never touched here."""
    await db.execute(
        delete(GithubDelivery).where(
            GithubDelivery.status.in_(("done", "ignored")),
            GithubDelivery.received_at < now - DELIVERY_RETENTION,
        )
    )
    await db.execute(delete(ScheduledRun).where(ScheduledRun.started_at < now - RUN_RETENTION))
    await db.execute(
        delete(ScheduledRun).where(
            ScheduledRun.job == "meeting_notify",
            ScheduledRun.started_at < now - NOTIFY_RUN_RETENTION,
        )
    )
    # R1 IN-02: by the occurrence date too, so a `cant:<user id>` alert for an occurrence months
    # ahead keeps its "once per person and occurrence" row until the occurrence is long over.
    await db.execute(
        delete(MeetingNotice).where(
            MeetingNotice.created_at < now - NOTICE_RETENTION,
            MeetingNotice.occurrence_date < (now - NOTICE_RETENTION).astimezone(UTC).date(),
        )
    )
    await db.execute(delete(AuthLink).where(AuthLink.created_at < now - LINK_RETENTION))
    await db.execute(
        delete(OutboundEmail).where(
            OutboundEmail.status.in_(("sent", "failed")),
            OutboundEmail.created_at < now - OUTBOX_RETENTION,
        )
    )
    await db.execute(
        delete(TelegramLinkToken).where(TelegramLinkToken.created_at < now - LINK_RETENTION)
    )
    await db.execute(
        delete(OutboundTelegram).where(
            OutboundTelegram.status.in_(TELEGRAM_FINISHED_STATUSES),
            OutboundTelegram.created_at < now - OUTBOX_RETENTION,
        )
    )
    await github_service.prune_pull_requests(db, now=now)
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


def public_client():
    """The anonymous-or-token GitHub client for public reads (the seam tests replace)."""
    return GitHubClient.public(settings)


async def db_schema_refresh(
    session_factory: SessionFactory,
    *,
    client: GitHubClient | None,
    now: datetime,
    stop: asyncio.Event | None = None,
) -> None:
    """Nightly from 03:00 `TEAM_TZ` and once per pending request, whenever `DB_SCHEMA_REPO` is set
    (Phase 11, D-02): refresh the generated schema page. Uses the loop's client when there is a
    token, else an anonymous one. Logs the outcome and the short sha only."""
    if client is not None:
        result = await runners.refresh_db_schema(session_factory, client=client, now=now, stop=stop)
    else:
        async with public_client() as gh:
            result = await runners.refresh_db_schema(session_factory, client=gh, now=now, stop=stop)
    log.info("db schema: %s (%s)", result.outcome, result.commit_sha[:7])
