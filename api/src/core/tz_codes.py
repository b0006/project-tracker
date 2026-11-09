"""ТЗ item codes, sections, statuses and the suggestion rule (Phase 5.3, D-01, D-02, D-05, D-06):
the one rule REST, MCP, the CLI, the importer and the ticket field share. Pure: no I/O and no
service import.

A code is `TZ-<SECTION>-<nn>`: `TZ`, a section of ASCII capital letters, and two or three ASCII
digits, at most 32 characters, stored upper-case. `normalise_code` accepts any case and
surrounding spaces and refuses everything else with 422 `invalid_tz_code`, whose detail never
echoes the value. The ASCII check runs before upper-casing: Unicode case mapping turns U+FB01 (the
fi ligature) into `FI`, U+017F (long s) into `S` and U+0131 (dotless i) into `I`, so junk would otherwise become a valid code. `TZ-FE-09` and
`TZ-FE-009` are two distinct codes; there is no numeric canonicalisation.

An item's status is lead-set (D-05). Its suggestion is computed from the statuses of its linked
tickets on every read and never stored (D-06): WONTFIX tickets are ignored; no counted ticket is
NOT_STARTED, all counted DONE is DONE, any counted ticket started (IN_PROGRESS, IN_REVIEW,
BLOCKED or DONE) is IN_PROGRESS, and only IDEA, BACKLOG or TODO is NOT_STARTED. The suggestion
is never DROPPED: dropping an item is the lead's call.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .errors import UnprocessableError

TZ_CODE_RE = re.compile(r"TZ-([A-Z]+)-([0-9]{2,3})")
MAX_CODE_LEN = 32
SECTION_RE = re.compile(r"[A-Z]+")
MAX_SECTION_LEN = 32
TZ_STATUSES = ("NOT_STARTED", "IN_PROGRESS", "DONE", "DROPPED")
# The most ТЗ items one ticket may link (D-10).
MAX_TZ_REFS = 30
# Ticket statuses that mean work on the item has started (a subset of `enums.STATUSES`).
TICKET_STARTED = frozenset({"IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE"})

_CODE_DETAIL = "ТЗ codes look like TZ-CHAT-03."
_SECTION_DETAIL = "Section codes look like CHAT."
# The only surrounding characters a code or section may carry: ASCII spaces, tabs and line breaks.
# `str.strip()` with no argument would also drop U+00A0, U+3000, U+2000-U+200A, U+0085 and the
# separators U+001C-U+001F, so the ASCII check runs on the raw value and only these are stripped.
_ASCII_SPACE = " \t\n\r\f\v"


def normalise_code(raw: object) -> str:
    """The one ТЗ code parser: a `str`, ASCII only (the surrounding spaces included), stripped of
    ASCII spaces, tabs and line breaks and upper-cased, at most 32 characters, matching
    `TZ_CODE_RE` in full; else 422 `invalid_tz_code`. Only `str` is accepted (not numbers,
    booleans, lists or None)."""
    if not isinstance(raw, str):
        raise UnprocessableError("invalid_tz_code", _CODE_DETAIL)
    # ASCII before strip() and upper(): 'tz-ﬁle-01'.upper() is 'TZ-FILE-01', and a no-break or
    # ideographic space around a code is refused, not stripped.
    if not raw.isascii():
        raise UnprocessableError("invalid_tz_code", _CODE_DETAIL)
    s = raw.strip(_ASCII_SPACE).upper()
    if len(s) > MAX_CODE_LEN or not TZ_CODE_RE.fullmatch(s):
        raise UnprocessableError("invalid_tz_code", _CODE_DETAIL)
    return s


def normalise_section(raw: object) -> str:
    """A section code such as `CHAT`: a `str`, ASCII only (the surrounding spaces included),
    letters only once stripped of ASCII spaces, tabs and line breaks and upper-cased, at most 32
    characters; else 422 `invalid_input`."""
    if not isinstance(raw, str):
        raise UnprocessableError("invalid_input", _SECTION_DETAIL)
    if not raw.isascii():
        raise UnprocessableError("invalid_input", _SECTION_DETAIL)
    s = raw.strip(_ASCII_SPACE).upper()
    if len(s) > MAX_SECTION_LEN or not SECTION_RE.fullmatch(s):
        raise UnprocessableError("invalid_input", _SECTION_DETAIL)
    return s


def section_of(code: str) -> str:
    """The section of a normalised code: `TZ-CHAT-03` → `CHAT`."""
    m = TZ_CODE_RE.fullmatch(code)
    if m is None:
        raise UnprocessableError("invalid_tz_code", _CODE_DETAIL)
    return m.group(1)


def code_key(code: str) -> tuple[str, int, str]:
    """The pure sort key of a normalised code: (section, the number, the code). `TZ-FE-09` sorts
    before `TZ-FE-10` and `TZ-FE-100`; `TZ-FE-009` and `TZ-FE-09` share the number and the code
    string breaks the tie, so two distinct codes never share a key."""
    m = TZ_CODE_RE.fullmatch(code)
    if m is None:
        raise UnprocessableError("invalid_tz_code", _CODE_DETAIL)
    return (m.group(1), int(m.group(2)), code)


def spec_key(first_line: int | None, code: str) -> tuple[bool, int, str, int, str]:
    """The spec-order key of an item: its section's first spec line (the smallest `spec_line` of
    the section's items; a section with none comes last), then `code_key`."""
    section, nn, c = code_key(code)
    return (first_line is None, first_line or 0, section, nn, c)


def suggest_status(statuses: Iterable[str]) -> str:
    """The suggested item status from its linked tickets' statuses (D-06). Order-free."""
    counted = [s for s in statuses if s != "WONTFIX"]
    if not counted:
        return "NOT_STARTED"
    if all(s == "DONE" for s in counted):
        return "DONE"
    if any(s in TICKET_STARTED for s in counted):
        return "IN_PROGRESS"
    return "NOT_STARTED"


def suggestion_differs(status: str, suggested: str) -> bool:
    """True when the lead-set status is not the suggestion; a DROPPED item never differs."""
    return status != suggested and status != "DROPPED"
