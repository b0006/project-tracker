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

**Reminders.** Every occurrence starting within `REMINDER_SCAN` (24 h + 1 minute) of a meeting
that is not cancelled gets, for each attendee whose switch is on and who has not answered
`cant`, one `24h` `meeting_reminder` per occurrence and one `15m` per start: the nearest due
lead only, and never once the occurrence has started.

**RSVP alerts.** An `rsvp` row is part of its meeting's burst like any change; when the burst is
ready, an answer that moved into `cant` before the occurrence started is one `meeting_rsvp`
notice for the organizer (subject: who answered), once per person and occurrence.

Flush only: the scheduler commits the claim, the ledger and the notices together, so a crash
before the commit leaves nothing behind and the next minute's run does the work once. No network
call, nothing Telegram.
"""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import StatementError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import recurrence
from ..core.errors import AppError
from ..models import (
    Meeting,
    MeetingChange,
    MeetingNotice,
    MeetingNotifyCursor,
    MeetingRsvp,
    User,
)
from . import meeting_service, notification_service
from .authz import is_lead
from .notification_service import (
    MEETING_CANCELLED,
    MEETING_CHANGED,
    MEETING_CREATED,
    MEETING_REMINDER,
    MEETING_RSVP,
)

log = logging.getLogger("tracker.worker")

# A meeting's burst of changes is turned into notices once its newest row is this old (D-20).
CHANGE_DEBOUNCE = timedelta(seconds=60)
# A person taken off a meeting hears about the occurrences they lose within this horizon (A19).
REMOVED_HORIZON = timedelta(days=14)
# The reminder leads, nearest first: only the nearest due one goes out (D-20 catch-up).
REMINDER_LEADS: tuple[tuple[str, timedelta], ...] = (
    ("15m", timedelta(minutes=15)),
    ("24h", timedelta(hours=24)),
)
# The reminder step reads only the occurrences starting this soon (D-20: 24 h + 1 minute).
REMINDER_SCAN = timedelta(hours=24, minutes=1)

_LEDGER_KEY = ["user_id", "meeting_id", "occurrence_date", "kind", "variant"]

# What a `meeting_changed` notice's payload `change` says happened (R1 WR-05), so the bell and
# Telegram word it: one occurrence moved (`old_start` its start before), one occurrence back on
# after a skip (`old_start` null: there was no slot to move from), or the series' time edited.
CHANGE_MOVED = "moved"
CHANGE_BACK_ON = "back_on"
CHANGE_RETIMED = "retimed"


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


async def _ready_bursts(db: AsyncSession, now: datetime) -> list[tuple[int, int, int]]:
    """`(meeting_id, cursor, last change id)` of every meeting whose pending changes (above its
    cursor) have been quiet for `CHANGE_DEBOUNCE` (Pitfall 5: the newest row's age decides).
    One grouped query; with nothing pending it returns nothing and nothing else is read."""
    cursor = func.coalesce(
        select(MeetingNotifyCursor.last_change_id)
        .where(MeetingNotifyCursor.meeting_id == MeetingChange.meeting_id)
        .scalar_subquery(),
        0,
    )
    rows = await db.execute(
        select(
            MeetingChange.meeting_id,
            func.max(cursor),
            func.max(MeetingChange.id),
            func.max(MeetingChange.created_at),
        )
        .where(MeetingChange.id > cursor)
        .group_by(MeetingChange.meeting_id)
        .order_by(MeetingChange.meeting_id)
    )
    return [
        (meeting_id, cursor_id, last_id)
        for meeting_id, cursor_id, last_id, newest in rows
        if _as_utc(newest) <= now - CHANGE_DEBOUNCE
    ]


def _as_utc(value: datetime | str) -> datetime:
    """`max()` over the timestamp column, defensively: SQLite may hand back the stored text."""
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
    """The first occurrence that has not started yet (R1 WR-01): a series notice (create, time
    edit, cancel, invite) names it, never one in progress, whose start has passed, so its
    Telegram DM (which expires at the start) is still queued and the bell opens the next call.
    However many occurrences are in progress (R2 IN-06: stacked moves), within a 400-day
    horizon."""
    return recurrence.first_starting_after(rule, exceptions, after=now)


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


# The `edit` fields that move the series in time (D-20). Title, agenda, call link, duration,
# end date and doc page edits notify nobody.
_TIME_FIELDS = ("start_local", "tz", "recurrence")
_PEOPLE_FIELDS = ("audience", "attendee_ids")
_OCCURRENCE_KINDS = ("move", "skip", "restore")


def _fields(row: MeetingChange) -> dict[str, list[Any]]:
    return row.payload_json.get("fields", {}) if row.kind == "edit" else {}


def _first_before(rows: list[MeetingChange], name: str) -> tuple[bool, Any]:
    """The value of `name` before the burst: the `before` half of the first edit that changed
    it. `(False, None)` when no edit of the burst touched it."""
    for row in rows:
        pair = _fields(row).get(name)
        if pair is not None:
            return True, pair[0]
    return False, None


def _instant(raw: str) -> datetime:
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)


def _rule_before(meeting: Meeting, edits: list[MeetingChange]) -> recurrence.SeriesRule:
    """The series' time as it stood before the burst (start, zone and rhythm only)."""
    current = meeting_service.rule_of(meeting)
    values: dict[str, Any] = {}
    for name in _TIME_FIELDS:
        changed, before = _first_before(edits, name)
        if changed:
            values[name] = recurrence.parse_local(before) if name == "start_local" else before
    return replace(current, **values)


def _people_diff(
    meeting: Meeting,
    edits: list[MeetingChange],
    *,
    attendees: set[int],
    roster: set[int],
) -> tuple[set[int], set[int], list[MeetingChange]]:
    """Who the burst's attendee edits invited and who they took off (D-25, A19): the audience
    before the first such edit against the audience now. A `team` audience is every active
    non-system user at run time."""
    rows = [r for r in edits if any(name in _fields(r) for name in _PEOPLE_FIELDS)]
    if not rows:
        return set(), set(), []
    changed, audience = _first_before(rows, "audience")
    if not changed:
        audience = meeting.audience
    changed, listed = _first_before(rows, "attendee_ids")
    if not changed:
        listed = attendees if meeting.audience == "selected" else ()
    before = set(roster) if audience == "team" else set(listed) & roster
    return attendees - before, before - attendees, rows


def _occurrence_notice(
    rule: recurrence.SeriesRule,
    exceptions: list[recurrence.ExceptionRule],
    day: date,
    rows: list[MeetingChange],
    now: datetime,
) -> tuple[str, datetime, datetime | None] | None:
    """`(kind, start, old_start)` for one occurrence's moves, skips and restores in a burst, from
    its state before the burst (the first row) and now: skipped now → `meeting_cancelled`;
    happening at another time → `meeting_changed` with the old start; happening again after a
    skip (a restore or a move of the skipped occurrence, R1 WR-05) → `meeting_changed` with
    `old_start` None ("back on"); the same as before (moved and moved back in one burst), over,
    or no longer a series date → nothing. The first row's `was` (on restore, move and skip rows)
    says whether it was skipped before the burst."""
    first, last = rows[0].payload_json, rows[-1]
    before_start = _instant(first["from_start"])
    before_skipped = first.get("was") == "skip"
    occ = recurrence.occurrence_on(rule, exceptions, day)
    if occ is None:
        return None
    if occ.status == "skipped":
        if before_skipped or last.kind != "skip":
            return None
        start = _instant(last.payload_json["from_start"])
        minutes = last.payload_json.get("duration_min") or rule.duration_min
        if start + timedelta(minutes=minutes) <= now:
            return None
        return MEETING_CANCELLED, start, None
    if occ.end <= now or (not before_skipped and occ.start == before_start):
        return None
    return MEETING_CHANGED, occ.start, None if before_skipped else before_start


def _plan_burst(
    meeting: Meeting,
    rows: list[MeetingChange],
    *,
    attendees: set[int],
    roster: set[int],
    exceptions: list[recurrence.ExceptionRule],
    now: datetime,
) -> list[_Planned]:
    """The notices one ready burst asks for (D-20, D-25, A4, A19): a burst of a cancelled series
    with no cancel in it (a restore, D-35) asks for nothing; a cancel wins the burst; a
    create is one `meeting_created` of the final state; otherwise a series time edit, each
    occurrence's last move / skip / restore and the attendee edits. At most one notice per
    recipient per kind and occurrence; the variant is `c<id of the row that decided it>`; the
    actors of the deciding rows are never told."""
    rule = meeting_service.rule_of(meeting)
    nxt = _next_occurrence(rule, exceptions, now)

    def to(
        users: set[int], kind: str, occ_date: date, decided: MeetingChange, payload: dict[str, Any]
    ) -> list[_Planned]:
        return [_Planned(u, kind, occ_date, f"c{decided.id}", payload) for u in sorted(users)]

    def actors(of: list[MeetingChange]) -> set[int | None]:
        return {r.actor_id for r in of}

    cancels = [r for r in rows if r.kind == "cancel"]
    creates = [r for r in rows if r.kind == "create"]
    edits = [r for r in rows if r.kind == "edit"]
    if meeting.cancelled_at is not None and not cancels:
        # A cancelled series announces nothing but its cancellation (R1 CR-01): a restore of a
        # skip or a move is allowed on it (D-35), but its occurrences are not happening.
        return []
    if cancels:
        # A series created and cancelled within one burst was never announced: nothing.
        if creates or nxt is None:
            return []
        payload = _payload(
            meeting, scope="series", occurrence_date=nxt.occurrence_date, start=nxt.start
        )
        return to(
            attendees - actors(cancels),
            MEETING_CANCELLED,
            nxt.occurrence_date,
            cancels[-1],
            payload,
        )
    if creates:
        if nxt is None:
            return []
        payload = _payload(
            meeting, scope="series", occurrence_date=nxt.occurrence_date, start=nxt.start
        )
        decided = creates + edits
        return to(
            attendees - actors(decided), MEETING_CREATED, nxt.occurrence_date, rows[-1], payload
        )

    added, removed, people = _people_diff(meeting, edits, attendees=attendees, roster=roster)
    told = attendees - added  # the newly invited hear `meeting_created` instead
    planned: list[_Planned] = []

    timed = [r for r in edits if any(name in _fields(r) for name in _TIME_FIELDS)]
    if timed and nxt is not None:
        old_rule = _rule_before(meeting, edits)
        if old_rule != rule:  # edited and edited back within the burst: nothing
            old = _next_occurrence(old_rule, exceptions, now)
            payload = _payload(
                meeting,
                scope="series",
                occurrence_date=nxt.occurrence_date,
                start=nxt.start,
                old_start=old.start if old else None,
                change=CHANGE_RETIMED,
            )
            planned += to(
                told - actors(timed), MEETING_CHANGED, nxt.occurrence_date, timed[-1], payload
            )

    by_day: dict[date, list[MeetingChange]] = {}
    for r in rows:
        if r.kind in _OCCURRENCE_KINDS and r.occurrence_date is not None:
            by_day.setdefault(r.occurrence_date, []).append(r)
    for day, day_rows in sorted(by_day.items()):
        found = _occurrence_notice(rule, exceptions, day, day_rows, now)
        if found is None:
            continue
        kind, start, old_start = found
        extra = {}
        if kind == MEETING_CHANGED:
            extra["change"] = CHANGE_BACK_ON if old_start is None else CHANGE_MOVED
        payload = _payload(
            meeting,
            scope="occurrence",
            occurrence_date=day,
            start=start,
            old_start=old_start,
            **extra,
        )
        planned += to(told - actors(day_rows), kind, day, day_rows[-1], payload)

    if added and nxt is not None:
        payload = _payload(
            meeting, scope="series", occurrence_date=nxt.occurrence_date, start=nxt.start
        )
        planned += to(
            added - actors(people), MEETING_CREATED, nxt.occurrence_date, people[-1], payload
        )
    if removed:
        # One notice per removed person for what they lose in the next 14 days (A19).
        lost = [
            occ
            for occ in recurrence.expand(rule, exceptions, start=now, end=now + REMOVED_HORIZON)
            if occ.start > now  # not one in progress (R1 WR-01)
        ]
        if lost:
            payload = _payload(
                meeting,
                scope="removed",
                occurrence_date=lost[0].occurrence_date,
                start=lost[0].start,
                lost_dates=[occ.occurrence_date.isoformat() for occ in lost],
            )
            planned += to(
                removed - actors(people),
                MEETING_CANCELLED,
                lost[0].occurrence_date,
                people[-1],
                payload,
            )

    # One notice per recipient per kind and occurrence: the first planned one wins.
    seen: set[tuple[int, str, date]] = set()
    unique: list[_Planned] = []
    for p in planned:
        key = (p.user_id, p.kind, p.occurrence_date)
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


# ── RSVP alerts ──────────────────────────────────────────────────────────────


async def rsvp_alerts(
    db: AsyncSession,
    meeting: Meeting,
    rows: list[MeetingChange],
    *,
    attendees: set[int],
    roster: set[int],
    exceptions: list[recurrence.ExceptionRule],
    now: datetime,
) -> int:
    """The organizer's `meeting_rsvp` notices for one ready burst (D-18, D-20 step 3, A4, A6).
    It runs inside the burst processing, before the cursor moves past the burst's `rsvp` rows
    (07-11 hand-off: there is no second reader of the change rows). Per person and occurrence
    in the burst: an alert when their answer moved into `cant` (the first row's `from` is not
    `cant`, the last row's `to` is), the occurrence has not started, and the organizer is
    active, non-system, can see the meeting and is not the one who answered. The variant is
    `cant:<responder id>`: a second can't of the same person for the same occurrence is not
    re-alerted, another person's is. The reason is read from their answer now. Returns how
    many alerts were written."""
    if meeting.cancelled_at is not None:
        return 0
    organizer = meeting.organizer_id
    by_answer: dict[tuple[int, date], list[MeetingChange]] = {}
    for r in rows:
        if r.kind == "rsvp" and r.occurrence_date is not None:
            by_answer.setdefault((r.payload_json["user_id"], r.occurrence_date), []).append(r)
    into_cant = [
        key
        for key, answers in by_answer.items()
        if key[0] != organizer
        and answers[0].payload_json.get("from") != "cant"
        and answers[-1].payload_json.get("to") == "cant"
    ]
    if not into_cant or organizer not in roster:
        return 0
    lead = await db.get(User, organizer)
    if lead is None or not (is_lead(lead) or meeting.audience == "team" or organizer in attendees):
        return 0
    rule = meeting_service.rule_of(meeting)
    answers = {
        (row.user_id, row.occurrence_date): row
        for row in (
            await db.execute(
                select(MeetingRsvp).where(
                    MeetingRsvp.meeting_id == meeting.id,
                    MeetingRsvp.user_id.in_({uid for uid, _ in into_cant}),
                    MeetingRsvp.occurrence_date.in_({day for _, day in into_cant}),
                )
            )
        ).scalars()
    }
    written = 0
    for uid, day in sorted(into_cant, key=lambda key: (key[1], key[0])):
        answer = answers.get((uid, day))
        occ = recurrence.occurrence_on(rule, exceptions, day)
        if answer is None or answer.response != "cant":
            continue
        if occ is None or occ.status == "skipped" or occ.start <= now:
            continue
        payload = {
            "scope": "occurrence",
            "occurrence_date": day.isoformat(),
            "start": _iso(occ.start),
            "title": meeting.title,
            "response": "cant",
            "reason": answer.reason,
        }
        if await _notice(
            db,
            user_id=organizer,
            meeting_id=meeting.id,
            occurrence_date=day,
            kind=MEETING_RSVP,
            variant=f"cant:{uid}",
            link=link_for(meeting.id, day),
            payload=payload,
            now=now,
            subject_user_id=uid,
        ):
            written += 1
    return written


# How often one meeting that keeps failing is logged (R2 WR-03): a poison burst keeps its cursor,
# so it fails again every minute; its line is written at most once an hour per meeting and step.
STUCK_LOG_EVERY = timedelta(hours=1)
# In-process, (meeting id, step) → when its last line was written; a restart logs it again.
_stuck_logged: dict[tuple[int, str], datetime] = {}


def reset_stuck_log() -> None:
    """Forget when each failing meeting was last logged (the test suite, between tests)."""
    _stuck_logged.clear()


class MeetingNotifyError(RuntimeError):
    """A `meeting_notify` run in which at least two different meetings failed and no unit
    succeeded (R2 WR-03, R3 WR-03): a systemic fault, so the minute is `failed` in
    `scheduled_runs` instead of a healthy-looking `done`. It is not retried: a failed minute is
    re-claimable only after `RETRY_AFTER`, when it is no longer the current minute, so the next
    minute's run picks the same work up (the ledger dedupes, R3 IN-01). The message names counts
    and an exception class only, and it is raised `from None`, so no cause's text reaches the
    scheduler's log (R3 WR-02)."""


def describe_failure(exc: BaseException) -> str:
    """The class of `exc` and, when it has one, its code (R3 WR-02): an `AppError`'s `code`, a
    database error's driver exception class. Never the exception's text or arguments: a
    SQLAlchemy error's `str()` carries `[SQL: …] [parameters: …]` (a notice payload, a meeting
    title), and a `KeyError`'s carries the key it missed."""
    name = type(exc).__name__
    if isinstance(exc, AppError):
        return f"{name} ({exc.code})"
    if isinstance(exc, StatementError) and exc.orig is not None:
        return f"{name} ({type(exc.orig).__name__})"
    return name


def _frames(exc: BaseException) -> str:
    """The traceback of `exc` as frames only (file, line, function, source line), with no
    exception line and no chained cause (R3 WR-02)."""
    return "Traceback (frames only):\n" + "".join(traceback.format_tb(exc.__traceback__))


@dataclass
class _Failures:
    """The units of one run (a ready burst, one meeting's reminders, a failed expansion), the
    ones that failed and the meetings they belong to."""

    attempted: int = 0
    failed: int = 0
    failed_meetings: set[int] = field(default_factory=set)
    first: BaseException | None = None
    traced: bool = False

    def check(self) -> None:
        """Raise only for a systemic fault (a regression in `notify_user`, a schema drift): every
        unit attempted in the run failed, and they belong to at least two different meetings
        (R3 WR-03). One poison meeting alone (a zone the tzdata dropped, a hand-repaired change
        row) is logged, throttled, and the minute stays `done`: in most minutes it is the only
        meeting with work, and its cure is the cursor procedure (deploy/README.md "Meetings")."""
        if (
            self.attempted
            and self.failed == self.attempted
            and len(self.failed_meetings) >= 2
            and self.first is not None
        ):
            raise MeetingNotifyError(
                f"meeting_notify: all {self.failed} unit(s) of {len(self.failed_meetings)} "
                f"meetings failed, first {type(self.first).__name__}"
            ) from None


def _recovered(meeting_id: int, step: str) -> None:
    """A unit of `meeting_id` worked (R3 IN-03): its next failure is logged at once again."""
    _stuck_logged.pop((meeting_id, step), None)


def _skipped(
    meeting_id: int, step: str, exc: BaseException, *, failures: _Failures, now: datetime
) -> None:
    """R1 WR-03: one meeting that fails is logged by id and `describe_failure` (class and code,
    never the exception's text: R3 WR-02) and skipped; the rest of the minute goes on and
    commits. The first line of a run adds the traceback's frames (no exception text, no SQL
    parameters), and a meeting that keeps failing is logged at most once an hour per step
    (`STUCK_LOG_EVERY`, in-process, R2 WR-03) until one of its units works again (R3 IN-03)."""
    failures.failed += 1
    failures.failed_meetings.add(meeting_id)
    if failures.first is None:
        failures.first = exc
    key = (meeting_id, step)
    last = _stuck_logged.get(key)
    if last is not None and abs(now - last) < STUCK_LOG_EVERY:
        return
    _stuck_logged[key] = now
    log.warning(
        "meeting_notify: meeting %s skipped (%s): %s%s",
        meeting_id,
        step,
        describe_failure(exc),
        "" if failures.traced else "\n" + _frames(exc),
    )
    failures.traced = True


async def _one_burst(
    db: AsyncSession,
    meeting_id: int,
    cursor_id: int,
    last_id: int,
    *,
    attendees: set[int],
    roster: set[int],
    exceptions: list[recurrence.ExceptionRule],
    now: datetime,
) -> tuple[int, int]:
    """One ready burst: its notices, its RSVP alerts and the cursor past it."""
    # `get`, not the batch's object: a failed meeting's savepoint rollback may have expired it.
    meeting = await db.get(Meeting, meeting_id)
    assert meeting is not None  # a meeting is never deleted (D-10)
    rows = await _burst_rows(db, meeting_id, cursor_id, last_id)
    planned = _plan_burst(
        meeting, rows, attendees=attendees, roster=roster, exceptions=exceptions, now=now
    )
    written = 0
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
    alerts = await rsvp_alerts(
        db, meeting, rows, attendees=attendees, roster=roster, exceptions=exceptions, now=now
    )
    await _advance(db, meeting_id, last_id)
    return written, alerts


async def change_notices(
    db: AsyncSession, *, now: datetime, failures: _Failures | None = None
) -> tuple[int, int]:
    """Turn every ready burst of `meeting_changes` into notices and the organizer's RSVP alerts,
    and move its meeting's cursor past it (D-20, A5). Each burst runs in its own savepoint (R1
    WR-03): one that raises (a hand-repaired change row, a zone the tzdata no longer has) is
    rolled back, logged and skipped with its cursor where it was, and never holds back another
    meeting's notices. Returns `(change notices, rsvp alerts)` written. Flush only."""
    failures = failures if failures is not None else _Failures()
    ready = await _ready_bursts(db, now)
    if not ready:
        return 0, 0
    ids = [meeting_id for meeting_id, _, _ in ready]
    meetings = list((await db.execute(select(Meeting).where(Meeting.id.in_(ids)))).scalars())
    attendees = await meeting_service.current_attendees(db, meetings)
    roster = await meeting_service.roster_ids(db)
    exceptions = await meeting_service.exception_rules(db, ids)
    written = alerts = 0
    for meeting_id, cursor_id, last_id in ready:
        failures.attempted += 1
        try:
            async with db.begin_nested():
                w, a = await _one_burst(
                    db,
                    meeting_id,
                    cursor_id,
                    last_id,
                    attendees=attendees.get(meeting_id, set()),
                    roster=roster,
                    exceptions=exceptions.get(meeting_id, []),
                    now=now,
                )
        except Exception as exc:
            _skipped(meeting_id, "changes", exc, failures=failures, now=now)
            continue
        _recovered(meeting_id, "changes")
        written += w
        alerts += a
    await db.flush()
    return written, alerts


# ── Reminders ────────────────────────────────────────────────────────────────


def due_lead(start: datetime, now: datetime) -> str | None:
    """The nearest reminder lead due for an occurrence starting at `start` (D-20): `15m` once
    `now >= start - 15 min`, else `24h` once `now >= start - 24 h`, None before that and from
    the start on. After downtime only the nearest due lead goes out; the farther one never
    follows (its moment has passed)."""
    if now >= start:
        return None
    for lead, delta in REMINDER_LEADS:
        if now >= start - delta:
            return lead
    return None


async def reminders(db: AsyncSession, *, now: datetime, failures: _Failures | None = None) -> int:
    """The `meeting_reminder` notices due now (D-20 step 2, D-23, D-25, A4, Pitfall 6): for every
    occurrence of a meeting that is not cancelled, not skipped and starts within
    `REMINDER_SCAN`, each attendee (now) whose switch for the due lead is on and whose answer is
    not `cant` gets the `24h` reminder once per occurrence (variant `24h`, R1 IN-01) and the
    `15m` one per start (variant `15m@<start UTC minute>Z`), so a moved occurrence gets its
    15-minute reminder at its new time and never at the old one. A bounded number of queries for any number of meetings; with nothing due it writes
    nothing. Returns how many reminders were written."""
    failures = failures if failures is not None else _Failures()
    meetings = list(
        (await db.execute(select(Meeting).where(Meeting.cancelled_at.is_(None)))).scalars()
    )
    if not meetings:
        return 0
    ids = [m.id for m in meetings]
    exceptions = await meeting_service.exception_rules(db, ids)
    # Plain values before any savepoint: a rolled-back one may expire the ORM rows (R1 WR-03).
    titles = {m.id: m.title for m in meetings}
    due: list[tuple[Meeting, recurrence.Occurrence, str]] = []
    for meeting in meetings:
        try:
            found = recurrence.expand(
                meeting_service.rule_of(meeting),
                exceptions.get(meeting.id, []),
                start=now,
                end=now + REMINDER_SCAN,
            )
        except Exception as exc:  # R1 WR-03: one bad meeting never stops every reminder
            # A failed expansion is a unit of the run; a clean one with nothing due is not.
            failures.attempted += 1
            _skipped(meeting.id, "reminders", exc, failures=failures, now=now)
            continue
        has_due = False
        for occ in found:
            lead = due_lead(occ.start, now) if occ.status != "skipped" else None
            if lead is not None:
                due.append((meeting, occ, lead))
                has_due = True
        if not has_due:  # expanded cleanly with nothing due: its reminders work again
            _recovered(meeting.id, "reminders")
    if not due:
        return 0
    attendees = await meeting_service.current_attendees(db, [m for m, _, _ in due])
    people = {uid for users in attendees.values() for uid in users}
    switches = {
        uid: {"24h": on_24h, "15m": on_15m}
        for uid, on_24h, on_15m in await db.execute(
            select(User.id, User.meeting_remind_24h, User.meeting_remind_15m).where(
                User.id.in_(people)
            )
        )
    }
    cant = {
        (meeting_id, day, uid)
        for meeting_id, day, uid in await db.execute(
            select(MeetingRsvp.meeting_id, MeetingRsvp.occurrence_date, MeetingRsvp.user_id).where(
                MeetingRsvp.meeting_id.in_({m.id for m, _, _ in due}),
                MeetingRsvp.occurrence_date.in_({occ.occurrence_date for _, occ, _ in due}),
                MeetingRsvp.response == "cant",
            )
        )
    }
    # The 24 h reminder goes out once per person and occurrence, whatever its start (R1 IN-01):
    # a move or a series retime inside the last day is its own `meeting_changed` notice, so it
    # never brings a second "tomorrow" reminder. `24h@…` is the variant before the fix.
    reminded = set()
    if any(lead == "24h" for _, _, lead in due):
        reminded = {
            (meeting_id, day, uid)
            for meeting_id, day, uid in await db.execute(
                select(
                    MeetingNotice.meeting_id, MeetingNotice.occurrence_date, MeetingNotice.user_id
                ).where(
                    MeetingNotice.kind == MEETING_REMINDER,
                    MeetingNotice.variant.startswith("24h"),
                    MeetingNotice.meeting_id.in_({m.id for m, _, _ in due}),
                    MeetingNotice.occurrence_date.in_({occ.occurrence_date for _, occ, _ in due}),
                )
            )
        }
    by_meeting: dict[int, list[tuple[recurrence.Occurrence, str]]] = {}
    for meeting, occ, lead in due:
        by_meeting.setdefault(meeting.id, []).append((occ, lead))
    written = 0
    for meeting_id, items in by_meeting.items():
        failures.attempted += 1
        try:
            async with db.begin_nested():  # R1 WR-03: one savepoint per meeting
                count = 0
                for occ, lead in items:
                    count += await _remind(
                        db,
                        meeting_id,
                        titles[meeting_id],
                        occ,
                        lead,
                        users=attendees.get(meeting_id, set()),
                        switches=switches,
                        cant=cant,
                        reminded=reminded,
                        now=now,
                    )
        except Exception as exc:
            _skipped(meeting_id, "reminders", exc, failures=failures, now=now)
            continue
        _recovered(meeting_id, "reminders")
        written += count
    await db.flush()
    return written


async def _remind(
    db: AsyncSession,
    meeting_id: int,
    title: str,
    occ: recurrence.Occurrence,
    lead: str,
    *,
    users: set[int],
    switches: dict[int, dict[str, bool]],
    cant: set[tuple[int, date, int]],
    reminded: set[tuple[int, date, int]],
    now: datetime,
) -> int:
    """The `lead` reminders of one occurrence for every attendee whose switch is on and who has
    not answered `cant` (nor, for `24h`, already had one for this occurrence). Returns how many
    were written."""
    day = occ.occurrence_date
    payload = {
        "scope": "occurrence",
        "occurrence_date": day.isoformat(),
        "start": _iso(occ.start),
        "lead": lead,
        "title": title,
    }
    variant = "24h" if lead == "24h" else f"{lead}@{occ.start.astimezone(UTC):%Y-%m-%dT%H:%M}Z"
    written = 0
    for uid in sorted(users):
        key = (meeting_id, day, uid)
        if not switches.get(uid, {}).get(lead) or key in cant:
            continue
        if lead == "24h" and key in reminded:
            continue
        if await _notice(
            db,
            user_id=uid,
            meeting_id=meeting_id,
            occurrence_date=day,
            kind=MEETING_REMINDER,
            variant=variant,
            link=link_for(meeting_id, day),
            payload=payload,
            now=now,
        ):
            written += 1
    return written


async def run(db: AsyncSession, *, now: datetime) -> NotifyResult:
    """One minute of the `meeting_notify` job (D-20): the change notices with the organizer's
    RSVP alerts (one pass over the ready bursts), then the reminders. Flush only; the scheduler
    commits. When every unit of the run failed and at least two meetings failed it raises
    `MeetingNotifyError` (R2 WR-03, R3 WR-03), so a systemic fault makes the minute `failed`,
    not a healthy `done`; one failing meeting alone is only logged."""
    now = now.astimezone(UTC)
    failures = _Failures()
    changed, alerts = await change_notices(db, now=now, failures=failures)
    reminded = await reminders(db, now=now, failures=failures)
    failures.check()
    return NotifyResult(change_notices=changed, reminders=reminded, rsvp_alerts=alerts)
