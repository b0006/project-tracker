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
  reads "Friday report · Your weekly report isn't submitted yet. Open it". A meeting notice
  (Phase 7, D-22) reads "Reminder · Retro · in 15 minutes · Thu 12 Nov 22:00 (your time) ·
  20:00 MSK · Join · Open": the reason, the title, the lead of a 15-minute reminder, the time
  (pre-formatted by the caller in the reader's zone, so this module stays pure), a Join link
  only for an `https://` call link and the tracker link; a detail (who can't make it and why,
  or "You're no longer invited") goes on a second line.
- `digest(lines, base_url=..., budget=...)`: the due lines of one chat as one message. One line
  is the message itself; two or more get the header "Ulbi Tracker · N updates". At most
  `DIGEST_MAX_LINES` lines, and no line that would push the visible text past `budget` (A12);
  the rest is counted in "…and N more in the tracker", linked to the tracker.
- `cut_words(text, limit)`: the comment excerpt of a mention (300 characters, cut on a word
  boundary with an ellipsis).

The team report (D-21, A9, A10, A11):

- `split_report(header, blocks, budget)`: the structured report (`report_service.TeamReport`'s
  `header` and member `blocks`, never a re-parse of `team_text`) as parts of `Line`s. Each part
  fits `budget` visible UTF-16 units with room kept for the "(K/N)" line (sized to the part
  count, so a 100-part report still fits). Splits fall on member-block boundaries first (a blank
  line between blocks, as in `team_text`), then on line boundaries, then inside an over-long
  line, which is cut to fill what the open part has left. The header, each block's first line
  (the member) and the three section heads are bold.
- `cut_line(line, room)`: a line longer than `room` as pieces of at most `room` units, cut at the
  last space past half the room, else at a code point (a Python string never splits a surrogate
  pair).
- `render(parts)`: each part as a `RenderedPart`: `plain`, the text exactly as Telegram shows it,
  and `html`, the message to send (every line escaped, bold lines in `<b>`). Parts after the
  first start with "(K/N)". The cuts are made on plain lines before escaping, so no tag or
  entity is ever cut.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

# The team report's section heads (`core.report_format`), bold in the post. Repeated here, not
# imported: this module imports nothing from the app.
HEAD_DONE = "Что сделано:"
HEAD_PLANNED = "Что планируем:"
HEAD_PROBLEMS = "Сложности:"
SECTION_HEADS = frozenset({HEAD_DONE, HEAD_PLANNED, HEAD_PROBLEMS})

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
    # The meeting notices (Phase 7, D-22), from the worker's `meeting_notify` job.
    "meeting_created": "New meeting",
    "meeting_changed": "Meeting moved",
    "meeting_cancelled": "Meeting cancelled",
    "meeting_reminder": "Reminder",
    "meeting_rsvp": "Can't make it",
}
MEETING_REASONS = frozenset(
    {"meeting_created", "meeting_changed", "meeting_cancelled", "meeting_reminder", "meeting_rsvp"}
)
# A `meeting_changed` notice for an occurrence back on after a skip (payload `change`
# `back_on`, R1 WR-05): it did not move from anywhere, it is happening again.
BACK_ON_TEXT = "Meeting is back on"
CHANGE_BACK_ON = "back_on"
# A series time change (payload `change` `retimed`, R2 IN-03): a new time or rhythm for the
# series, not one call moved.
RETIMED_TEXT = "Meeting time changed"
CHANGE_RETIMED = "retimed"
DEFAULT_MEETING_TITLE = "A meeting"
LEAD_15M_TEXT = "in 15 minutes"
JOIN_TEXT = "Join"
OPEN_TEXT = "Open"
REMINDER_TEXT = "Your weekly report isn't submitted yet."
REMINDER_LINK_TEXT = "Open it"
DEFAULT_REMINDER_LINK = "/report"

