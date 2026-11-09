"""Meeting time wording on the server (Phase 7, D-07, U3): skeleton for the RED run."""

from __future__ import annotations

from datetime import datetime

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
ZONE_ABBREVIATIONS = {"Europe/Moscow": "MSK"}
_LETTER_NAMES: frozenset[str] = frozenset()


def zone_label(tz: str, at: datetime) -> str:
    return ""


def format_day(at: datetime, tz: str, *, now: datetime) -> str:
    return ""


def format_when(at: datetime, tz: str, *, now: datetime) -> str:
    return ""


def describe_for(start: datetime, viewer_tz: str, organizer_tz: str, *, now: datetime) -> str:
    return ""


def mcp_start(at: datetime, tz: str, *, now: datetime) -> str:
    return ""
