"""The Friday report's channel format (D-04, D-12). Pure: no database, no settings, no clock.

The draft builder (`services/report_service.py`) writes ticket lines with `draft_line`, and a
submit stores `render_member_block`'s output in the snapshot, so the lead's team text (and, later,
the Telegram post) is exactly the bytes each member previewed. Plain text only: no Markdown
markup, so the block pastes cleanly into any chat.

The tests in `tests/test_report_format.py` pin the format.
"""

from __future__ import annotations

from .ticket_keys import format_ticket_key

HEAD_DONE = "Что сделано:"
HEAD_PLANNED = "Что планируем:"
HEAD_PROBLEMS = "Сложности:"
EMPTY_SECTION = "—"  # an em dash: what an empty section renders as in the channel text
IN_REVIEW_SUFFIX = " (на ревью)"
TITLE_LIMIT = 120
_ELLIPSIS = "…"


def one_line_title(title: str) -> str:
    """The title on one line (any run of whitespace, newlines included, becomes one space), cut
    to `TITLE_LIMIT` characters with a trailing `…` when it was longer."""
    flat = " ".join(title.split())
    if len(flat) <= TITLE_LIMIT:
        return flat
    return flat[: TITLE_LIMIT - 1] + _ELLIPSIS


def draft_line(ticket_id: int, title: str, suffix: str = "") -> str:
    """`- UL-12 Title` (plus a status hint such as ` (на ревью)`)."""
    return f"- {format_ticket_key(ticket_id)} {one_line_title(title)}{suffix}"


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
