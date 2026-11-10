"""The one time-zone rule (Phase 7, 07-01 Task 2: D-01, D-02, A9; RESEARCH Pitfall 2).

`fixtures/intl_timezones.json` is `Intl.supportedValuesOf('timeZone')` from Node 26.13 (V8,
ICU 79.1, tz 2026e), the engine family of Chrome, plus `Europe/Kyiv`, `Asia/Kolkata`,
`America/Nuuk` and `UTC`. Chrome-class engines offer the CLDR legacy spellings (`Europe/Kiev`,
`Asia/Calcutta`, `America/Godthab`) and no `UTC`, while Firefox offers the IANA primary ones and
`resolvedOptions().timeZone` can say `UTC`: the server must take both spellings, unchanged.
Regenerate it with the command in 07-01-PLAN.md Task 2 when the browser lists move."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.core import timezones
from src.core.config import settings
from src.core.errors import UnprocessableError
from src.core.timezones import (
    ACCEPTED,
    MAX_ZONE_LEN,
    effective,
    normalise_zone,
    stored,
    zone_names,
)

INTL_NAMES: list[str] = json.loads(
    (Path(__file__).parent / "fixtures" / "intl_timezones.json").read_text(encoding="utf-8")
)

# 'A/' + 63 letters is 65 characters, one over the cap; 'A/' + 62 is exactly 64.
ZONE_65 = "A/" + "a" * 63


def test_the_fixture_is_a_browser_list_with_both_spellings():
    assert len(INTL_NAMES) > 400
    assert len(set(INTL_NAMES)) == len(INTL_NAMES)
    for name in ("Europe/Kiev", "Europe/Kyiv", "Asia/Calcutta", "Asia/Kolkata", "America/Nuuk"):
        assert name in INTL_NAMES
    assert "UTC" in INTL_NAMES


@pytest.mark.parametrize("name", INTL_NAMES)
def test_every_name_a_browser_picker_offers_is_accepted_unchanged(name):
    assert normalise_zone(name) == name


@pytest.mark.parametrize(
    "value",
    [
        # Host-specific files and non-geographic names (in the Debian image's zone directory).
        "localtime",
        "Factory",
        "posixrules",
        # Etc/ offsets, POSIX-style and legacy rule names, offsets typed by hand.
        "Etc/GMT+3",
        "Etc/UTC",
        "EST5EDT",
        "W-SU",
        "UTC+3",
        "GMT+3",
        "MSK",
        # Exact and case-sensitive, never stripped.
        "europe/moscow",
        "EUROPE/MOSCOW",
        " Europe/Moscow",
        "Europe/Moscow ",
        "Europe/Moscow\n",
        "",
        " ",
        # Too long, a look-alike with a Cyrillic capital Em (U+041C), a path, a made-up zone.
        ZONE_65,
        "Europe/\u041coscow",
        "../../etc/passwd",
        "Europe/../Europe/Moscow",
        "Mars/Olympus",
    ],
)
def test_junk_offsets_host_names_and_look_alikes_are_invalid_timezone(value):
    with pytest.raises(UnprocessableError) as exc:
        normalise_zone(value)
    assert exc.value.code == "invalid_timezone"
    assert exc.value.status_code == 422
    assert exc.value.extra == {"field": "timezone"}
    # The detail never echoes what was sent.
    if value.strip():
        assert value.strip() not in exc.value.detail


@pytest.mark.parametrize("value", [None, 3, 3.0, True, False, ["Europe/Moscow"], {"a": 1}, b"UTC"])
def test_only_strings_are_accepted(value):
    with pytest.raises(UnprocessableError) as exc:
        normalise_zone(value)
    assert exc.value.code == "invalid_timezone"
    assert exc.value.extra == {"field": "timezone"}


def test_the_length_cap_is_64():
    assert MAX_ZONE_LEN == 64
    assert len(ZONE_65) == 65
    assert max(len(name) for name in ACCEPTED) <= MAX_ZONE_LEN


def test_stored_keeps_null_for_the_team_default():
    assert stored(None) is None
    assert stored(settings.TEAM_TZ) is None
    assert stored("Asia/Kolkata") == "Asia/Kolkata"
    assert stored("Asia/Calcutta") == "Asia/Calcutta"
    with pytest.raises(UnprocessableError) as exc:
        stored("junk")
    assert exc.value.code == "invalid_timezone"


def test_stored_follows_the_configured_team_zone(monkeypatch):
    monkeypatch.setattr(settings, "TEAM_TZ", "Asia/Kolkata")
    assert stored("Asia/Kolkata") is None
    assert stored("Europe/Moscow") == "Europe/Moscow"
    assert effective(None) == ("Asia/Kolkata", True)


def test_effective_is_never_null():
    assert effective(None) == (settings.TEAM_TZ, True)
    assert effective("Asia/Kolkata") == ("Asia/Kolkata", False)
    # A stored name that left the accepted set (a tzdata update) reads as the team default.
    assert effective("Mars/Olympus") == (settings.TEAM_TZ, True)
    assert effective("localtime") == (settings.TEAM_TZ, True)


def test_the_accepted_set_is_the_wheel_list_without_host_or_etc_names():
    assert 450 <= len(ACCEPTED) <= 600
    assert "UTC" in ACCEPTED
    assert settings.TEAM_TZ in ACCEPTED
    for name in ("localtime", "Factory", "posixrules", "EST5EDT", "W-SU", "Etc/GMT+3", "GMT"):
        assert name not in ACCEPTED
    assert all(name == "UTC" or ("/" in name and not name.startswith("Etc/")) for name in ACCEPTED)
    assert all(name.isascii() for name in ACCEPTED)


def test_zone_names_is_the_accepted_set_sorted():
    names = zone_names()
    assert names == sorted(names)
    assert set(names) == ACCEPTED
    assert len(names) == len(ACCEPTED)


def test_the_rule_never_reads_the_host_zone_directory():
    # RESEARCH Pitfall 2: `available_timezones()` differs by host; the module must not use it.
    source = Path(timezones.__file__).read_text(encoding="utf-8")
    assert "available_timezones" not in source


def test_zone_rules_come_only_from_the_tzdata_wheel():
    """R1 IN-02: the image sets `PYTHONTZPATH=""` (and the suite resets the path the same way),
    so `zoneinfo` has no host directory to read before the pinned wheel."""
    import re
    import zoneinfo
    from pathlib import Path

    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()
    assert re.search(r'^ENV PYTHONTZPATH=""$', dockerfile, re.MULTILINE)
    assert zoneinfo.TZPATH == ()
    assert str(zoneinfo.ZoneInfo("Europe/Moscow")) == "Europe/Moscow"  # found in the wheel
