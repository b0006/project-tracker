"""The Friday report's channel format (D-04, D-12). Pure: no database, no settings, no clock.

The draft builder (`services/report_service.py`) writes ticket lines with `draft_line`, and a
submit stores `render_member_block`'s output in the snapshot, so the lead's team text (and, later,
the Telegram post) is exactly the bytes each member previewed. Plain text only: no Markdown
markup, so the block pastes cleanly into any chat.

The tests in `tests/test_report_format.py` pin the format.
"""

from __future__ import annotations

import re
from datetime import date

from .ticket_keys import _MAX_ID, format_ticket_key

HEAD_DONE = "Что сделано:"
HEAD_PLANNED = "Что планируем:"
HEAD_PROBLEMS = "Сложности:"
EMPTY_SECTION = "—"  # an em dash: what an empty section renders as in the channel text
IN_REVIEW_SUFFIX = " (на ревью)"
TITLE_LIMIT = 120
_ELLIPSIS = "…"
# The en dash of a date range, written as an escape: ruff RUF001 flags the literal character.
EN_DASH = "\u2013"
TEAM_TITLE = "Еженедельный отчёт"
RU_MONTHS_GENITIVE = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)

# A `UL-n` key inside report text (D-09), case-insensitive. Only a whole key counts: no letter or
# digit right before it (`XUL-12`, `SOUL-5` are not keys) and no digit right after it, so `UL-123`
# names ticket 123 and never 12 (RESEARCH A3). The key's digits are ASCII only (`\d` would also
# take `UL-٤٢`), and no digit of any script may follow; leading zeros are accepted, as in
# `parse_ticket_ref` (`UL-0042` is ticket 42).
TICKET_KEY_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])UL-([0-9]+)(?!\d)", re.IGNORECASE)

# The longest digit run (leading zeros dropped) that `find_ticket_keys` turns into a number as
# typed. CPython refuses int() on more than 4300 digits and counts leading zeros toward that
# limit, so a key is never handed to int() whole (IN-05): `UL-` + 5000 zeros + `1` is ticket 1,
# and a longer number than this is reported as `_TOO_LONG`, an id no ticket can have.
_KEY_DIGITS_KEPT = 32
_TOO_LONG = _MAX_ID + 1


def key_number(digits: str, *, max_digits: int) -> int | None:
    """The number a key's ASCII digit run names, leading zeros ignored, or None when it has more
    than `max_digits` digits. Safe for any length: int() only ever sees `max_digits` digits."""
    significant = digits.lstrip("0") or "0"
    if len(significant) > max_digits:
        return None
    return int(significant)


def one_line_title(title: str, limit: int = TITLE_LIMIT) -> str:
    """The title on one line (any run of whitespace, newlines included, becomes one space), cut
    to `limit` characters (default `TITLE_LIMIT`) with a trailing `…` when it was longer."""
    flat = " ".join(title.split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1] + _ELLIPSIS


def draft_line(ticket_id: int, title: str, suffix: str = "") -> str:
    """`- UL-12 Title` (plus a status hint such as ` (на ревью)`)."""
    return f"- {format_ticket_key(ticket_id)} {one_line_title(title)}{suffix}"


def ru_days(n: int) -> str:
    """`1 день`, `2 дня`, `5 дней`, `11 дней`, `21 день`: the Russian plural of «день»."""
    if n % 10 == 1 and n % 100 != 11:
        word = "день"
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = "дня"
    else:
        word = "дней"
    return f"{n} {word}"


def pr_suffix(numbers: list[int]) -> str:
    """` (PR #12)` / ` (PR #12, #14)` (number order, once each) for a DONE line; `""` for none."""
    if not numbers:
        return ""
    return " (PR " + ", ".join(f"#{n}" for n in sorted(set(numbers))) + ")"


# GitHub hints next to «Сложности» (D-27): suggestions the member may use, never pre-filled text.
REVIEW_WAIT_HINT = "PR #{n} ждёт ревью {days}"
CI_FAIL_HINT = "PR #{n}: CI падает"


def normalize_section(text: str) -> str:
    """`\\r\\n` → `\\n`, trailing spaces stripped per line, leading/trailing blank lines dropped."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).strip("\n")


def _section(text: str) -> str:
    body = normalize_section(text)
    return body if body.strip() else EMPTY_SECTION


def render_member_block(name: str, username: str, done: str, planned: str, problems: str) -> str:
    """One member's block in the channel format (D-12):

    ```
    Name (@username)
    Что сделано:
    - UL-12 Title
    Что планируем:
    —
    Сложности:
    Нет
    ```
    """
    return "\n".join(
        [
            f"{name} (@{username})",
            HEAD_DONE,
            _section(done),
            HEAD_PLANNED,
            _section(planned),
            HEAD_PROBLEMS,
            _section(problems),
        ]
    )


def ru_range(first_day: date, last_day: date) -> str:
    """`2<en dash>6 ноября` within a month; `30 ноября <en dash> 4 декабря` across months and
    `28 декабря <en dash> 1 января` across years (spaced dash between full dates)."""
    last = f"{last_day.day} {RU_MONTHS_GENITIVE[last_day.month - 1]}"
    if (first_day.year, first_day.month) == (last_day.year, last_day.month):
        return f"{first_day.day}{EN_DASH}{last}"
    first = f"{first_day.day} {RU_MONTHS_GENITIVE[first_day.month - 1]}"
    return f"{first} {EN_DASH} {last}"


def team_header(cycle_key: str, first_day: date, last_day: date) -> str:
    """`Еженедельный отчёт · 2026-W45 (<ru_range>)`."""
    return f"{TEAM_TITLE} · {cycle_key} ({ru_range(first_day, last_day)})"


def render_team_text(header: str, blocks: list[str]) -> str:
    """The header, a blank line, then the member blocks separated by blank lines; `""` when
    nobody submitted. The blocks are the stored snapshots, so the text is what each member
    previewed."""
    if not blocks:
        return ""
    return header + "\n\n" + "\n\n".join(blocks)


def find_ticket_keys(*texts: str) -> list[int]:
    """Ticket ids named by `UL-n` keys in `texts`, deduplicated in first-appearance order. A key
    with an absurdly long number counts as `_TOO_LONG`, so it is still reported as unknown
    (422 `unknown_ticket_keys`), never a 500."""
    seen: dict[int, None] = {}
    for text in texts:
        for match in TICKET_KEY_IN_TEXT.finditer(text):
            n = key_number(match.group(1), max_digits=_KEY_DIGITS_KEPT)
            seen.setdefault(_TOO_LONG if n is None else n, None)
    return list(seen)
