"""The text of the bot's DMs (Phase 6, D-08, D-10, A12; RESEARCH Pattern 7). Pure: no I/O and
nothing from the app, so the worker, the services and the tests share one renderer.

Messages go out in Telegram's HTML parse mode. The bot's own tags are `<b>` and `<a href>` and
nothing else; every user string (ticket title, actor name, comment excerpt) goes through `esc`
(`html.escape` with `quote=False`: Telegram wants exactly `&lt;`, `&gt;` and `&amp;`, F18, and the
default `quote=True` would emit `&#x27;` for an apostrophe), and every `href` through `attr`,
which also escapes the double quote as `&quot;`. So a title like `Fix <script> & "x" 'y'` shows
as its literal text (Pitfall 12), and the visible text of a message is exactly the plain text
before escaping.

Lengths are measured on the visible text in UTF-16 code units (`u16`, F29, A11), against
`TELEGRAM_TEXT_BUDGET` (4000, a margin under Telegram's 4096).

- `dm_line(item, base_url=...)`: one notice as one line (a mention adds the excerpt as a second
  line): the reason in bold, a middle dot, the ticket key linked to `/tickets/UL-N`, the title,
  the PR number for the GitHub reasons and an em dash with the actor's name. The Friday reminder
  reads "Friday report · Your weekly report isn't submitted yet. Open it".
- `digest(lines, base_url=..., budget=...)`: the due lines of one chat as one message. One line
  is the message itself; two or more get the header "Ulbi Tracker · N updates". At most
  `DIGEST_MAX_LINES` lines, and no line that would push the visible text past `budget` (A12);
  the rest is counted in "…and N more in the tracker", linked to the tracker.
- `cut_words(text, limit)`: the comment excerpt of a mention (300 characters, cut on a word
  boundary with an ellipsis).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

# The lines one digest shows at most (D-10).
DIGEST_MAX_LINES = 10
# The comment text a mention DM carries at most, in characters (D-08).
EXCERPT_MAX = 300

ELLIPSIS = "…"
MIDDLE_DOT = "·"
EM_DASH = "—"
LEFT_QUOTE = "“"
RIGHT_QUOTE = "”"

REASON_WORDS: dict[str, str] = {
    "assigned": "Assigned to you",
    "mention": "Mentioned you",
    "review_requested": "Review requested",
    "blocked_on_you": "Blocked on you",
    "report_reminder": "Friday report",
}
REMINDER_TEXT = "Your weekly report isn't submitted yet."
REMINDER_LINK_TEXT = "Open it"
DEFAULT_REMINDER_LINK = "/report"

# The bot's own tags, the only ones `visible_text` has to strip: every `<` of user text is
# escaped, so this never eats user content.
_TAG_RE = re.compile(r"<[^>]+>")
# A notice link is a path inside the tracker: one leading slash, never `//host`.
_PATH_RE = re.compile(r"^/(?!/)[^\s]*$")


def esc(s: str) -> str:
    """Escape text for Telegram's HTML mode: `<`, `>` and `&` only (F18)."""
    return html.escape(s, quote=False)


def attr(s: str) -> str:
    """Escape an attribute value (an `href`): `esc` plus the double quote as `&quot;`."""
    return esc(s).replace('"', "&quot;")


def u16(s: str) -> int:
    """The length of `s` in UTF-16 code units (an emoji outside the BMP counts 2)."""
    return len(s.encode("utf-16-le")) // 2


def visible_text(html_text: str) -> str:
    """What Telegram shows for `html_text`: the bot's tags stripped, the entities unescaped."""
    return html.unescape(_TAG_RE.sub("", html_text))


def cut_words(text: str, limit: int = EXCERPT_MAX) -> str:
    """`text` with its whitespace runs folded to one space, at most `limit` characters. A longer
    text is cut at the last space that keeps whole words and ends with an ellipsis (inside the
    limit); a single word longer than that is cut by code point (a Python string never splits
    a surrogate pair)."""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    room = max(limit - 1, 0)
    head = flat[: room + 1]
    space = head.rfind(" ")
    cut = head[:space] if space > 0 else flat[:room]
    return cut.rstrip() + ELLIPSIS


@dataclass(frozen=True)
class DmInput:
    """The plain facts of one DM line, gathered by the fan-out."""

    reason: str
    ticket_key: str | None = None
    ticket_title: str | None = None
    actor_name: str | None = None
    excerpt: str | None = None
    pr_number: int | None = None
    link: str | None = None


def _href(base_url: str, path: str) -> str:
    return attr(base_url.rstrip("/") + path)


def dm_line(item: DmInput, *, base_url: str) -> str:
    """One notice as HTML (D-08): the reason, the linked key, the title, the PR number and the
    actor; a mention adds its excerpt on a second line in curly quotes."""
    words = REASON_WORDS.get(item.reason, "Update")
    if item.reason == "report_reminder":
        link = item.link if item.link and _PATH_RE.fullmatch(item.link) else DEFAULT_REMINDER_LINK
        return (
            f"<b>{esc(words)}</b> {MIDDLE_DOT} {esc(REMINDER_TEXT)} "
            f'<a href="{_href(base_url, link)}">{esc(REMINDER_LINK_TEXT)}</a>'
        )
    out = [f"<b>{esc(words)}</b>"]
    if item.ticket_key:
        href = _href(base_url, "/tickets/" + item.ticket_key)
        out.append(f' {MIDDLE_DOT} <a href="{href}">{esc(item.ticket_key)}</a>')
    if item.ticket_title:
        out.append(" " + esc(item.ticket_title))
    if item.pr_number is not None:
        out.append(f" (PR #{int(item.pr_number)})")
    if item.actor_name:
        out.append(f" {EM_DASH} {esc(item.actor_name)}")
    line = "".join(out)
    if item.reason == "mention" and item.excerpt:
        line += f"\n{LEFT_QUOTE}{esc(item.excerpt)}{RIGHT_QUOTE}"
    return line


def _more(rest: int, base_url: str) -> str:
    return f'{ELLIPSIS}and {rest} more in the <a href="{_href(base_url, "")}">tracker</a>'


def _assemble(header: str | None, shown: list[str], rest: int, base_url: str) -> str:
    parts = ([header] if header else []) + shown + ([_more(rest, base_url)] if rest else [])
    return "\n".join(parts)


def digest(lines: list[str], *, base_url: str, budget: int) -> str:
    """The `dm_line`s of one chat as one message (D-10, A12). One line is sent as it is; two or
    more get the header with their count. Lines are added in order while there are fewer than
    `DIGEST_MAX_LINES` and the visible text, the "…and N more" line included, stays within
    `budget` UTF-16 units; the rest is counted in that last line."""
    if not lines:
        return ""
    total = len(lines)
    if total == 1 and u16(visible_text(lines[0])) <= budget:
        return lines[0]
    header = f"<b>Ulbi Tracker {MIDDLE_DOT} {total} updates</b>" if total > 1 else None
    shown: list[str] = []
    for line in lines[:DIGEST_MAX_LINES]:
        candidate = _assemble(header, [*shown, line], total - len(shown) - 1, base_url)
        if u16(visible_text(candidate)) > budget:
            break
        shown.append(line)
    return _assemble(header, shown, total - len(shown), base_url)
