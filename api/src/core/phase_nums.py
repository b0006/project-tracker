"""Phase numbers, titles and field limits (Phase 5.2, D-01, D-02, D-03): the one rule REST, MCP,
the CLI and the roadmap importer share. Pure: no I/O and no service import.

A phase number is a string of 1-4 dot-separated segments, each 0 or 1-4 digits with no leading
zero: "0", "5", "5.2", "999.13", "1.2.3.4". It is never a JSON number, because `5.10` arrives as
the float 5.1 and would land on the wrong phase. A first segment of 999 is the backlog (D-03);
the bare root "999" is not a phase. Numbers sort by their integer segments, so "5.9" < "5.10"
and every 999.x comes after every numbered phase. "5" and "5.0" are distinct phases.

A numbered phase's title is «Theme — a, b, c» (space, U+2014, space; D-02). A backlog title is
free text.
"""

from __future__ import annotations

import re

from .errors import UnprocessableError

PHASE_NUM_RE = re.compile(r"^(0|[1-9][0-9]{0,3})(\.(0|[1-9][0-9]{0,3})){0,3}$")
BACKLOG_ROOT = 999
# Kept beside the number rules so this module stays the one import for phase rules.
PHASE_STATUSES = ("TODO", "IN_PROGRESS", "DONE")
TITLE_SEP = " — "
SCOPE_SEP = ", "

# The same values as Phase 5's `docs_service.SPEC_LABEL_RE` / `MAX_SPEC_LABELS`. Phase 5 keeps
# them in the service and this pure module never imports a service, so it holds its own copy;
# `tests/test_phase_nums.py` pins the two equal.
SPEC_LABEL_RE = re.compile(r"^spec:[a-z0-9-]+$")
MAX_SPEC_LABELS = 10

MAX_TITLE = 200
MAX_GOAL = 4000
MAX_CRITERIA = 20
MAX_CRITERION = 500
MAX_SCHEDULE = 100
MAX_NOTES = 4000

_NUM_DETAIL = "Phase numbers look like 5, 5.2 or 999.4, with no leading zeros."
_TITLE_DETAIL = "Write the title as «Theme — a, b, c»."


def normalise_num(raw: object) -> str:
    """The one phase-number parser: a stripped string that matches `PHASE_NUM_RE` and is not the
    bare backlog root, else 422 `invalid_phase_num`. Only `str` is accepted: floats and ints are
    refused (`5.10` arrives as `5.1` in JSON, and `True` is an int), so a number can never be
    silently rewritten into another phase's."""
    if not isinstance(raw, str):
        raise UnprocessableError("invalid_phase_num", _NUM_DETAIL)
    s = raw.strip()
    if not PHASE_NUM_RE.fullmatch(s) or s == str(BACKLOG_ROOT):
        raise UnprocessableError("invalid_phase_num", _NUM_DETAIL)
    return s


def num_key(num: str) -> tuple[int, ...]:
    """The sort key of a normalised number: its integer segments. Two distinct normalised numbers
    never share a key (no leading zeros, and "5" < "5.0" by tuple length)."""
    return tuple(int(part) for part in num.split("."))


def is_backlog(num: str) -> bool:
    """A backlog phase is 999.x: only the first segment counts, so "998.9" and "9999" are not."""
    return num_key(num)[0] == BACKLOG_ROOT


def parse_title(title: str, *, backlog: bool) -> tuple[str | None, list[str]]:
    """(theme, scope) of a title. A backlog title is free text: `(None, [])`, even with " — " in
    it. A numbered title splits on the first " — ": the theme before it and the ", "-separated
    scope after it (blank items dropped); a missing separator, an empty theme or an empty scope
    is 422 `invalid_phase_title`."""
    if backlog:
        return None, []
    theme, sep, scope = title.strip().partition(TITLE_SEP)
    theme = theme.strip()
    items = [item.strip() for item in scope.split(SCOPE_SEP) if item.strip()]
    if not sep or not theme or not items:
        raise UnprocessableError("invalid_phase_title", _TITLE_DETAIL)
    return theme, items
