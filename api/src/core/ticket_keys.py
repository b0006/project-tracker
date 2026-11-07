"""Ticket keys and branch names. Pure: no database, no web framework.

- D-01: every ticket's key is `UL-{id}`, derived from `tickets.id`. It is never stored, so there is
  no column, no migration and no renumbering. `TICKET_KEY_PREFIX` is defined here and only here.
- D-02: `parse_ticket_ref` is the only inbound parser (REST paths, MCP arguments, search). It takes
  `UL-42`, `ul-42`, ` UL-42 `, `42`, `#42` or the int 42 and returns the id. Anything else raises
  `UnprocessableError("invalid_ticket_key")` (422). ASCII digits only, because `int()` accepts
  Unicode digits such as `٤٢`; at most 9 digits, because SQLite overflows above 2^63-1 and that
  would be a 500. A valid key for a missing ticket is the caller's `not_found`, never this error.
- D-06: `branch_name` is computed on the server only, `feat/UL-42-<slug>` (`fix/` for a BUG). The
  UI pastes it into `git checkout -b …`, so the slug is restricted to `[a-z0-9-]`.
"""

from __future__ import annotations

import re
import unicodedata

from .errors import UnprocessableError

TICKET_KEY_PREFIX = "UL"

_MAX_ID = 999_999_999
_REF_RE = re.compile(r"^(?:UL-|#)?([0-9]{1,9})$", re.IGNORECASE)
_INVALID_DETAIL = "Use a ticket key like UL-42, or just the number."


def format_ticket_key(ticket_id: int) -> str:
    return f"{TICKET_KEY_PREFIX}-{ticket_id}"


def _invalid() -> UnprocessableError:
    return UnprocessableError("invalid_ticket_key", _INVALID_DETAIL)


def parse_ticket_ref(value: str | int) -> int:
    """Return the ticket id named by `value`, or raise `invalid_ticket_key` (D-02)."""
    if isinstance(value, bool):  # bool is an int subclass: True would otherwise be ticket 1
        raise _invalid()
    if isinstance(value, int):
        n = value
    elif isinstance(value, str):
        m = _REF_RE.match(value.strip())
        if not m:
            raise _invalid()
        n = int(m.group(1))
    else:
        raise _invalid()
    if not 1 <= n <= _MAX_ID:
        raise _invalid()
    return n


# Lowercase Russian letters only: `_slug` lowercases before translating. The keys are Cyrillic on
# purpose, so RUF001 (ambiguous characters) is silenced for this table only.
_TRANSLIT = str.maketrans(
    {
        "а": "a",  # noqa: RUF001
        "б": "b",  # noqa: RUF001
        "в": "v",
        "г": "g",  # noqa: RUF001
        "д": "d",
        "е": "e",  # noqa: RUF001
        "ё": "e",
        "ж": "zh",
        "з": "z",
        "и": "i",
        "й": "y",
        "к": "k",
        "л": "l",
        "м": "m",
        "н": "n",
        "о": "o",  # noqa: RUF001
        "п": "p",
        "р": "r",  # noqa: RUF001
        "с": "s",  # noqa: RUF001
        "т": "t",
        "у": "u",  # noqa: RUF001
        "ф": "f",
        "х": "kh",  # noqa: RUF001
        "ц": "ts",
        "ч": "ch",
        "ш": "sh",
        "щ": "shch",
        "ъ": "",
        "ы": "y",
        "ь": "",
        "э": "e",
        "ю": "yu",
        "я": "ya",
    }
)
_NON_SLUG = re.compile(r"[^a-z0-9]+")


def _slug(title: str, limit: int = 40) -> str:
    s = title.lower().translate(_TRANSLIT)
    # NFKD + ASCII-ignore: é→e, and emoji, CJK and anything else non-Latin are dropped.
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = _NON_SLUG.sub("-", s).strip("-")
    if len(s) > limit:
        cut = s[: limit + 1]
        s = cut[: cut.rfind("-")] if "-" in cut else s[:limit]
    return s.strip("-")


def branch_name(ticket_id: int, title: str, type_: str) -> str:
    prefix = "fix" if type_ == "BUG" else "feat"
    key = format_ticket_key(ticket_id)
    slug = _slug(title)
    return f"{prefix}/{key}-{slug}" if slug else f"{prefix}/{key}"