# The bot's own tags, the only ones `visible_text` has to strip: every `<` of user text is
# escaped, so this never eats user content.
_TAG_RE = re.compile(r"<[^>]+>")
# A notice link is a path inside the tracker: one leading slash, never `//host`.
_PATH_RE = re.compile(r"^/(?!/)[^\s]*$")
# A call link is shown as Join only when it is a plain https URL (no other scheme, no space).
_CALL_RE = re.compile(r"^https://[^\s]+$")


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
    # A meeting notice (Phase 7, D-22): the title, the time already worded in the reader's zone
    # (`core.meeting_time.describe_for`), the call link, a detail line and the reminder's lead.
    meeting_title: str | None = None
    when: str | None = None
    call_url: str | None = None
    detail: str | None = None
    lead: str | None = None
    # A `meeting_changed` notice's payload `change`: `moved`, `back_on` or `retimed` (R1 WR-05).
    change: str | None = None


def _href(base_url: str, path: str) -> str:
    return attr(base_url.rstrip("/") + path)


def dm_line(item: DmInput, *, base_url: str) -> str:
    """One notice as HTML (D-08): the reason, the linked key, the title, the PR number and the
    actor; a mention adds its excerpt on a second line in curly quotes."""
    words = REASON_WORDS.get(item.reason, "Update")
    if item.reason in MEETING_REASONS:
        return _meeting_line(item, words, base_url)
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


def _meeting_line(item: DmInput, words: str, base_url: str) -> str:
    """A meeting notice (D-22, D-34): every text escaped, the Join link only for `https://`,
    the tracker link only for a path inside the tracker."""
    sep = f" {MIDDLE_DOT} "
    if item.reason == "meeting_changed" and item.change == CHANGE_BACK_ON:
        words = BACK_ON_TEXT
    elif item.reason == "meeting_changed" and item.change == CHANGE_RETIMED:
        words = RETIMED_TEXT
    out = [f"<b>{esc(words)}</b>", sep, esc(item.meeting_title or DEFAULT_MEETING_TITLE)]
    if item.reason == "meeting_reminder" and item.lead == "15m":
        out += [sep, esc(LEAD_15M_TEXT)]
    if item.when:
        out += [sep, esc(item.when)]
    if item.call_url and _CALL_RE.fullmatch(item.call_url):
        out += [sep, f'<a href="{attr(item.call_url)}">{esc(JOIN_TEXT)}</a>']
    if item.link and _PATH_RE.fullmatch(item.link):
        out += [sep, f'<a href="{_href(base_url, item.link)}">{esc(OPEN_TEXT)}</a>']
    line = "".join(out)
    detail = cut_words(item.detail) if item.detail else ""
    if detail:
        line += "\n" + esc(detail)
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


# ── the team report (D-21, A9..A11) ──────────────────────────────────────────


@dataclass(frozen=True)
class Line:
    """One line of a team report part; `bold` lines are wrapped in `<b>`."""

    text: str
    bold: bool = False


@dataclass(frozen=True)
class RenderedPart:
    """One message of the team report: `plain` is what Telegram shows, `html` what is sent."""

    plain: str
    html: str


def _longest_prefix(text: str, room: int) -> int:
    """The most code points of `text` whose UTF-16 length is at most `room` (at least one)."""
    used = 0
    for i, ch in enumerate(text):
        used += 2 if ord(ch) > 0xFFFF else 1
        if used > room:
            return max(i, 1)
    return len(text)


def _cut(text: str, room: int) -> tuple[str, str]:
    """One cut of `text`, longer than `room`: the head fits `room` (A10). The cut is at the last
    space past half of the longest prefix that fits, and that space is dropped; with no such
    space, at the code point where the room ends (never inside a surrogate pair)."""
    n = _longest_prefix(text, room)
    space = text.rfind(" ", 0, n + 1)
    if space > n // 2 and text[:space].rstrip():
        return text[:space].rstrip(), text[space + 1 :]
    return text[:n], text[n:]


