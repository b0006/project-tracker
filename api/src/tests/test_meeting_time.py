"""Server-side meeting time wording (Phase 7, PROF-TZ-02; D-07, U3, U5, U6, A21): Telegram DMs and
MCP say a meeting time the way the UI does.

`fixtures/intl_zone_short_names.json` is the `en-US` short zone name a Chrome-class `Intl`
(Node 26.13, ICU 79.1, tz 2026e) gives for every accepted zone in January and July 2026; the
cross-check applies the UI's U3 rule (`ui/src/shared/lib/timeZone.ts` `zoneLabel`) to it, so the
server label equals the UI's for every zone a user or a meeting can carry.
"""

from __future__ import annotations

import ast
import json
import locale
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.core import meeting_time
from src.core.meeting_time import (
    MONTHS,
    WEEKDAYS,
    describe_for,
    format_day,
    format_when,
    mcp_start,
    zone_label,
)
from src.core.timezones import ACCEPTED

START = datetime(2026, 11, 12, 17, 0, tzinfo=UTC)
NOW = datetime(2026, 11, 9, 10, 0, tzinfo=UTC)
FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "intl_zone_short_names.json").read_text(encoding="utf-8")
)


def test_fixed_english_names() -> None:
    assert WEEKDAYS == ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    assert MONTHS == (
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    )


@pytest.mark.parametrize(
    ("at", "tz", "now", "expected"),
    [
        pytest.param(START, "Europe/Moscow", NOW, "Thu 12 Nov 20:00", id="moscow"),
        pytest.param(START, "Asia/Vladivostok", NOW, "Fri 13 Nov 03:00", id="next-day"),
        pytest.param(START, "America/New_York", NOW, "Thu 12 Nov 12:00", id="new-york"),
        pytest.param(START, "Asia/Kolkata", NOW, "Thu 12 Nov 22:30", id="half-hour"),
        pytest.param(
            datetime(2027, 1, 8, 17, 0, tzinfo=UTC),
            "Europe/Moscow",
            NOW,
            "Fri 8 Jan 2027 20:00",
            id="other-year",
        ),
        pytest.param(
            datetime(2027, 1, 8, 17, 0, tzinfo=UTC),
            "Europe/Moscow",
            # 22:00Z on Dec 31 is already 2027 in Moscow: the viewer's current year is 2027.
            datetime(2026, 12, 31, 22, 0, tzinfo=UTC),
            "Fri 8 Jan 20:00",
            id="current-year-in-the-viewer-zone",
        ),
        pytest.param(
            datetime(2026, 12, 31, 22, 0, tzinfo=UTC),
            "Europe/Moscow",
            NOW,
            "Fri 1 Jan 2027 01:00",
            id="new-year-in-the-zone",
        ),
        pytest.param(
            datetime(2026, 11, 2, 9, 5, tzinfo=UTC), "UTC", NOW, "Mon 2 Nov 09:05", id="padding"
        ),
    ],
)
def test_format_when(at: datetime, tz: str, now: datetime, expected: str) -> None:
    assert format_when(at, tz, now=now) == expected


def test_format_day() -> None:
    assert format_day(START, "Europe/Moscow", now=NOW) == "Thu 12 Nov"
    assert format_day(START, "Pacific/Kiritimati", now=NOW) == "Fri 13 Nov"


@pytest.mark.parametrize(
    ("tz", "at", "expected"),
    [
        ("Europe/Moscow", START, "MSK"),
        ("America/New_York", START, "EST"),
        ("America/New_York", datetime(2026, 7, 1, 12, tzinfo=UTC), "EDT"),
        ("America/Los_Angeles", START, "PST"),
        ("America/Anchorage", START, "AKST"),
        ("Pacific/Honolulu", START, "HST"),
        ("America/Halifax", START, "AST"),
        ("America/Puerto_Rico", datetime(2026, 7, 1, 12, tzinfo=UTC), "AST"),
        ("America/Adak", START, "HAST"),
        ("America/Adak", datetime(2026, 7, 1, 12, tzinfo=UTC), "HADT"),
        ("UTC", START, "UTC"),
        ("Europe/Berlin", START, "Berlin"),
        ("Europe/London", START, "London"),
        ("Europe/London", datetime(2026, 7, 1, 12, tzinfo=UTC), "London"),
        ("Asia/Yekaterinburg", START, "Yekaterinburg"),
        ("America/Argentina/Buenos_Aires", START, "Buenos Aires"),
        ("Asia/Kolkata", START, "Kolkata"),
        # tzdata calls these PST / CST / MST, `Intl` en-US calls them GMT+8 / GMT-7: the city.
        ("Asia/Manila", START, "Manila"),
        ("Asia/Shanghai", START, "Shanghai"),
        ("America/Hermosillo", START, "Hermosillo"),
        ("America/Havana", START, "Havana"),
    ],
)
def test_zone_label(tz: str, at: datetime, expected: str) -> None:
    assert zone_label(tz, at) == expected


