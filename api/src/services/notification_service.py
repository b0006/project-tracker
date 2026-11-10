"""Bell notices that are not ticket events (D-06 as amended by the research gate, D-21).

This module and `services/event_logger.py` are the only places that construct `Notification` rows
(`test_layering.py` enforces it). `log_event` stays ticket-only: every ticket change still fans out
through it. `notify_user` writes a single notice with no event behind it and a `link` the bell
opens instead. Eight event-less reasons exist:

- `report_reminder`: the Friday report reminder (link `/report`);
- `member_joined`: the leads' notice that someone registered themselves (link `/users?user=<id>`,
  with `subject_user_id` naming who), sent by `notify_leads_member_joined`;
- `daily_reminder`: the 13:00 `TEAM_TZ` weekday nudge to a member with no daily post that day
  (link `/daily`, D-16), sent by the worker's `daily_reminder` job;
- the five meeting notices (Phase 7 D-21) `meeting_created`, `meeting_changed`,
  `meeting_cancelled`, `meeting_reminder` and `meeting_rsvp` (link `/meetings?occ=<id>:<date>`,
  with `meeting_id` and a `payload` of the details the bell and Telegram word them from;
  `meeting_rsvp` also sets `subject_user_id` to the person who answered). They come only from
  the worker's `meeting_notify` job.

The `notifications` CHECK (the calendar migration `*_calendar.py`) allows a NULL `event_id` only
for these eight reasons; `notify_user` refuses any other reason with `ValueError` first, so app
code never trips the CHECK.
Flush only: the caller (a REST handler, MCP tool, CLI command or the worker job) commits.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Notification, User

REPORT_REMINDER = "report_reminder"
MEMBER_JOINED = "member_joined"
DAILY_REMINDER = "daily_reminder"
MEETING_CREATED = "meeting_created"
MEETING_CHANGED = "meeting_changed"
MEETING_CANCELLED = "meeting_cancelled"
MEETING_REMINDER = "meeting_reminder"
MEETING_RSVP = "meeting_rsvp"

# The meeting notices (D-21); each fits `notifications.reason` (String(20)).
MEETING_REASONS = frozenset(
    {MEETING_CREATED, MEETING_CHANGED, MEETING_CANCELLED, MEETING_REMINDER, MEETING_RSVP}
)

# The reasons a notice without a ticket event may carry. Mirrors the CHECK
# ck_notifications_event_or_reminder in the calendar migration `*_calendar.py`
# (`test_layering.py` locks the two together).
EVENTLESS_REASONS = frozenset({REPORT_REMINDER, MEMBER_JOINED, DAILY_REMINDER}) | MEETING_REASONS


async def notify_user(
    db: AsyncSession,
    *,
    user_id: int,
    reason: str,
    link: str,
    subject_user_id: int | None = None,
    meeting_id: int | None = None,
    payload: dict[str, Any] | None = None,
) -> Notification:
    """Add one event-less notification for `user_id` and flush it (never commits).

    `subject_user_id` is the account the notice is about (`member_joined`: who registered;
    `meeting_rsvp`: who answered). `meeting_id` and `payload` (stored as `payload_json`) are the
    meeting a meeting notice is about and its details."""
    if reason not in EVENTLESS_REASONS:
        raise ValueError(f"notify_user does not send {reason!r} notices")
    note = Notification(
        user_id=user_id,
        event_id=None,
        reason=reason,
        link=link,
        subject_user_id=subject_user_id,
        meeting_id=meeting_id,
        payload_json=payload,
    )
    db.add(note)
    await db.flush()
    return note


async def notify_leads_member_joined(db: AsyncSession, *, subject: User) -> int:
    """Put one `member_joined` notice in front of every active lead (D-21, D-32): who registered,
    linking to their row on the Users page. The built-in GitHub account (`is_system`) and the
    subject themselves are never notified. Returns how many notices were written. Flush only."""
    leads = (
        (
            await db.execute(
                select(User)
                .where(
                    User.role == "lead",
                    User.is_active.is_(True),
                    User.is_system.is_(False),
                    User.id != subject.id,
                )
                .order_by(User.id)
            )
        )
        .scalars()
        .all()
    )
    for lead in leads:
        await notify_user(
            db,
            user_id=lead.id,
            reason=MEMBER_JOINED,
            link=f"/users?user={subject.id}",
            subject_user_id=subject.id,
        )
    return len(leads)