def cut_line(line: Line, room: int) -> list[Line]:
    """`line` as pieces of at most `room` UTF-16 units each, cut by `_cut`; the pieces keep the
    line's `bold`. A line that fits is itself."""
    pieces: list[Line] = []
    rest = line.text
    while u16(rest) > room:
        head, rest = _cut(rest, room)
        pieces.append(Line(head, line.bold))
    if rest or not pieces:
        pieces.append(Line(rest, line.bold))
    return pieces


def _block_lines(block: str) -> list[Line]:
    return [
        Line(text, bold=(i == 0 and bool(text)) or text in SECTION_HEADS)
        for i, text in enumerate(block.split("\n"))
    ]


class _Parts:
    """The parts being built, with the visible size of the open one kept as lines are added."""

    def __init__(self, room: int) -> None:
        self.room = room
        self.done: list[list[Line]] = []
        self.cur: list[Line] = []
        self.size = 0

    def free(self) -> int:
        """The units a next line may still take in the open part (its newline counted)."""
        return self.room - self.size - (1 if self.cur else 0)

    def add(self, line: Line) -> None:
        self.size += u16(line.text) + (1 if self.cur else 0)
        self.cur.append(line)

    def flush(self) -> None:
        """Close the open part; a part never starts or ends with a blank line."""
        cur = self.cur
        start, end = 0, len(cur)
        while start < end and not cur[start].text.strip():
            start += 1
        while end > start and not cur[end - 1].text.strip():
            end -= 1
        if start < end:
            self.done.append(cur[start:end])
        self.cur, self.size = [], 0


def split_report(header: str, blocks: list[str], budget: int) -> list[list[Line]]:
    """The team report as parts of lines, each within `budget` visible UTF-16 units once its
    "(K/N)" line is added (D-21, A9..A11). No blocks, no parts. A part never starts or ends with
    a blank line.

    1. A member block that fits the open part joins it after a blank line; one that fits a part
       of its own starts the next part (member-block boundaries first).
    2. A block too long for any part fills the open part line by line, and the parts after it.
    3. A line too long for a whole part is cut (`_cut`) to fill what the open part has left,
       unless less than a quarter of a part is left, then it starts the next part."""
    if not blocks:
        return []
    digits = 2
    while True:
        # Room for the longest "(K/N)" line N may need; split again with more if N outgrew it.
        parts = _split(header, blocks, budget - u16(f"({'9' * digits}/{'9' * digits})\n"))
        if len(parts) < 10**digits:
            return parts
        digits += 1


def _split(header: str, blocks: list[str], room: int) -> list[list[Line]]:
    out = _Parts(room)
    for unit in [[Line(header, bold=True)]] + [_block_lines(b) for b in blocks]:
        unit_size = sum(u16(line.text) for line in unit) + len(unit) - 1
        if out.cur and unit_size + 1 <= out.free():
            out.add(Line(""))
            for line in unit:
                out.add(line)
            continue
        if unit_size <= room:
            out.flush()
            for line in unit:
                out.add(line)
            continue
        if out.cur:
            out.add(Line(""))
        for line in unit:
            text = line.text
            while True:
                free = out.free()
                if u16(text) <= free:
                    out.add(Line(text, line.bold))
                    break
                if out.cur and (u16(text) <= room or free < room // 4):
                    out.flush()
                    continue
                head, text = _cut(text, max(free, 1))
                out.add(Line(head, line.bold))
                out.flush()
    out.flush()
    return out.done


def render(parts: list[list[Line]]) -> list[RenderedPart]:
    """Each part as its plain text and its HTML; parts after the first start with "(K/N)"."""
    n = len(parts)
    out: list[RenderedPart] = []
    for k, lines in enumerate(parts, 1):
        shown = ([Line(f"({k}/{n})")] if k > 1 else []) + lines
        plain = "\n".join(line.text for line in shown)
        markup = "\n".join(
            f"<b>{esc(line.text)}</b>" if line.bold and line.text else esc(line.text)
            for line in shown
        )
        out.append(RenderedPart(plain=plain, html=markup))
    return out