def _ui_label(tz: str, intl_short: str) -> str:
    """`ui/src/shared/lib/timeZone.ts` `zoneLabel` (U3), applied to the probed `Intl` name."""
    if tz == "Europe/Moscow":
        return "MSK"
    if re.fullmatch(r"[A-Z]{3,5}", intl_short) and not intl_short.startswith("GMT"):
        return intl_short
    return tz.split("/")[-1].replace("_", " ")


def test_zone_label_equals_the_ui_rule_for_every_accepted_zone() -> None:
    instants = [datetime.fromisoformat(s) for s in FIXTURE["instants"]]
    names: dict[str, list[str]] = FIXTURE["names"]
    assert set(names) == set(ACCEPTED)
    mismatches = [
        (tz, at.month, zone_label(tz, at), _ui_label(tz, short))
        for tz, shorts in sorted(names.items())
        for at, short in zip(instants, shorts, strict=True)
        if zone_label(tz, at) != _ui_label(tz, short)
    ]
    assert mismatches == []


@pytest.mark.parametrize(
    ("start", "viewer", "organizer", "expected"),
    [
        pytest.param(START, "Europe/Moscow", "Europe/Moscow", "Thu 12 Nov 20:00", id="same-zone"),
        # Minsk and Moscow are different names with the same wall clock (U5): no hint.
        pytest.param(START, "Europe/Minsk", "Europe/Moscow", "Thu 12 Nov 20:00", id="same-clock"),
        pytest.param(
            START,
            "Asia/Yekaterinburg",
            "Europe/Moscow",
            "Thu 12 Nov 22:00 (your time) · 20:00 MSK",
            id="same-date",
        ),
        pytest.param(
            START,
            "America/New_York",
            "Europe/Moscow",
            "Thu 12 Nov 12:00 (your time) · 20:00 MSK",
            id="same-date-west",
        ),
        pytest.param(
            START,
            "Asia/Vladivostok",
            "Europe/Moscow",
            "Fri 13 Nov 03:00 (your time) · Thu 20:00 MSK",
            id="other-date",
        ),
        pytest.param(
            datetime(2026, 11, 12, 19, 0, tzinfo=UTC),
            "Europe/Moscow",
            "Europe/Berlin",
            "Thu 12 Nov 22:00 (your time) · 20:00 Berlin",
            id="berlin-organizer",
        ),
        pytest.param(
            datetime(2026, 11, 13, 1, 0, tzinfo=UTC),
            "Europe/Moscow",
            "America/New_York",
            "Fri 13 Nov 04:00 (your time) · Thu 20:00 EST",
            id="new-york-organizer",
        ),
    ],
)
def test_describe_for(start: datetime, viewer: str, organizer: str, expected: str) -> None:
    assert describe_for(start, viewer, organizer, now=NOW) == expected


def test_mcp_start() -> None:
    assert mcp_start(START, "Europe/Moscow", now=NOW) == "Thu 12 Nov 20:00 Europe/Moscow"
    assert (
        mcp_start(datetime(2027, 1, 8, 17, 0, tzinfo=UTC), "Europe/Berlin", now=NOW)
        == "Fri 8 Jan 2027 18:00 Europe/Berlin"
    )


def _other_locale() -> str | None:
    for name in ("ru_RU.UTF-8", "de_DE.UTF-8", "fr_FR.UTF-8", "ja_JP.UTF-8", "C.UTF-8"):
        try:
            locale.setlocale(locale.LC_TIME, name)
        except locale.Error:
            continue
        return name
    return None


def test_wording_never_depends_on_the_process_locale() -> None:
    saved = locale.setlocale(locale.LC_TIME)
    try:
        baseline = [
            format_when(START, "Asia/Vladivostok", now=NOW),
            describe_for(START, "Asia/Vladivostok", "Europe/Moscow", now=NOW),
            mcp_start(START, "Europe/Moscow", now=NOW),
        ]
        if _other_locale() is None:
            pytest.skip("no other LC_TIME locale on this host (the source check below still runs)")
        assert [
            format_when(START, "Asia/Vladivostok", now=NOW),
            describe_for(START, "Asia/Vladivostok", "Europe/Moscow", now=NOW),
            mcp_start(START, "Europe/Moscow", now=NOW),
        ] == baseline
    finally:
        locale.setlocale(locale.LC_TIME, saved)


def test_module_is_stdlib_only_and_never_formats_through_the_locale() -> None:
    source = Path(meeting_time.__file__).read_text(encoding="utf-8")
    assert "strftime" not in source
    assert "%a" not in source and "%b" not in source
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "meeting_time imports only the stdlib"
            imported.add((node.module or "").split(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}
