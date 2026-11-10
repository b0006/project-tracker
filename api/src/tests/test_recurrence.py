"""Meeting expansion in the organizer's zone (Phase 7, CAL-02; D-13, D-14, D-15, A1).

Every UTC instant below is the RESEARCH Q2 table, probed with stdlib `zoneinfo` (fold=0, which is
RFC 5545 §3.3.5: a nonexistent local time takes the offset from before the gap, an ambiguous one
the first instant). The tables are the contract: occurrence keys (the original local date) and
the gap/overlap rule become stored RSVP, exception and notice keys from 07-06 on.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta

import pytest

from src.core import recurrence
from src.core.errors import UnprocessableError
from src.core.recurrence import (
    ExceptionRule,
    Occurrence,
    SeriesRule,
    expand,
    first_starting_after,
    format_local,
    is_original_date,
    next_occurrences,
    occurrence_on,
    original_dates,
    parse_local,
    to_utc,
    wall,
)


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def _rule(
    start_local: str,
    tz: str,
    recurrence_kind: str = "weekly",
    *,
    duration_min: int = 60,
    until: date | None = None,
) -> SeriesRule:
    return SeriesRule(
        start_local=parse_local(start_local),
        tz=tz,
        duration_min=duration_min,
        recurrence=recurrence_kind,
        until_date=until,
    )


def _starts(occurrences: list[Occurrence]) -> list[tuple[date, datetime]]:
    return [(o.occurrence_date, o.start) for o in occurrences]


# --- The pinned Q2 table -------------------------------------------------------------------------

Q2_TABLE = [
    pytest.param(
        "2026-10-15T20:00",
        "Europe/Berlin",
        "weekly",
        [
            (date(2026, 10, 15), _utc(2026, 10, 15, 18)),
            (date(2026, 10, 22), _utc(2026, 10, 22, 18)),
            (date(2026, 10, 29), _utc(2026, 10, 29, 19)),
        ],
        id="berlin-weekly-autumn",
    ),
    pytest.param(
        "2026-10-15T20:00",
        "Europe/Berlin",
        "biweekly",
        [
            (date(2026, 10, 15), _utc(2026, 10, 15, 18)),
            (date(2026, 10, 29), _utc(2026, 10, 29, 19)),
            (date(2026, 11, 12), _utc(2026, 11, 12, 19)),
        ],
        id="berlin-biweekly-autumn",
    ),
    pytest.param(
        "2027-03-18T20:00",
        "Europe/Berlin",
        "weekly",
        [
            (date(2027, 3, 18), _utc(2027, 3, 18, 19)),
            (date(2027, 3, 25), _utc(2027, 3, 25, 19)),
            (date(2027, 4, 1), _utc(2027, 4, 1, 18)),
        ],
        id="berlin-weekly-spring",
    ),
    pytest.param(
        "2026-10-25T20:00",
        "America/New_York",
        "weekly",
        [
            (date(2026, 10, 25), _utc(2026, 10, 26, 0)),
            (date(2026, 11, 1), _utc(2026, 11, 2, 1)),
            (date(2026, 11, 8), _utc(2026, 11, 9, 1)),
        ],
        id="new-york-weekly-autumn",
    ),
    pytest.param(
        "2027-03-07T20:00",
        "America/New_York",
        "weekly",
        [
            (date(2027, 3, 7), _utc(2027, 3, 8, 1)),
            (date(2027, 3, 14), _utc(2027, 3, 15, 0)),
        ],
        id="new-york-weekly-spring",
    ),
    pytest.param(
        "2026-09-27T20:00",
        "Australia/Sydney",
        "weekly",
        [
            (date(2026, 9, 27), _utc(2026, 9, 27, 10)),
            (date(2026, 10, 4), _utc(2026, 10, 4, 9)),
            (date(2026, 10, 11), _utc(2026, 10, 11, 9)),
        ],
        id="sydney-weekly-spring",
    ),
    pytest.param(
        "2026-03-29T20:00",
        "Australia/Sydney",
        "weekly",
        [
            (date(2026, 3, 29), _utc(2026, 3, 29, 9)),
            (date(2026, 4, 5), _utc(2026, 4, 5, 10)),
        ],
        id="sydney-weekly-autumn",
    ),
    pytest.param(
        "2026-10-22T20:00",
        "Asia/Kolkata",
        "weekly",
        [
            (date(2026, 10, 22), _utc(2026, 10, 22, 14, 30)),
            (date(2026, 10, 29), _utc(2026, 10, 29, 14, 30)),
            (date(2026, 11, 5), _utc(2026, 11, 5, 14, 30)),
        ],
        id="kolkata-weekly",
    ),
    pytest.param(
        "2026-10-22T20:00",
        "Asia/Kolkata",
        "biweekly",
        [
            (date(2026, 10, 22), _utc(2026, 10, 22, 14, 30)),
            (date(2026, 11, 5), _utc(2026, 11, 5, 14, 30)),
            (date(2026, 11, 19), _utc(2026, 11, 19, 14, 30)),
        ],
        id="kolkata-biweekly",
    ),
    pytest.param(
        "2026-11-12T20:00",
        "Europe/Moscow",
        "weekly",
        [
            (date(2026, 11, 12), _utc(2026, 11, 12, 17)),
            (date(2026, 11, 19), _utc(2026, 11, 19, 17)),
        ],
        id="moscow-weekly",
    ),
    pytest.param(
        "2026-11-12T20:00",
        "Europe/Moscow",
        "once",
        [(date(2026, 11, 12), _utc(2026, 11, 12, 17))],
        id="moscow-once",
    ),
]


@pytest.mark.parametrize(("start_local", "tz", "kind", "expected"), Q2_TABLE)
def test_q2_table(
    start_local: str, tz: str, kind: str, expected: list[tuple[date, datetime]]
) -> None:
    rule = _rule(start_local, tz, kind)
    window_start = expected[0][1] - timedelta(hours=1)
    window_end = expected[-1][1] + timedelta(minutes=30)
    got = expand(rule, [], start=window_start, end=window_end)
    assert _starts(got) == expected
    for occ in got:
        # The wall time stays 20:00 in the organizer's zone across every DST change.
        assert format_local(occ.start_local)[11:] == "20:00"
        assert occ.end - occ.start == timedelta(minutes=60)
        assert occ.status == "scheduled"
        assert occ.original_start == occ.start
        assert occ.start.tzinfo is UTC


GAP_AND_OVERLAP = [
    pytest.param(
        "2027-03-21T02:30",
        "Europe/Berlin",
        [
            (date(2027, 3, 21), _utc(2027, 3, 21, 1, 30), "2027-03-21T02:30"),
            # 02:30 does not exist on 2027-03-28 in Berlin: the pre-gap offset (+01:00) maps it
            # to 01:30Z, whose round-trip wall time is 03:30 CEST (A1, not "the first instant
            # after the gap").
            (date(2027, 3, 28), _utc(2027, 3, 28, 1, 30), "2027-03-28T03:30"),
            (date(2027, 4, 4), _utc(2027, 4, 4, 0, 30), "2027-04-04T02:30"),
        ],
        id="berlin-gap",
    ),
    pytest.param(
        "2026-10-25T01:30",
        "America/New_York",
        [
            (date(2026, 10, 25), _utc(2026, 10, 25, 5, 30), "2026-10-25T01:30"),
            # 01:30 happens twice on 2026-11-01 in New York: the first one (EDT) wins.
            (date(2026, 11, 1), _utc(2026, 11, 1, 5, 30), "2026-11-01T01:30"),
            (date(2026, 11, 8), _utc(2026, 11, 8, 6, 30), "2026-11-08T01:30"),
        ],
        id="new-york-overlap",
    ),
]


@pytest.mark.parametrize(("start_local", "tz", "expected"), GAP_AND_OVERLAP)
def test_gap_and_overlap(
    start_local: str, tz: str, expected: list[tuple[date, datetime, str]]
) -> None:
    rule = _rule(start_local, tz)
    got = expand(
        rule,
        [],
        start=expected[0][1] - timedelta(hours=1),
        end=expected[-1][1] + timedelta(minutes=1),
    )
    assert [(o.occurrence_date, o.start, format_local(o.start_local)) for o in got] == expected


def test_to_utc_and_wall_round_trip_the_probe() -> None:
    assert to_utc(parse_local("2026-03-29T02:30"), "Europe/Berlin") == _utc(2026, 3, 29, 1, 30)
    assert to_utc(parse_local("2026-03-08T02:30"), "America/New_York") == _utc(2026, 3, 8, 7, 30)
    assert to_utc(parse_local("2026-10-25T02:30"), "Europe/Berlin") == _utc(2026, 10, 25, 0, 30)
    assert to_utc(parse_local("2026-10-04T02:30"), "Australia/Sydney") == _utc(2026, 10, 3, 16, 30)
    assert to_utc(parse_local("2026-04-05T02:30"), "Australia/Sydney") == _utc(2026, 4, 4, 15, 30)
    assert wall(_utc(2026, 3, 29, 1, 30), "Europe/Berlin") == parse_local("2026-03-29T03:30")
    assert wall(_utc(2026, 11, 12, 17), "Europe/Moscow").tzinfo is None


# --- Series bounds and the window ----------------------------------------------------------------


def test_until_date_is_inclusive() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", until=date(2026, 12, 3))
    got = expand(rule, [], start=_utc(2026, 11, 1), end=_utc(2027, 1, 31))
    assert [o.occurrence_date for o in got] == [
        date(2026, 11, 12),
        date(2026, 11, 19),
        date(2026, 11, 26),
        date(2026, 12, 3),
    ]


def test_until_date_off_the_rhythm_stops_before_it() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", "biweekly", until=date(2026, 12, 3))
    got = expand(rule, [], start=_utc(2026, 11, 1), end=_utc(2027, 1, 31))
    assert [o.occurrence_date for o in got] == [date(2026, 11, 12), date(2026, 11, 26)]


def test_once_yields_one() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", "once")
    got = expand(rule, [], start=_utc(2026, 1, 1), end=_utc(2026, 12, 31))
    assert _starts(got) == [(date(2026, 11, 12), _utc(2026, 11, 12, 17))]


def test_nothing_before_the_series_start() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow")
    assert expand(rule, [], start=_utc(2026, 10, 1), end=_utc(2026, 11, 12, 16)) == []


def test_window_mid_series_yields_only_its_dates() -> None:
    rule = _rule("2026-01-01T20:00", "Europe/Moscow")
    got = expand(rule, [], start=_utc(2027, 6, 1), end=_utc(2027, 7, 1))
    # 2027-07-01 20:00 MSK starts after the window's end.
    assert [o.occurrence_date for o in got] == [
        date(2027, 6, 3),
        date(2027, 6, 10),
        date(2027, 6, 17),
        date(2027, 6, 24),
    ]


def test_original_dates_jumps_to_the_window() -> None:
    """A series that began in year 1 must not be walked week by week (T-07-12): the generator
    lands on the window with one division, so it runs a handful of lines, not half a million."""
    rule = _rule("0001-01-01T20:00", "Europe/Moscow")
    code = original_dates.__code__
    lines = 0

    def tracer(frame, event, arg):  # type: ignore[no-untyped-def]
        nonlocal lines
        if frame.f_code is code:
            if event == "line":
                lines += 1
            return tracer
        return None

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        got = list(original_dates(rule, date(2027, 6, 1), date(2027, 6, 30)))
    finally:
        sys.settrace(previous)
    assert got == [date(2027, 6, d) for d in (7, 14, 21, 28)]
    assert lines < 100


def test_is_original_date() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", "biweekly", until=date(2026, 12, 24))
    assert is_original_date(rule, date(2026, 11, 12))
    assert is_original_date(rule, date(2026, 11, 26))
    assert is_original_date(rule, date(2026, 12, 24))
    assert not is_original_date(rule, date(2026, 11, 19))
    assert not is_original_date(rule, date(2026, 10, 29))
    assert not is_original_date(rule, date(2027, 1, 7))
    once = _rule("2026-11-12T20:00", "Europe/Moscow", "once")
    assert is_original_date(once, date(2026, 11, 12))
    assert not is_original_date(once, date(2026, 11, 19))


# --- Exceptions ----------------------------------------------------------------------------------

BERLIN = _rule("2026-10-15T20:00", "Europe/Berlin")
BERLIN_WINDOW = {"start": _utc(2026, 10, 14), "end": _utc(2026, 11, 1)}


def test_skip_removes_the_occurrence() -> None:
    skip = ExceptionRule(date(2026, 10, 22), "skip", None, None)
    got = expand(BERLIN, [skip], **BERLIN_WINDOW)
    assert [o.occurrence_date for o in got] == [date(2026, 10, 15), date(2026, 10, 29)]


def test_skip_is_kept_with_include_skipped() -> None:
    skip = ExceptionRule(date(2026, 10, 22), "skip", None, None)
    got = expand(BERLIN, [skip], include_skipped=True, **BERLIN_WINDOW)
    assert [(o.occurrence_date, o.status) for o in got] == [
        (date(2026, 10, 15), "scheduled"),
        (date(2026, 10, 22), "skipped"),
        (date(2026, 10, 29), "scheduled"),
    ]
    assert got[1].start == _utc(2026, 10, 22, 18)


def test_move_across_the_dst_change() -> None:
    move = ExceptionRule(date(2026, 10, 22), "move", parse_local("2026-10-26T20:00"), None)
    got = expand(BERLIN, [move], **BERLIN_WINDOW)
    assert [o.occurrence_date for o in got] == [
        date(2026, 10, 15),
        date(2026, 10, 22),
        date(2026, 10, 29),
    ]
    moved = got[1]
    assert moved.status == "moved"
    # 2026-10-26 is after the change back to CET: 20:00 Berlin is 19:00Z.
    assert moved.start == _utc(2026, 10, 26, 19)
    assert moved.end == _utc(2026, 10, 26, 20)
    assert format_local(moved.start_local) == "2026-10-26T20:00"
    assert moved.original_start == _utc(2026, 10, 22, 18)


def test_move_with_its_own_duration_and_sort_order() -> None:
    # Moved after the next occurrence: the list is sorted by start, the key stays the original date.
    move = ExceptionRule(date(2026, 10, 22), "move", parse_local("2026-10-30T09:00"), 30)
    got = expand(BERLIN, [move], **BERLIN_WINDOW)
    assert [o.occurrence_date for o in got] == [
        date(2026, 10, 15),
        date(2026, 10, 29),
        date(2026, 10, 22),
    ]
    assert got[2].start == _utc(2026, 10, 30, 8)
    assert got[2].end == _utc(2026, 10, 30, 8, 30)


def test_move_into_the_window_from_outside_is_found() -> None:
    move = ExceptionRule(date(2026, 10, 22), "move", parse_local("2026-11-03T20:00"), None)
    got = expand(BERLIN, [move], start=_utc(2026, 11, 2), end=_utc(2026, 11, 4))
    assert [(o.occurrence_date, o.start, o.status) for o in got] == [
        (date(2026, 10, 22), _utc(2026, 11, 3, 19), "moved")
    ]


def test_move_out_of_the_window_is_gone() -> None:
    move = ExceptionRule(date(2026, 10, 22), "move", parse_local("2026-11-03T20:00"), None)
    got = expand(BERLIN, [move], start=_utc(2026, 10, 21), end=_utc(2026, 10, 24))
    assert got == []


def test_a_skipped_move_sits_at_the_moved_time() -> None:
    """R3 WR-01: a skip of a moved occurrence keeps the move's start and duration, so the skipped
    occurrence is at the moved time (found from outside the window too), not the original."""
    skip = ExceptionRule(date(2026, 10, 22), "skip", parse_local("2026-11-03T20:00"), 30)
    got = expand(BERLIN, [skip], start=_utc(2026, 11, 2), end=_utc(2026, 11, 4))
    assert got == []
    got = expand(
        BERLIN, [skip], include_skipped=True, start=_utc(2026, 11, 2), end=_utc(2026, 11, 4)
    )
    assert [(o.occurrence_date, o.status, o.start, o.end) for o in got] == [
        (date(2026, 10, 22), "skipped", _utc(2026, 11, 3, 19), _utc(2026, 11, 3, 19, 30))
    ]
    occ = occurrence_on(BERLIN, [skip], date(2026, 10, 22))
    assert occ is not None
    assert (occ.status, occ.start, occ.original_start) == (
        "skipped",
        _utc(2026, 11, 3, 19),
        _utc(2026, 10, 22, 18),
    )


def test_exception_for_a_date_that_is_not_an_occurrence_is_inactive() -> None:
    stale = [
        ExceptionRule(date(2026, 10, 23), "skip", None, None),
        ExceptionRule(date(2026, 10, 24), "move", parse_local("2026-10-27T20:00"), None),
    ]
    got = expand(BERLIN, stale, **BERLIN_WINDOW)
    assert [o.status for o in got] == ["scheduled"] * 3


def test_exception_rule_validates_its_shape() -> None:
    with pytest.raises(ValueError):
        ExceptionRule(date(2026, 10, 22), "move", None, None)
    with pytest.raises(ValueError):
        ExceptionRule(date(2026, 10, 22), "drop", None, None)


# --- Window edges (overlap rule: end > window start and start < window end) ----------------------


@pytest.mark.parametrize(
    ("window_start", "window_end", "inside"),
    [
        pytest.param(_utc(2026, 10, 15, 19), _utc(2026, 10, 16), False, id="ends-at-window-start"),
        pytest.param(
            _utc(2026, 10, 15, 17), _utc(2026, 10, 15, 18), False, id="starts-at-window-end"
        ),
        pytest.param(_utc(2026, 10, 15, 18, 30), _utc(2026, 10, 16), True, id="in-progress"),
        pytest.param(
            _utc(2026, 10, 15, 18), _utc(2026, 10, 15, 18, 1), True, id="starts-at-window-start"
        ),
    ],
)
def test_window_edges(window_start: datetime, window_end: datetime, inside: bool) -> None:
    once = _rule("2026-10-15T20:00", "Europe/Berlin", "once")
    got = expand(once, [], start=window_start, end=window_end)
    assert bool(got) is inside


# --- Caps (D-15, T-07-12) ------------------------------------------------------------------------


def test_empty_window_is_invalid_range() -> None:
    for end in (_utc(2026, 10, 14), _utc(2026, 10, 13)):
        with pytest.raises(UnprocessableError) as caught:
            expand(BERLIN, [], start=_utc(2026, 10, 14), end=end)
        assert caught.value.code == "invalid_range"
        assert caught.value.status_code == 422


def test_window_over_366_days_is_invalid_range() -> None:
    start = _utc(2026, 1, 1)
    assert expand(BERLIN, [], start=start, end=start + timedelta(days=366))
    with pytest.raises(UnprocessableError) as caught:
        expand(BERLIN, [], start=start, end=start + timedelta(days=367))
    assert caught.value.code == "invalid_range"


def test_naive_window_is_invalid_range() -> None:
    with pytest.raises(UnprocessableError) as caught:
        expand(BERLIN, [], start=datetime(2026, 10, 14), end=datetime(2026, 10, 20))
    assert caught.value.code == "invalid_range"


def test_more_than_500_occurrences_is_invalid_range() -> None:
    # 501 occurrences of a weekly series that began in 2010, each moved into one day.
    rule = _rule("2010-01-07T20:00", "Europe/Moscow", until=date(2020, 12, 31))
    base = datetime(2026, 11, 12, 0, 0)
    moves = [
        ExceptionRule(
            date(2010, 1, 7) + timedelta(days=7 * i),
            "move",
            base + timedelta(minutes=2 * i),
            1,
        )
        for i in range(recurrence.MAX_OCCURRENCES + 1)
    ]
    window = {"start": _utc(2026, 11, 11), "end": _utc(2026, 11, 13)}
    assert len(expand(rule, moves[:-1], **window)) == recurrence.MAX_OCCURRENCES
    with pytest.raises(UnprocessableError) as caught:
        expand(rule, moves, **window)
    assert caught.value.code == "invalid_range"


# --- Parsing -------------------------------------------------------------------------------------


def test_parse_local_accepts_the_strict_form() -> None:
    assert parse_local("2026-11-12T20:00") == datetime(2026, 11, 12, 20, 0)
    assert format_local(datetime(2026, 11, 12, 20, 0)) == "2026-11-12T20:00"


@pytest.mark.parametrize(
    "value",
    [
        "2026-11-12 20:00",
        "2026-11-12T20:00:00",
        "2026-13-01T20:00",
        "2026-11-31T20:00",
        "2026-11-12T24:00",
        "2026-11-12T20:00\n",
        "2026-11-12T20:00Z",
        "\uff12\uff10\uff12\uff16-11-12T20:00",  # full-width digits
        "",
        None,
        20261112,
    ],
)
def test_parse_local_refuses_everything_else(value: object) -> None:
    with pytest.raises(ValueError):
        parse_local(value)  # type: ignore[arg-type]


# --- Single occurrence and the next ones ---------------------------------------------------------


def test_occurrence_on() -> None:
    skip = ExceptionRule(date(2026, 10, 22), "skip", None, None)
    move = ExceptionRule(date(2026, 10, 29), "move", parse_local("2026-10-30T20:00"), None)
    assert occurrence_on(BERLIN, [skip, move], date(2026, 10, 15)) == Occurrence(
        occurrence_date=date(2026, 10, 15),
        start=_utc(2026, 10, 15, 18),
        end=_utc(2026, 10, 15, 19),
        start_local=parse_local("2026-10-15T20:00"),
        status="scheduled",
        original_start=_utc(2026, 10, 15, 18),
    )
    skipped = occurrence_on(BERLIN, [skip, move], date(2026, 10, 22))
    assert skipped is not None and skipped.status == "skipped"
    moved = occurrence_on(BERLIN, [skip, move], date(2026, 10, 29))
    assert moved is not None and moved.status == "moved" and moved.start == _utc(2026, 10, 30, 19)
    assert occurrence_on(BERLIN, [], date(2026, 10, 16)) is None
    assert occurrence_on(BERLIN, [], date(2026, 10, 8)) is None


def test_next_occurrences() -> None:
    skip = ExceptionRule(date(2026, 10, 22), "skip", None, None)
    got = next_occurrences(BERLIN, [skip], after=_utc(2026, 10, 15, 18, 30), count=3)
    # The 10-15 one is still on (it ends at 19:00Z), 10-22 is skipped.
    assert [o.occurrence_date for o in got] == [
        date(2026, 10, 15),
        date(2026, 10, 29),
        date(2026, 11, 5),
    ]
    assert next_occurrences(BERLIN, [], after=_utc(2026, 10, 15, 19), count=1)[
        0
    ].occurrence_date == (date(2026, 10, 22))


def test_next_occurrences_of_a_far_future_once_and_of_an_ended_series() -> None:
    once = _rule("2029-05-03T20:00", "Europe/Moscow", "once")
    got = next_occurrences(once, [], after=_utc(2026, 11, 9), count=3)
    assert _starts(got) == [(date(2029, 5, 3), _utc(2029, 5, 3, 17))]
    ended = _rule("2026-01-01T20:00", "Europe/Moscow", until=date(2026, 2, 1))
    assert next_occurrences(ended, [], after=_utc(2026, 11, 9), count=3) == []
    assert next_occurrences(BERLIN, [], after=_utc(2026, 11, 9), count=0) == []


def test_next_occurrences_finds_a_move_past_the_series_end() -> None:
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", until=date(2026, 11, 19))
    move = ExceptionRule(date(2026, 11, 19), "move", parse_local("2028-01-05T20:00"), None)
    got = next_occurrences(rule, [move], after=_utc(2026, 11, 13), count=5)
    assert [(o.occurrence_date, o.start) for o in got] == [
        (date(2026, 11, 19), _utc(2028, 1, 5, 17))
    ]


# R1 WR-02: no window the expansion is asked for overflows `datetime`.


def test_a_window_too_close_to_the_end_of_time_is_invalid_range():
    rule = SeriesRule(
        start_local=datetime(9999, 1, 1, 20, 0),
        tz="Europe/Moscow",
        duration_min=60,
        recurrence="weekly",
    )
    end = datetime(9999, 12, 31, tzinfo=UTC)
    with pytest.raises(UnprocessableError) as caught:
        expand(rule, [], start=end - timedelta(days=30), end=end)
    assert caught.value.code == "invalid_range"
    early = datetime(1, 1, 2, tzinfo=UTC)
    with pytest.raises(UnprocessableError):
        expand(rule, [], start=early, end=early + timedelta(days=1))


def test_next_occurrences_of_a_series_at_the_end_of_time_never_overflow():
    rule = SeriesRule(
        start_local=datetime(9999, 1, 1, 20, 0),
        tz="Europe/Moscow",
        duration_min=60,
        recurrence="weekly",
    )
    after = datetime(9998, 12, 1, tzinfo=UTC)
    assert next_occurrences(rule, [], after=after, count=10) == []


# R2 IN-06: the first occurrence not started yet, however many are in progress.


def _stacked(count: int) -> list[ExceptionRule]:
    """`count` weekly Thursdays from 12 Nov moved onto Tue 1 Dec, 30 minutes apart from 10:00
    Moscow, each 8 hours long: all of them in progress at 12:00Z that day."""
    return [
        ExceptionRule(
            occurrence_date=date(2026, 11, 12) + timedelta(weeks=i),
            action="move",
            start_local=datetime(2026, 12, 1, 10, 0) + timedelta(minutes=30 * i),
        )
        for i in range(count)
    ]


def test_first_starting_after_skips_every_occurrence_in_progress():
    rule = _rule("2026-11-12T20:00", "Europe/Moscow", duration_min=480)
    now = _utc(2026, 12, 1, 12, 0)
    for stacked in (0, 1, 4, 5, 8):
        exceptions = _stacked(stacked)
        found = first_starting_after(rule, exceptions, after=now)
        # The first Thursday not moved away, at its own 20:00 Moscow time.
        first_kept = date(2026, 11, 12) + timedelta(weeks=stacked)
        while first_kept < date(2026, 12, 3):
            first_kept += timedelta(weeks=1)
        assert found is not None and found.occurrence_date == first_kept, stacked
        assert found.start == to_utc(datetime.combine(first_kept, datetime.min.time()), "UTC") + (
            timedelta(hours=17)
        )


def test_first_starting_after_jumps_to_a_far_series_and_stops_at_its_end():
    later = _rule("2029-03-01T09:00", "Europe/Moscow", "once")
    found = first_starting_after(later, [], after=_utc(2026, 11, 9))
    assert found is not None and found.occurrence_date == date(2029, 3, 1)
    over = _rule("2026-11-12T20:00", "Europe/Moscow", until=date(2026, 11, 19))
    assert first_starting_after(over, [], after=_utc(2026, 11, 20)) is None
    skipped = [ExceptionRule(occurrence_date=date(2026, 11, 19), action="skip")]
    assert first_starting_after(over, skipped, after=_utc(2026, 11, 13)) is None
    end_of_time = SeriesRule(
        start_local=datetime(9999, 1, 1, 20, 0),
        tz="Europe/Moscow",
        duration_min=60,
        recurrence="weekly",
    )
    assert first_starting_after(end_of_time, [], after=_utc(9998, 12, 1)) is None
