"""The scheduled jobs' bodies (D-05, D-06). Each runs inside the scheduler's claim transaction and
only flushes; `scheduler.run_due` commits the claim and the work together, or rolls both back.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Cycle, WeeklyReportSubmission
from ..services import notification_service, report_service
from ..services.authz import SYSTEM
from ..services.notification_service import REPORT_REMINDER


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
