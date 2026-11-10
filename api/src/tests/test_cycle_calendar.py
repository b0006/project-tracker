"""Pure ISO-week and time-zone math for weekly cycles (CYC-01; D-08, D-09, D-11).

These run before any cycle service exists (D-11). Every boundary below was computed with
`zoneinfo` in the phase research (RESEARCH Pattern 3). Moscow is UTC+3 all year.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
import time_machine
from pydantic import ValidationError

from src.core.config import Settings
from src.core.cycle_calendar import (
    bounds,
    cycle_key,
    first_last_day,
    next_week,
    parse_cycle_key,
    prev_week,
    week_of,
)
from src.core.errors import UnprocessableError

MSK = ZoneInfo("Europe/Moscow")


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    ("iso_year", "iso_week", "starts_at", "ends_at"),
    [
        (2026, 45, _utc(2026, 11, 1, 21), _utc(2026, 11, 8, 21)),
        (2026, 46, _utc(2026, 11, 8, 21), _utc(2026, 11, 15, 21)),
        (2026, 52, _utc(2026, 12, 20, 21), _utc(2026, 12, 27, 21)),
        (2026, 53, _utc(2026, 12, 27, 21), _utc(2027, 1, 3, 21)),
        (2027, 1, _utc(2027, 1, 3, 21), _utc(2027, 1, 10, 21)),
    ],
)
def test_bounds_are_monday_to_monday_in_moscow(iso_year, iso_week, starts_at, ends_at):
    start, end = bounds(iso_year, iso_week, MSK)
    assert (start, end) == (starts_at, ends_at)
    assert start.tzinfo is UTC and end.tzinfo is UTC


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (_utc(2026, 11, 8, 20, 59, 59), (2026, 45)),
        (_utc(2026, 11, 8, 21, 0, 0), (2026, 46)),
        (_utc(2027, 1, 3, 20, 59, 59), (2026, 53)),
        (_utc(2027, 1, 3, 21, 0, 0), (2027, 1)),
    ],
)
def test_week_of_edges(instant, expected):
    assert week_of(instant, MSK) == expected


def test_week_of_refuses_a_naive_instant():
    with pytest.raises(ValueError):
        week_of(datetime(2026, 11, 9, 12), MSK)


def test_first_last_day_is_monday_to_friday_across_the_new_year():
    assert first_last_day(2026, 53) == (date(2026, 12, 28), date(2027, 1, 1))
    assert first_last_day(2026, 46) == (date(2026, 11, 9), date(2026, 11, 13))


def test_next_week_rolls_through_w53():
    assert next_week(2026, 52) == (2026, 53)
    assert next_week(2026, 53) == (2027, 1)
    assert next_week(2027, 1) == (2027, 2)


@pytest.mark.parametrize(
    ("week", "previous"),
    [((2027, 1), (2026, 53)), ((2026, 1), (2025, 52)), ((2026, 47), (2026, 46))],
)
def test_prev_week_mirrors_next_week(week, previous):
    assert prev_week(*week) == previous
    assert next_week(*previous) == week


def test_cycle_key_is_iso_year_and_two_digit_week():
    assert cycle_key(2027, 1) == "2027-W01"
    assert cycle_key(2026, 53) == "2026-W53"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("2026-W46", (2026, 46)), (" 2026-w46 ", (2026, 46)), ("2026-W53", (2026, 53))],
)
def test_parse_cycle_key_accepts(value, expected):
    assert parse_cycle_key(value) == expected


@pytest.mark.parametrize("value", ["2027-W53", "2026-W54", "2026-W00", "abc", "2026-46", ""])
def test_parse_cycle_key_rejects(value):
    with pytest.raises(UnprocessableError) as exc:
        parse_cycle_key(value)
    assert exc.value.code == "invalid_cycle_key"
    assert exc.value.status_code == 422


def test_time_machine_freezes_the_clock_inside_w53():
    with time_machine.travel(datetime(2026, 12, 30, 12, tzinfo=UTC), tick=False):
        assert week_of(datetime.now(UTC), MSK) == (2026, 53)


def test_team_tz_defaults_to_moscow_and_rejects_unknown_zones():
    assert Settings().TEAM_TZ == "Europe/Moscow"
    with pytest.raises(ValidationError):
        Settings(TEAM_TZ="Mars/Olympus")


@pytest.mark.parametrize("zone", ["Etc/UTC", "GMT", "EST", "localtime", "Factory", "europe/moscow"])
def test_team_tz_must_be_a_zone_the_picker_accepts(zone):
    """R1 IN-03: a name `ZoneInfo` loads but the zone rule refuses stops the stack at start-up,
    so the team default is always a zone the picker lists and an edit can set."""
    with pytest.raises(ValidationError, match="TEAM_TZ"):
        Settings(_env_file=None, TEAM_TZ=zone)
    assert Settings(_env_file=None, TEAM_TZ="UTC").TEAM_TZ == "UTC"
    assert Settings(_env_file=None, TEAM_TZ="Asia/Vladivostok").TEAM_TZ == "Asia/Vladivostok"
