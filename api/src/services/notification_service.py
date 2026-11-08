"""Bell notices that are not ticket events (D-06 as amended by the research gate).

This module and `services/event_logger.py` are the only places that construct `Notification` rows
(`test_layering.py` enforces it). `log_event` stays ticket-only: every ticket change still fans out
through it. `notify_user` writes a single notice with no event behind it and a `link` the bell
opens instead, today only the Friday report reminder (`report_reminder` → `/report`).

The `notifications` CHECK (migration 0012) allows a NULL `event_id` only for `report_reminder`;
`notify_user` refuses any other reason with `ValueError` first, so app code never trips the CHECK.
Flush only: the caller (a REST handler, MCP tool, CLI command or the worker job) commits.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Notification

REPORT_REMINDER = "report_reminder"

# The reasons a notice without a ticket event may carry (mirrors the CHECK in migration 0012).
EVENTLESS_REASONS = frozenset({REPORT_REMINDER})


async def notify_user(db: AsyncSession, *, user_id: int, reason: str, link: str) -> Notification:
    """Add one event-less notification for `user_id` and flush it (never commits)."""
    if reason not in EVENTLESS_REASONS:
        raise ValueError(f"notify_user does not send {reason!r} notices")
    note = Notification(user_id=user_id, event_id=None, reason=reason, link=link)
    db.add(note)
    await db.flush()
    return note
