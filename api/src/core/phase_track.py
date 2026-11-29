"""Phase dates and the on-track rule (ADR 0031). Pure: no database, no settings, no clock.

A phase may carry a planned window: `start_date` and `due_date`, both inclusive calendar days,
set together or not at all. `parse_date` and `check_window` are the one validation REST and the
roadmap importer share; `phase_track` and `overall_track` are the one place the on-track signal
is computed, so the web page, MCP and any script agree. `roadmap_service` loads the rows and
passes today's `TEAM_TZ` day.

The rule, for one phase:

- status DONE                         -> `done`, whatever the dates say;
- no window                           -> `no_dates`;
- today after `due_date`              -> `overdue` (the phase is not DONE);
- today before `start_date`           -> `upcoming`;
- inside the window                   -> `behind` when the done share of its tickets is below the
  expected share by more than `TOLERANCE`, else `on_track`. A phase without tickets has nothing
  to measure and is `on_track` until its due date passes.

The expected share is linear over the phase's own working days (Monday to Friday inside the
window): the working days that ended before today, over all of them. So the first day expects
nothing, a weekend adds nothing, and a day after the window expects everything. There is no
holiday calendar: a break is expressed by not planning a phase across it (end one phase before
the break and start the next after it), which keeps the rule free of configuration.

`expected_done` is that share of the phase's tickets, rounded down; the overall line sums it over
every dated numbered phase and compares it with the tickets done there.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

# The same span as meetings (`meeting_service.MAX_DATE`): a typo like 0206-11-09 is refused.
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)
# The longest window: a mistyped year is caught, and the working-day walk stays tiny.
MAX_WINDOW_DAYS = 731
# Done share may trail the expected share by this much before a phase is `behind`.
TOLERANCE = 0.10

STATES = ("no_dates", "upcoming", "on_track", "behind", "overdue", "done")

_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class PhaseDateError(ValueError):
    """A date or a window the rule refuses; `field` names the phase field, the text is for
    people."""

    def __init__(self, field: str, detail: str) -> None:
        super().__init__(detail)
        self.field = field
        self.detail = detail


def parse_date(value: object, field: str) -> date | None:
    """`None` stays `None`; anything else must be the text `YYYY-MM-DD` of a real day between
    2000 and 2100 (a `date` passes through). A number, a datetime text or `2026-13-01` is
    refused."""
    if value is None:
        return None
    if isinstance(value, date) and type(value) is date:
        day = value
    elif isinstance(value, str) and _ISO_DATE.fullmatch(value):
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise PhaseDateError(field, f"{field} is a date like 2026-11-09.") from None
    else:
        raise PhaseDateError(field, f"{field} is a date like 2026-11-09.")
    if not MIN_DATE <= day <= MAX_DATE:
        raise PhaseDateError(field, f"{field} is between 2000 and 2100.")
    return day


def check_window(start: date | None, due: date | None, *, field: str = "due_date") -> None:
    """Both dates or neither, `start <= due`, at most `MAX_WINDOW_DAYS` long. `field` is the
    field a refusal names (the one the caller changed)."""
    if start is None and due is None:
        return
    if start is None or due is None:
        raise PhaseDateError(field, "Set both the start date and the due date, or neither.")
    if start > due:
        raise PhaseDateError(field, "The due date can't be before the start date.")
    if (due - start).days > MAX_WINDOW_DAYS:
        raise PhaseDateError(field, "A phase lasts at most two years.")


def working_days(start: date, end: date) -> int:
    """Mondays to Fridays from `start` to `end`, both inclusive; 0 when `end` is before
    `start`."""
    days = (end - start).days + 1
    if days <= 0:
        return 0
    weeks, rest = divmod(days, 7)
    first = start.weekday()
    return weeks * 5 + sum(1 for i in range(rest) if (first + i) % 7 < 5)


def expected_share(start: date, due: date, today: date) -> float:
    """The share of the window's working days that ended before `today`: 0 on or before the
    first day, 1 after the due date. A window with no working day (a weekend) expects nothing
    until it is over."""
    if today > due:
        return 1.0
    if today <= start:
        return 0.0
    planned = working_days(start, due)
    if planned == 0:
        return 0.0
    return working_days(start, today - timedelta(days=1)) / planned


@dataclass(frozen=True)
class PhaseTrack:
    state: str
    # Floor of the expected share in percent, and that share of the phase's tickets (rounded
    # down); both null without a window.
    expected_pct: int | None
    expected_done: int | None
    # Calendar days from today to the due date: 0 on the due date, negative once it passed; null
    # without a window.
    days_left: int | None


def _floor(value: float) -> int:
    # 0.1 * 3 style noise must never drop a whole ticket or percent.
    return int(value + 1e-9)


def phase_track(
    *,
    status: str,
    start: date | None,
    due: date | None,
    done: int,
    total: int,
    today: date,
) -> PhaseTrack:
    """One phase's signal. `done` and `total` are its ticket progress (WONTFIX in neither)."""
    if start is None or due is None:
        return PhaseTrack("done" if status == "DONE" else "no_dates", None, None, None)
    share = expected_share(start, due, today)
    expected_pct = _floor(share * 100)
    expected_done = _floor(share * total)
    days_left = (due - today).days
    if status == "DONE":
        state = "done"
    elif today > due:
        state = "overdue"
    elif today < start:
        state = "upcoming"
    elif total > 0 and done / total < share - TOLERANCE - 1e-9:
        state = "behind"
    else:
        state = "on_track"
    return PhaseTrack(state, expected_pct, expected_done, days_left)


@dataclass(frozen=True)
class TrackInput:
    """What `overall_track` needs of one numbered phase."""

    status: str
    start: date | None
    due: date | None
    done: int
    total: int


@dataclass(frozen=True)
class OverallTrack:
    state: str
    today: date
    # The earliest start and the latest due date of the dated phases; null when none has dates.
    start_date: date | None
    due_date: date | None
    # Tickets of the dated phases: done, planned to be done by today, and all of them.
    done: int
    expected_done: int
    total: int
    # Phases by state, every state present (0 when none).
    phases: dict[str, int]


def overall_track(phases: Iterable[TrackInput], *, today: date) -> OverallTrack:
    """The whole roadmap's signal over its numbered phases: `no_dates` when none has a window,
    `done` when every dated phase is DONE, `overdue` when any phase is, `behind` when the tickets
    done in the dated phases trail the plan by more than `TOLERANCE` of them all, else
    `on_track`. Undated phases only count in `phases`."""
    counts = dict.fromkeys(STATES, 0)
    done = total = 0
    expected = 0.0
    expected_done = 0
    starts: list[date] = []
    dues: list[date] = []
    dated_open = 0
    for p in phases:
        track = phase_track(
            status=p.status, start=p.start, due=p.due, done=p.done, total=p.total, today=today
        )
        counts[track.state] += 1
        if p.start is None or p.due is None:
            continue
        starts.append(p.start)
        dues.append(p.due)
        dated_open += track.state != "done"
        done += p.done
        total += p.total
        expected += expected_share(p.start, p.due, today) * p.total
        expected_done += track.expected_done or 0
    if not starts:
        state = "no_dates"
    elif dated_open == 0:
        state = "done"
    elif counts["overdue"]:
        state = "overdue"
    elif total > 0 and done < expected - TOLERANCE * total - 1e-9:
        state = "behind"
    else:
        state = "on_track"
    return OverallTrack(
        state=state,
        today=today,
        start_date=min(starts) if starts else None,
        due_date=max(dues) if dues else None,
        done=done,
        expected_done=expected_done,
        total=total,
        phases=counts,
    )
