"""Meeting times in words on the server (Phase 7, PROF-TZ-02; D-07, U3, U5, U6, A21): the server
copy of the UI's time display rule (`ui/src/entities/Meeting/lib/formatMeetingTime.ts`,
`ui/src/shared/lib/timeZone.ts` `zoneLabel`), used by Telegram DMs, bell wording and MCP, so a
DM, a tool answer and the page say a time the same way. English, like every DM (A21). Stdlib
only, no I/O.

Dates read `Thu 12 Nov` (U6), plus ` 2027` when the year differs from the reader's current year
in the reader's zone; times are 24-hour `HH:MM`. Weekday and month names are fixed English
tuples, never locale formatting, so the process locale can never change a word.

The zone label (U3), first match wins:
1. `ZONE_ABBREVIATIONS`, the names `Intl` never produces in `en-US` (`Europe/Moscow` → `MSK`;
   every browser renders Moscow as `GMT+3`).
2. The tzdata abbreviation at that instant when it is one of the letter names the `en-US`
   `Intl` gives (`_LETTER_NAMES`: `EST` / `EDT`, `PST`, `AST`, `UTC` …), so `Europe/Berlin`
   reads `Berlin` on both sides (Python alone would say `CET`). tzdata and ICU disagree on a few
   zones: `_INTL_NUMERIC` are zones whose tzdata letters `Intl` shows as a `GMT±h` offset
   (Asia/Manila is `PST` in tzdata), and the Aleutians are `HAST` / `HADT` in `Intl` but
   `HST` / `HDT` in tzdata. `test_meeting_time.py` checks the rule against a probe of every
   accepted zone, so a tzdata or ICU drift shows up as a failing test.
3. The city: the last IANA segment with `_` as a space (`America/Argentina/Buenos_Aires` →
   `Buenos Aires`).

`describe_for` (D-07, U5): the reader's wall time first; when the organizer's wall clock differs,
` (your time) · ` and the organizer's time with its zone label, with the organizer's weekday too
when the two dates differ. Wall clocks are compared, not zone names, so Minsk and Moscow show no
hint.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

ZONE_ABBREVIATIONS = {"Europe/Moscow": "MSK"}

# The letters-only short names `Intl.DateTimeFormat('en-US', {timeZoneName: 'short'})` gives
# (ICU 79.1), so the server label equals the UI's.
_LETTER_NAMES = frozenset(
    {
        "UTC",
        "EST",
        "EDT",
        "CST",
        "CDT",
        "MST",
        "MDT",
        "PST",
        "PDT",
        "AKST",
        "AKDT",
        "HST",
        "AST",
        "ADT",
    }
)

# tzdata gives these zones one of the letter names above, `Intl` en-US a `GMT±h` offset.
_INTL_NUMERIC = frozenset(
    {
        "America/Dawson",
        "America/Havana",
        "America/Hermosillo",
        "America/Mazatlan",
        "America/Whitehorse",
        "Asia/Chongqing",
        "Asia/Chungking",
        "Asia/Harbin",
        "Asia/Macao",
        "Asia/Macau",
        "Asia/Manila",
        "Asia/Shanghai",
        "Asia/Taipei",
        "Canada/Yukon",
        "Mexico/BajaSur",
    }
)

# tzdata says HST / HDT for the Aleutians, `Intl` en-US says HAST / HADT.
_ALEUTIAN = frozenset({"America/Adak", "America/Atka", "US/Aleutian"})

_YOUR_TIME = " (your time) · "


def _local(at: datetime, tz: str) -> datetime:
    return at.astimezone(ZoneInfo(tz))


def _hhmm(local: datetime) -> str:
    return f"{local.hour:02d}:{local.minute:02d}"


def _city(tz: str) -> str:
    return tz.rsplit("/", 1)[-1].replace("_", " ")


def zone_label(tz: str, at: datetime) -> str:
    """The short label of `tz` at the instant `at` in a time line (U3): `MSK`, `EST`, `Berlin`."""
    if tz in ZONE_ABBREVIATIONS:
        return ZONE_ABBREVIATIONS[tz]
    local = _local(at, tz)
    if tz in _ALEUTIAN:
        return "HADT" if local.dst() else "HAST"
    name = local.tzname()
    if name in _LETTER_NAMES and tz not in _INTL_NUMERIC:
        return name
    return _city(tz)


def format_day(at: datetime, tz: str, *, now: datetime) -> str:
    """`Thu 12 Nov` in `tz`, plus ` 2027` when that is not the current year in `tz` at `now`."""
    local = _local(at, tz)
    text = f"{WEEKDAYS[local.weekday()]} {local.day} {MONTHS[local.month - 1]}"
    if local.year != _local(now, tz).year:
        text += f" {local.year}"
    return text


def format_when(at: datetime, tz: str, *, now: datetime) -> str:
    """`Thu 12 Nov 20:00` in `tz`."""
    return f"{format_day(at, tz, now=now)} {_hhmm(_local(at, tz))}"


def describe_for(start: datetime, viewer_tz: str, organizer_tz: str, *, now: datetime) -> str:
    """The reader's time, with the organizer's when their wall clock differs (D-07, U5):
    `Thu 12 Nov 20:00`, `Thu 12 Nov 22:00 (your time) · 20:00 MSK` or
    `Fri 13 Nov 03:00 (your time) · Thu 20:00 MSK`."""
    viewer = _local(start, viewer_tz)
    organizer = _local(start, organizer_tz)
    text = format_when(start, viewer_tz, now=now)
    if (viewer.date(), _hhmm(viewer)) == (organizer.date(), _hhmm(organizer)):
        return text
    hint = _hhmm(organizer)
    if viewer.date() != organizer.date():
        hint = f"{WEEKDAYS[organizer.weekday()]} {hint}"
    return f"{text}{_YOUR_TIME}{hint} {zone_label(organizer_tz, start)}"


def mcp_start(at: datetime, tz: str, *, now: datetime) -> str:
    """An MCP row's start: `Thu 12 Nov 20:00 Europe/Moscow` (the full IANA name for agents)."""
    return f"{format_when(at, tz, now=now)} {tz}"
