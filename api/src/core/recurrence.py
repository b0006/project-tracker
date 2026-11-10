"""Meeting recurrence (Phase 7, CAL-02; D-13, D-14, D-15, A1): a series is stored in the
organizer's zone and expanded into UTC occurrences. Pure: stdlib plus `core.errors`, no I/O.

A series is a local wall time (`start_local`, naive, `YYYY-MM-DDTHH:MM`) in an IANA zone (`tz`,
already checked by `core.timezones.normalise_zone`), a duration, a recurrence (`once`, `weekly`,
`biweekly`) and an inclusive `until_date`. Each original local date (`start_local.date()` plus
k times 7 or 14 days) gets the series' wall time attached in `ZoneInfo(tz)` and is converted to
UTC, so a 20:00 Berlin weekly stays 20:00 Berlin across the DST changes and moves in UTC.

`fold=0` everywhere, which is RFC 5545 §3.3.5: a local time that does not occur (the
spring-forward gap) is read with the UTC offset from before the gap (Berlin 2027-03-28 02:30 is
01:30Z, which reads back as 03:30 CEST), and one that occurs twice (the fall-back overlap) is the
first instant (New York 2026-11-01 01:30 is 05:30Z, EDT). A1 corrects D-13's "first valid instant
after the gap" to this. `start_local` on every `Occurrence` is the round-trip wall time of its
UTC start (`wall`), so the page, MCP and the ICS feed agree on what the clock says.

The occurrence key is the ORIGINAL local date (`occurrence_date`), stable across a move: RSVPs,
exceptions, notes and notices are stored under it. A skip removes the occurrence (kept with
status `skipped` only on request); a move gives it a new local start in the series' zone, which
may fall on another date. A skip of a moved occurrence keeps the move's start and duration (R3
WR-01): the skipped occurrence sits at the moved time, so a restore (back to the move) and the
"already started" checks are judged against it. An exception for a date the series no longer has (after an edit) is
inactive (D-12): it is ignored, never an error.

A window is a UTC instant range; an occurrence is inside it when it overlaps (`end > start` of
the window and `start < end` of the window), so a meeting in progress is inside a window that
starts now and one that only touches an edge is not. `expand` refuses (422 `invalid_range`) an
empty window, one longer than `MAX_WINDOW`, one too close to `datetime.min` / `datetime.max` and
one that would yield more than `MAX_OCCURRENCES`; it never iterates from the series start
(`original_dates` jumps to the window, T-07-12).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from .errors import UnprocessableError

RECURRENCES = ("once", "weekly", "biweekly")
STEP_DAYS = {"weekly": 7, "biweekly": 14}
EXCEPTION_ACTIONS = ("skip", "move")
MAX_OCCURRENCES = 500
MAX_WINDOW = timedelta(days=366)
LOCAL_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$", re.ASCII)

# UTC offsets reach ±14 h, so the local dates of a UTC window are widened by a day on each side
# (plus the duration's whole days on the left, so a long meeting in progress is still seen).
_PAD = timedelta(days=1)
# The window ends the expansion can always represent (R1 WR-02): far enough from `datetime.min`
# and `datetime.max` for the pads, a zone shift and one more `MAX_WINDOW`. A window past them is
# 422 `invalid_range`, never an `OverflowError`.
_FLOOR = datetime.min.replace(tzinfo=UTC) + MAX_WINDOW + 3 * _PAD
_CEILING = datetime.max.replace(tzinfo=UTC) - MAX_WINDOW - 3 * _PAD


@dataclass(frozen=True)
class SeriesRule:
    start_local: datetime
    tz: str
    duration_min: int
    recurrence: str
    until_date: date | None = None


@dataclass(frozen=True)
class ExceptionRule:
    occurrence_date: date
    action: str
    start_local: datetime | None = None
    duration_min: int | None = None

    def __post_init__(self) -> None:
        if self.action not in EXCEPTION_ACTIONS:
            raise ValueError("exception action must be skip or move")
        # A skip may keep the start of the move it replaced (R3 WR-01); a move needs one.
        if self.action == "move" and self.start_local is None:
            raise ValueError("a move needs a start_local")


@dataclass(frozen=True)
class Occurrence:
    occurrence_date: date
    start: datetime
    end: datetime
    start_local: datetime
    status: str
    original_start: datetime


def _invalid_range(detail: str) -> UnprocessableError:
    return UnprocessableError("invalid_range", detail)


def parse_local(value: str) -> datetime:
    """`YYYY-MM-DDTHH:MM` exactly (ASCII digits, no seconds, no zone) as a naive wall time."""
    if not isinstance(value, str) or not LOCAL_RE.fullmatch(value):
        raise ValueError("expected YYYY-MM-DDTHH:MM")
    return datetime.fromisoformat(value)


def format_local(value: datetime) -> str:
    """The `YYYY-MM-DDTHH:MM` form of a wall time (zero-padded on every platform)."""
    v = value
    return f"{v.year:04d}-{v.month:02d}-{v.day:02d}T{v.hour:02d}:{v.minute:02d}"


def to_utc(local: datetime, tz: str) -> datetime:
    """The UTC instant of a naive wall time in `tz` (fold=0: gap → pre-gap offset, overlap →
    the first instant)."""
    return local.replace(tzinfo=ZoneInfo(tz), fold=0).astimezone(UTC)


def wall(instant: datetime, tz: str) -> datetime:
    """The naive wall time of a UTC instant in `tz` (the normalised `start_local`)."""
    return instant.astimezone(ZoneInfo(tz)).replace(tzinfo=None)


def _check_recurrence(rule: SeriesRule) -> None:
    if rule.recurrence not in RECURRENCES:
        raise ValueError("unknown recurrence")


def _last_date(rule: SeriesRule) -> date | None:
    """The last possible original date, or None for an open-ended series."""
    if rule.recurrence == "once":
        return rule.start_local.date()
    return rule.until_date


def original_dates(rule: SeriesRule, lo: date, hi: date) -> Iterator[date]:
    """The series' original local dates in `lo..hi` (both inclusive), in order. Jumps straight to
    the window with one division instead of walking from the series start."""
    _check_recurrence(rule)
    first = rule.start_local.date()
    last = _last_date(rule)
    if last is not None and last < hi:
        hi = last
    if rule.recurrence == "once":
        if lo <= first <= hi:
            yield first
        return
    step = STEP_DAYS[rule.recurrence]
    k = max(0, (lo - first).days // step)
    d = first + timedelta(days=k * step)
    while d <= hi:
        if d >= lo:
            yield d
        d += timedelta(days=step)


def is_original_date(rule: SeriesRule, d: date) -> bool:
    """True only on a date the series has (up to `until_date`)."""
    _check_recurrence(rule)
    first = rule.start_local.date()
    last = _last_date(rule)
    if d < first or (last is not None and d > last):
        return False
    if rule.recurrence == "once":
        return d == first
    return (d - first).days % STEP_DAYS[rule.recurrence] == 0


def _build(rule: SeriesRule, d: date, exception: ExceptionRule | None) -> Occurrence:
    original_start = to_utc(datetime.combine(d, rule.start_local.time()), rule.tz)
    if exception is not None and exception.start_local is not None:
        # A move, or a skip of a moved occurrence (R3 WR-01): it sits at the moved time.
        start = to_utc(exception.start_local, rule.tz)
        duration = exception.duration_min or rule.duration_min
        status = "moved" if exception.action == "move" else "skipped"
    else:
        start = original_start
        duration = rule.duration_min
        status = "skipped" if exception is not None else "scheduled"
    return Occurrence(
        occurrence_date=d,
        start=start,
        end=start + timedelta(minutes=duration),
        start_local=wall(start, rule.tz),
        status=status,
        original_start=original_start,
    )


def _sort_key(occ: Occurrence) -> tuple[datetime, date]:
    return (occ.start, occ.occurrence_date)


def _active_exceptions(
    rule: SeriesRule, exceptions: Iterable[ExceptionRule]
) -> dict[date, ExceptionRule]:
    return {
        ex.occurrence_date: ex for ex in exceptions if is_original_date(rule, ex.occurrence_date)
    }


def expand(
    rule: SeriesRule,
    exceptions: Sequence[ExceptionRule],
    *,
    start: datetime,
    end: datetime,
    include_skipped: bool = False,
) -> list[Occurrence]:
    """Every occurrence overlapping the UTC window `[start, end)`, sorted by start then key."""
    if start.tzinfo is None or end.tzinfo is None:
        raise _invalid_range("The range needs a time zone.")
    if end <= start:
        raise _invalid_range("The range is empty.")
    if end - start > MAX_WINDOW:
        raise _invalid_range("The range is longer than 366 days.")
    if start < _FLOOR or end > _CEILING:
        raise _invalid_range("The range is too far from today.")
    _check_recurrence(rule)

    zone = ZoneInfo(rule.tz)
    pad_left = _PAD + timedelta(days=rule.duration_min // 1440)
    lo = start.astimezone(zone).date() - pad_left
    hi = end.astimezone(zone).date() + _PAD
    active = _active_exceptions(rule, exceptions)

    candidates = set(original_dates(rule, lo, hi))
    # A move (or a skipped move, R3 WR-01) may bring an occurrence into the window from a date
    # outside it; moves are few.
    candidates.update(d for d, ex in active.items() if ex.start_local is not None)

    found: list[Occurrence] = []
    for d in candidates:
        occ = _build(rule, d, active.get(d))
        if occ.status == "skipped" and not include_skipped:
            continue
        if occ.end > start and occ.start < end:
            found.append(occ)
            if len(found) > MAX_OCCURRENCES:
                raise _invalid_range("The range holds more than 500 occurrences.")
    found.sort(key=_sort_key)
    return found


def occurrence_on(
    rule: SeriesRule, exceptions: Sequence[ExceptionRule], d: date
) -> Occurrence | None:
    """The occurrence keyed `d` (a skip included, with its status), or None when the series has
    no such date."""
    if not is_original_date(rule, d):
        return None
    return _build(rule, d, _active_exceptions(rule, exceptions).get(d))


def _last_instant(rule: SeriesRule, exceptions: Sequence[ExceptionRule]) -> datetime | None:
    """An instant after which the series has nothing left, or None when it is open-ended."""
    last = _last_date(rule)
    if last is None:
        return None
    instants = [
        to_utc(datetime.combine(last, rule.start_local.time()), rule.tz)
        + timedelta(minutes=rule.duration_min)
    ]
    for ex in _active_exceptions(rule, exceptions).values():
        if ex.action == "move" and ex.start_local is not None:
            minutes = ex.duration_min or rule.duration_min
            instants.append(to_utc(ex.start_local, rule.tz) + timedelta(minutes=minutes))
    return max(instants)


# How far `first_starting_after` looks past `after` (or past the series' first start, for a
# series that begins later): a little over a year (R2 IN-06).
FIRST_AFTER_HORIZON = timedelta(days=400)


def first_starting_after(
    rule: SeriesRule,
    exceptions: Sequence[ExceptionRule],
    *,
    after: datetime,
    horizon: timedelta = FIRST_AFTER_HORIZON,
) -> Occurrence | None:
    """The first occurrence that is not skipped and starts after `after` (R2 IN-06), however
    many are in progress at `after` (moves can stack overlapping ones). Found one window at a
    time from `after` (or the series' first start, whichever is later) for at most `horizon`,
    never past the series' end or the last representable window; None when there is none."""
    active = _active_exceptions(rule, exceptions)
    earliest = [to_utc(rule.start_local, rule.tz)]
    earliest += [
        to_utc(ex.start_local, rule.tz)
        for ex in active.values()
        if ex.action == "move" and ex.start_local is not None
    ]
    cursor = max(after, min(earliest) - _PAD)
    if cursor >= _CEILING:  # nothing representable is left (R1 WR-02)
        return None
    stop = cursor + min(horizon, _CEILING - cursor)
    last = _last_instant(rule, exceptions)
    if last is not None:
        stop = min(stop, last)
    while cursor < stop:
        window_end = min(cursor + MAX_WINDOW, stop)
        # Sorted by start: anything only in a later window starts after this one's end.
        for occ in expand(rule, exceptions, start=cursor, end=window_end):
            if occ.start > after:
                return occ
        cursor = window_end
    return None


def next_occurrences(
    rule: SeriesRule,
    exceptions: Sequence[ExceptionRule],
    *,
    after: datetime,
    count: int,
) -> list[Occurrence]:
    """The first `count` occurrences (at most `MAX_OCCURRENCES`) that are not skipped and end
    after `after`, sorted by start, found one 366-day window at a time and never past the last
    representable window (`_CEILING`)."""
    if count <= 0:
        return []
    count = min(count, MAX_OCCURRENCES)
    active = _active_exceptions(rule, exceptions)
    earliest = [to_utc(rule.start_local, rule.tz)]
    earliest += [
        to_utc(ex.start_local, rule.tz)
        for ex in active.values()
        if ex.action == "move" and ex.start_local is not None
    ]
    # Jump over the empty years before a far-future series; never start before `after`.
    cursor = max(after, min(earliest) - _PAD)
    last = _last_instant(rule, exceptions)
    found: dict[date, Occurrence] = {}
    while last is None or cursor < last:
        if cursor >= _CEILING:  # nothing representable is left (R1 WR-02)
            break
        window_end = min(cursor + MAX_WINDOW, _CEILING)
        for occ in expand(rule, exceptions, start=cursor, end=window_end):
            if occ.end > after:
                found.setdefault(occ.occurrence_date, occ)
        # Anything only in a later window starts after every occurrence found so far.
        if len(found) >= count:
            break
        cursor = window_end
    return sorted(found.values(), key=_sort_key)[:count]
