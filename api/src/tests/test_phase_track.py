"""The on-track rule (ADR 0031): `core/phase_track.py`, pure. Dates are real ones from the
project plan: week 1 starts on Monday 2026-11-09."""

from __future__ import annotations

from datetime import date

import pytest

from src.core.phase_track import (
    MAX_WINDOW_DAYS,
    STATES,
    TOLERANCE,
    PhaseDateError,
    TrackInput,
    check_window,
    expected_share,
    overall_track,
    parse_date,
    phase_track,
    working_days,
)

MON = date(2026, 11, 9)  # week 1, Monday
FRI2 = date(2026, 11, 20)  # week 2, Friday: a ten-working-day window with MON


def _track(today: date, *, done=0, total=10, status="IN_PROGRESS", start=MON, due=FRI2):
    return phase_track(status=status, start=start, due=due, done=done, total=total, today=today)


# ── Dates ────────────────────────────────────────────────────────────────────


def test_parse_date_accepts_only_a_real_iso_day():
    assert parse_date(None, "start_date") is None
    assert parse_date("2026-11-09", "start_date") == MON
    assert parse_date(MON, "start_date") == MON


@pytest.mark.parametrize(
    "value",
    [
        "",
        "2026-11-9",
        "09.11.2026",
        "2026-13-01",
        "2026-02-30",
        "2026-11-09T00:00:00",
        " 2026-11-09",
        "2026-11-09\n",
        20261109,
        True,
        ["2026-11-09"],
        "1999-12-31",
        "2101-01-01",
    ],
)
def test_parse_date_refuses_anything_else(value):
    with pytest.raises(PhaseDateError) as e:
        parse_date(value, "due_date")
    assert e.value.field == "due_date"


def test_check_window_needs_both_dates_in_order():
    check_window(None, None)
    check_window(MON, MON)  # a one-day phase
    check_window(MON, FRI2)
    for start, due in ((MON, None), (None, FRI2), (FRI2, MON)):
        with pytest.raises(PhaseDateError) as e:
            check_window(start, due, field="start_date")
        assert e.value.field == "start_date"
    with pytest.raises(PhaseDateError):
        check_window(MON, date.fromordinal(MON.toordinal() + MAX_WINDOW_DAYS + 1))


def test_working_days_are_monday_to_friday_inclusive():
    assert working_days(MON, MON) == 1
    assert working_days(MON, date(2026, 11, 13)) == 5
    assert working_days(MON, date(2026, 11, 15)) == 5  # the weekend adds nothing
    assert working_days(MON, FRI2) == 10
    assert working_days(date(2026, 11, 14), date(2026, 11, 15)) == 0  # Sat-Sun
    assert working_days(date(2026, 11, 13), MON) == 0  # end before start
    # The whole plan: 2026-11-09 .. 2027-02-12 is 14 weeks of five days.
    assert working_days(MON, date(2027, 2, 12)) == 70


def test_expected_share_counts_the_working_days_that_ended_before_today():
    assert expected_share(MON, FRI2, date(2026, 11, 2)) == 0.0  # before the window
    assert expected_share(MON, FRI2, MON) == 0.0  # the first day expects nothing yet
    assert expected_share(MON, FRI2, date(2026, 11, 10)) == 0.1
    assert expected_share(MON, FRI2, date(2026, 11, 14)) == 0.5  # Saturday
    assert expected_share(MON, FRI2, date(2026, 11, 16)) == 0.5  # Monday: the weekend added none
    assert expected_share(MON, FRI2, FRI2) == 0.9  # the due day is still a working day
    assert expected_share(MON, FRI2, date(2026, 11, 21)) == 1.0
    # A weekend-only window expects nothing until it is over.
    sat, sun = date(2026, 11, 14), date(2026, 11, 15)
    assert expected_share(sat, sun, sun) == 0.0
    assert expected_share(sat, sun, date(2026, 11, 16)) == 1.0


# ── One phase ────────────────────────────────────────────────────────────────


def test_a_phase_without_dates_has_no_signal():
    t = phase_track(status="IN_PROGRESS", start=None, due=None, done=3, total=5, today=MON)
    assert (t.state, t.expected_pct, t.expected_done, t.days_left) == ("no_dates", None, None, None)
    # A closed phase is closed, dates or not.
    t = phase_track(status="DONE", start=None, due=None, done=5, total=5, today=MON)
    assert t.state == "done"


def test_a_phase_that_has_not_started_is_upcoming():
    t = _track(date(2026, 11, 6))
    assert (t.state, t.expected_pct, t.expected_done, t.days_left) == ("upcoming", 0, 0, 14)
    # Work done early does not change that: the plan has not started.
    assert _track(date(2026, 11, 6), done=4).state == "upcoming"


def test_inside_the_window_the_done_share_is_compared_with_the_plan():
    wed2 = date(2026, 11, 18)  # 7 of 10 working days ended: 70 % expected
    t = _track(wed2, done=7)
    assert (t.state, t.expected_pct, t.expected_done, t.days_left) == ("on_track", 70, 7, 2)
    assert _track(wed2, done=6).state == "on_track"  # exactly the tolerance behind
    assert _track(wed2, done=5).state == "behind"
    assert _track(wed2, done=10).state == "on_track"  # ahead is on track
    # The first day expects nothing, so nothing done is on track.
    assert _track(MON).state == "on_track"
    # The tolerance is a share of the phase, so small phases are judged in whole tickets.
    assert TOLERANCE == 0.10
    assert _track(wed2, done=1, total=2).state == "behind"  # 50 % of 70 %
    assert _track(wed2, done=2, total=3).state == "on_track"  # 66.7 % of 70 %


