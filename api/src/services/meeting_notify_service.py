"""The meeting notices (Phase 7, CAL-05; D-11, D-20, D-21, D-25, D-33, A4, A5, A19): the only
producer of meeting bell notices, run by the worker's minute `meeting_notify` job.

It reads `meeting_changes` (append-only, never updated: A5) and the meetings' occurrences, and
writes two things: the dedupe ledger `meeting_notices` and, only when a ledger row is new, the
bell notice itself through `notification_service.notify_user` (the one event-less writer).

**Change notices.** Each meeting has a cursor (`meeting_notify_cursors.last_change_id`). The rows
of a meeting above its cursor are one *burst*; a burst is ready once its newest row is at least
`CHANGE_DEBOUNCE` old (Pitfall 5: the meeting's quiet time, never a row's own age), so several
quick edits make one notice. A ready burst is turned into at most one notice per recipient per
kind and occurrence, and the cursor moves to the burst's last id in the same transaction. A
burst that is not ready leaves the cursor where it was, and one meeting's burst never holds
another's back.

Recipients are the meeting's attendees now (`meeting_service.current_attendees`: a `team`
meeting's every active non-system user, a `selected` meeting's listed active people), never the
actor of the change. A notice for an occurrence that has ended, or for a series with nothing
upcoming, is dropped.

Flush only: the scheduler commits the claim, the ledger and the notices together, so a crash
before the commit leaves nothing behind and the next minute's run does the work once. No network
call, nothing Telegram.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import recurrence
from ..models import Meeting, MeetingChange, MeetingNotice, MeetingNotifyCursor
from . import meeting_service, notification_service
from .notification_service import MEETING_CREATED

# A meeting's burst of changes is turned into notices once its newest row is this old (D-20).
CHANGE_DEBOUNCE = timedelta(seconds=60)
# A person taken off a meeting hears about the occurrences they lose within this horizon (A19).
REMOVED_HORIZON = timedelta(days=14)

_LEDGER_KEY = ["user_id", "meeting_id", "occurrence_date", "kind", "variant"]


@dataclass(frozen=True)
class NotifyResult:
    """How many notices one run wrote, by source."""

    change_notices: int
    reminders: int
    rsvp_alerts: int


def link_for(meeting_id: int, occurrence_date: date) -> str:
    """The bell link of a meeting notice: the occurrence on the Meetings page."""
    return f"/meetings?occ={meeting_id}:{occurrence_date.isoformat()}"


def _iso(instant: datetime | None) -> str | None:
    """A UTC instant as `YYYY-MM-DDTHH:MM:SSZ` (the `meeting_changes` payload form)."""
    if instant is None:
        return None
    return instant.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _notice(
    db: AsyncSession,
    *,
    user_id: int,
    meeting_id: int,
    occurrence_date: date,
    kind: str,
    variant: str,
    link: str,
    payload: dict[str, Any],
    now: datetime,
    subject_user_id: int | None = None,
) -> bool:
    """Write one meeting notice unless its ledger row exists (D-20, A4). The ledger insert and
    the notice share the job's transaction, so a re-run, a second claim or a crash before the
    commit never doubles it. True when the notice was written."""
    row = (
        await db.execute(
            sqlite_insert(MeetingNotice)
            .values(
                user_id=user_id,
                meeting_id=meeting_id,
                occurrence_date=occurrence_date,
                kind=kind,
                variant=variant,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=_LEDGER_KEY)
            .returning(MeetingNotice.id)
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    await notification_service.notify_user(
        db,
        user_id=user_id,
        reason=kind,
        link=link,
        subject_user_id=subject_user_id,
        meeting_id=meeting_id,
        payload=payload,
    )
    return True


# ── Change notices ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Planned:
    """One notice a burst asks for, before the ledger has its say."""

    user_id: int
    kind: str
    occurrence_date: date
    variant: str
    payload: dict[str, Any]


async def _ready_bursts(db: AsyncSession, now: datetime) -> list[tuple[int, int]]:
    """`(meeting_id, last change id)` of every meeting whose pending changes (above its cursor)
    have been quiet for `CHANGE_DEBOUNCE`. One grouped query; nothing pending, nothing read."""
    cursor = (
        select(MeetingNotifyCursor.last_change_id)
        .where(MeetingNotifyCursor.meeting_id == MeetingChange.meeting_id)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(
            MeetingChange.meeting_id,
            func.max(MeetingChange.id),
            func.max(MeetingChange.created_at),
        )
        .where(MeetingChange.id > func.coalesce(cursor, 0))
        .group_by(MeetingChange.meeting_id)
        .order_by(MeetingChange.meeting_id)
    )
    ready: list[tuple[int, int]] = []
    for meeting_id, last_id, newest in rows:
        # max() over a UTCDateTime column comes back as SQLite text, not through the type.
        newest_at = _as_utc(newest)
        if newest_at <= now - CHANGE_DEBOUNCE:
            ready.append((meeting_id, last_id))
    return ready


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


async def _burst_rows(
    db: AsyncSession, meeting_id: int, cursor_id: int, last_id: int
) -> list[MeetingChange]:
    rows = await db.execute(
        select(MeetingChange)
        .where(
            MeetingChange.meeting_id == meeting_id,
            MeetingChange.id > cursor_id,
            MeetingChange.id <= last_id,
        )
        .order_by(MeetingChange.id)
    )
    return list(rows.scalars())


async def _cursor_of(db: AsyncSession, meeting_id: int) -> int:
    value = (
        await db.execute(
            select(MeetingNotifyCursor.last_change_id).where(
                MeetingNotifyCursor.meeting_id == meeting_id
            )
        )
    ).scalar_one_or_none()
    return value or 0


async def _advance(db: AsyncSession, meeting_id: int, last_id: int) -> None:
    stmt = sqlite_insert(MeetingNotifyCursor).values(meeting_id=meeting_id, last_change_id=last_id)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=["meeting_id"],
            set_={"last_change_id": stmt.excluded.last_change_id},
        )
    )


def _next_occurrence(
    rule: recurrence.SeriesRule, exceptions: list[recurrence.ExceptionRule], now: datetime
) -> recurrence.Occurrence | None:
    found = recurrence.next_occurrences(rule, exceptions, after=now, count=1)
    return found[0] if found else None


def _payload(
    meeting: Meeting,
    *,
    scope: str,
    occurrence_date: date,
    start: datetime | None,
    old_start: datetime | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """The D-21 details the bell and Telegram word a notice from. Never the call link: the live
    `meeting.call_url` is visibility-filtered, a payload is not (07-10 hand-off)."""
    return {
        "scope": scope,
        "occurrence_date": occurrence_date.isoformat(),
        "start": _iso(start),
        "old_start": _iso(old_start),
        "title": meeting.title,
        "recurrence": meeting.recurrence,
        **extra,
    }


def _plan_burst(
    meeting: Meeting,
    rows: list[MeetingChange],
    *,
    attendees: set[int],
    exceptions: list[recurrence.ExceptionRule],
    now: datetime,
) -> list[_Planned]:
    """The notices one ready burst asks for (D-20, D-25)."""
    rule = meeting_service.rule_of(meeting)
    variant = f"c{rows[-1].id}"
    if any(r.kind == "create" for r in rows):
        # Created (and maybe edited) within the debounce: one notice of the final state.
        actors = {r.actor_id for r in rows if r.kind in ("create", "edit")}
        nxt = _next_occurrence(rule, exceptions, now)
        if nxt is None:
            return []
        payload = _payload(
            meeting, scope="series", occurrence_date=nxt.occurrence_date, start=nxt.start
        )
        return [
            _Planned(uid, MEETING_CREATED, nxt.occurrence_date, variant, payload)
            for uid in sorted(attendees - actors)
        ]
    return []


async def change_notices(db: AsyncSession, *, now: datetime) -> int:
    """Turn every ready burst of `meeting_changes` into notices and move its meeting's cursor
    past it (D-20, A5). Returns how many notices were written. Flush only."""
    ready = await _ready_bursts(db, now)
    if not ready:
        return 0
    ids = [meeting_id for meeting_id, _ in ready]
    meetings = {
        m.id: m for m in (await db.execute(select(Meeting).where(Meeting.id.in_(ids)))).scalars()
    }
    attendees = await meeting_service.current_attendees(db, list(meetings.values()))
    exceptions = await meeting_service.exception_rules(db, ids)
    written = 0
    for meeting_id, last_id in ready:
        meeting = meetings[meeting_id]
        rows = await _burst_rows(db, meeting_id, await _cursor_of(db, meeting_id), last_id)
        planned = _plan_burst(
            meeting,
            rows,
            attendees=attendees.get(meeting_id, set()),
            exceptions=exceptions.get(meeting_id, []),
            now=now,
        )
        for p in planned:
            if await _notice(
                db,
                user_id=p.user_id,
                meeting_id=meeting_id,
                occurrence_date=p.occurrence_date,
                kind=p.kind,
                variant=p.variant,
                link=link_for(meeting_id, p.occurrence_date),
                payload=p.payload,
                now=now,
            ):
                written += 1
        await _advance(db, meeting_id, last_id)
    await db.flush()
    return written


async def run(db: AsyncSession, *, now: datetime) -> NotifyResult:
    """One minute of the `meeting_notify` job (D-20). Flush only; the scheduler commits."""
    now = now.astimezone(UTC)
    return NotifyResult(
        change_notices=await change_notices(db, now=now), reminders=0, rsvp_alerts=0
    )
