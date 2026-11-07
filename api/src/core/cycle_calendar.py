"""Pure ISO-week and time-zone math for weekly cycles (D-08, D-09, D-11).

A cycle is one ISO week in `TEAM_TZ` (Europe/Moscow by default). Its attribution window is the
full Monday 00:00 → next Monday 00:00 local time, stored as aware UTC instants; the planning
range shown to people is Monday to Friday. Weeks are labelled by ISO year, so 2026-12-28 … 2027-01-03
is `2026-W53` and is followed by `2027-W01`.

No database, no settings and no clock here: callers pass the instant and the zone. The boundary
tests in `tests/test_cycle_calendar.py` pin every edge (D-11).
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta, tzinfo

from .errors import UnprocessableError

_KEY_RE = re.compile(r"^([0-9]{4})-W([0-9]{2})$", re.IGNORECASE)
_KEY_HINT = "Cycle keys look like 2026-W46."


def week_of(instant: datetime, tz: tzinfo) -> tuple[int, int]:
    """(iso_year, iso_week) of an aware instant, seen in `tz`."""
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("week_of needs an aware datetime")
    iso_year, iso_week, _ = instant.astimezone(tz).isocalendar()
    return iso_year, iso_week


def _local_midnight_utc(day: date, tz: tzinfo) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(UTC)


def bounds(iso_year: int, iso_week: int, tz: tzinfo) -> tuple[datetime, datetime]:
    """[starts_at, ends_at) as aware UTC: Monday 00:00 local to the next Monday 00:00 local."""
    monday = date.fromisocalendar(iso_year, iso_week, 1)
    return _local_midnight_utc(monday, tz), _local_midnight_utc(monday + timedelta(days=7), tz)


def first_last_day(iso_year: int, iso_week: int) -> tuple[date, date]:
    """The displayed planning range: Monday and Friday of the ISO week."""
    return date.fromisocalendar(iso_year, iso_week, 1), date.fromisocalendar(iso_year, iso_week, 5)


def cycle_key(iso_year: int, iso_week: int) -> str:
    return f"{iso_year}-W{iso_week:02d}"


def next_week(iso_year: int, iso_week: int) -> tuple[int, int]:
    following = date.fromisocalendar(iso_year, iso_week, 1) + timedelta(days=7)
    y, w, _ = following.isocalendar()
    return y, w


def prev_week(iso_year: int, iso_week: int) -> tuple[int, int]:
    """The mirror of `next_week`: `prev_week(2027, 1) == (2026, 53)`."""
    preceding = date.fromisocalendar(iso_year, iso_week, 1) - timedelta(days=7)
    y, w, _ = preceding.isocalendar()
    return y, w


def parse_cycle_key(value: str) -> tuple[int, int]:
    """`2026-W46` (case-insensitive, trimmed) → (2026, 46). Anything else, including a week the
    ISO year does not have (`2027-W53`, `W00`, `W54`), is 422 `invalid_cycle_key`."""
    match = _KEY_RE.match(value.strip()) if isinstance(value, str) else None
    if match is None:
        raise UnprocessableError("invalid_cycle_key", _KEY_HINT)
    iso_year, iso_week = int(match.group(1)), int(match.group(2))
    try:
        date.fromisocalendar(iso_year, iso_week, 1)
    except ValueError:
        raise UnprocessableError("invalid_cycle_key", _KEY_HINT) from None
    return iso_year, iso_week