def test_a_phase_without_tickets_is_on_track_until_it_is_overdue():
    t = _track(date(2026, 11, 18), total=0)
    assert (t.state, t.expected_pct, t.expected_done) == ("on_track", 70, 0)
    assert _track(date(2026, 11, 21), total=0).state == "overdue"


def test_past_the_due_date_an_open_phase_is_overdue():
    assert _track(FRI2, done=0).state == "behind"  # the due day itself is still inside
    t = _track(date(2026, 11, 23), done=9)
    assert (t.state, t.expected_pct, t.expected_done, t.days_left) == ("overdue", 100, 10, -3)
    # Every ticket done but the phase not closed: still overdue, the lead has to close it.
    assert _track(date(2026, 11, 23), done=10, status="TODO").state == "overdue"


def test_a_closed_phase_is_done_whenever_it_closed():
    for today in (date(2026, 11, 6), date(2026, 11, 18), date(2026, 12, 25)):
        assert _track(today, done=4, status="DONE").state == "done"
    t = _track(date(2026, 11, 23), done=10, status="DONE")
    assert (t.expected_pct, t.expected_done, t.days_left) == (100, 10, -3)


def test_expected_done_rounds_down_and_never_loses_a_ticket_to_float_noise():
    # 3 of 10 days ended, 10 tickets: 0.3 * 10 is 3, not 2.9999.
    assert _track(date(2026, 11, 12), total=10).expected_done == 3
    assert _track(date(2026, 11, 12), total=7).expected_done == 2  # 2.1
    assert _track(date(2026, 11, 12)).expected_pct == 30


# ── The whole roadmap ────────────────────────────────────────────────────────


def _in(status, start, due, done, total):
    return TrackInput(status=status, start=start, due=due, done=done, total=total)


def test_overall_without_any_dates():
    o = overall_track([_in("TODO", None, None, 1, 4), _in("DONE", None, None, 2, 2)], today=MON)
    assert o.state == "no_dates"
    assert (o.start_date, o.due_date, o.done, o.expected_done, o.total) == (None, None, 0, 0, 0)
    assert o.phases == {**dict.fromkeys(STATES, 0), "no_dates": 1, "done": 1}
    assert overall_track([], today=MON).state == "no_dates"


def test_overall_sums_the_dated_phases():
    today = date(2026, 11, 18)
    w3_4 = (date(2026, 11, 23), date(2026, 12, 4))
    o = overall_track(
        [
            _in("IN_PROGRESS", MON, FRI2, 7, 10),  # on track, 7 expected
            _in("TODO", *w3_4, 0, 6),  # upcoming, 0 expected
            _in("TODO", None, None, 0, 9),  # undated: counted as a phase, not as tickets
        ],
        today=today,
    )
    assert o.state == "on_track"
    assert (o.today, o.start_date, o.due_date) == (today, MON, date(2026, 12, 4))
    assert (o.done, o.expected_done, o.total) == (7, 7, 16)
    assert o.phases == {**dict.fromkeys(STATES, 0), "on_track": 1, "upcoming": 1, "no_dates": 1}


def test_overall_is_behind_when_the_tickets_trail_the_plan():
    today = date(2026, 11, 18)
    # 20 tickets, 14 expected, tolerance 2: 12 done is on track, 11 is behind.
    assert overall_track([_in("IN_PROGRESS", MON, FRI2, 12, 20)], today=today).state == "on_track"
    o = overall_track([_in("IN_PROGRESS", MON, FRI2, 11, 20)], today=today)
    assert (o.state, o.done, o.expected_done) == ("behind", 11, 14)
    # One phase behind, another far ahead: the roadmap as a whole is on track, and the phase
    # count still names the one that is behind.
    o = overall_track(
        [
            _in("IN_PROGRESS", MON, FRI2, 2, 10),
            _in("IN_PROGRESS", MON, date(2026, 12, 4), 20, 20),
        ],
        today=today,
    )
    assert o.state == "on_track"
    assert o.phases["behind"] == 1


def test_overall_is_overdue_when_any_phase_is():
    today = date(2026, 11, 25)
    o = overall_track(
        [
            _in("IN_PROGRESS", MON, FRI2, 9, 10),
            _in("IN_PROGRESS", date(2026, 11, 23), date(2026, 12, 4), 6, 6),
        ],
        today=today,
    )
    assert o.state == "overdue"
    assert o.phases["overdue"] == 1


def test_overall_is_done_when_every_dated_phase_is_closed():
    o = overall_track(
        [_in("DONE", MON, FRI2, 10, 10), _in("TODO", None, None, 0, 3)],
        today=date(2026, 11, 25),
    )
    assert o.state == "done"
    assert (o.done, o.expected_done, o.total) == (10, 10, 10)
