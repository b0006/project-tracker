"""The calendar feed's file format (Phase 7, CAL-06; D-27, D-28, A11): an RFC 5545 VCALENDAR
of one VEVENT per occurrence, written by hand (no ICS dependency, supply-chain rule). Pure: no
I/O, no DB, no settings.

- §3.1 content lines: CRLF endings, folded so no physical line is longer than 75 octets (the
  leading space of a continuation line counts), never inside a UTF-8 sequence (`fold`).
- §3.3.11 TEXT (`SUMMARY`, `DESCRIPTION`, `LOCATION`, `UID`): backslash first, then `;`, `,`
  and every newline form as `\\n` (`escape_text`); colons stay. Other control characters (C0,
  DEL, C1 with NEL) and U+2028/U+2029 are dropped (TSAFE-CHAR has none), so no value can start a
  property of its own in any parser (T-07-11).
- §3.6.1 a VEVENT carries `UID` and `DTSTAMP`; every date-time is UTC `YYYYMMDDTHHMMSSZ`
  (`format_utc`), which every client imports with no VTIMEZONE (D-27).

`URL` is a URI value (not TEXT-escaped) and `LOCATION` repeats it as TEXT; both are left out
when the link holds a space or any control or format character, a second guard behind the
service's `https://`-only rule. A cancelled or skipped occurrence is `STATUS:CANCELLED` with
`SUMMARY:Cancelled: <title>` (A11: Google's handling of the status in subscriptions is not
documented, so the title says it too). The UID is `meeting-<id>-<original local date>@<domain>`,
stable across moves; `SEQUENCE` and `DTSTAMP` come from the caller (the occurrence's change
count and last change instant), so the output is deterministic.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime

PRODID = "-//ulbi-project-group-12//tracker//EN"
CAL_NAME = "ulbi group 12"
UID_DOMAIN = "ulbi.soadap.com"
DESCRIPTION_MAX = 2000
LINE_LIMIT = 75
STATUSES = ("CONFIRMED", "CANCELLED")
CANCELLED_PREFIX = "Cancelled: "
ELLIPSIS = "\u2026"

# Every control character but the newlines (C0, DEL, C1 with NEL) and the Unicode line and
# paragraph separators, which some parsers split a line on (R1 IN-01).
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")


@dataclass(frozen=True)
class IcsEvent:
    uid: str
    dtstamp: datetime
    start: datetime
    end: datetime
    sequence: int
    summary: str
    description: str
    url: str | None
    status: str


def escape_text(value: str) -> str:
    """A TEXT property value (§3.3.11)."""
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = _CONTROL_RE.sub("", value)
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    """One content line folded at `LINE_LIMIT` octets (§3.1), UTF-8 safe."""
    out: list[str] = []
    current: list[str] = []
    size = 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > LINE_LIMIT:
            out.append("".join(current))
            current, size = [" "], 1  # a continuation line starts with one space
        current.append(ch)
        size += n
    out.append("".join(current))
    return "\r\n".join(out)


def format_utc(value: datetime) -> str:
    """`YYYYMMDDTHHMMSSZ` of an aware instant."""
    if value.tzinfo is None:
        raise ValueError("an ICS date-time needs a time zone")
    v = value.astimezone(UTC)
    return f"{v.year:04d}{v.month:02d}{v.day:02d}T{v.hour:02d}{v.minute:02d}{v.second:02d}Z"


def event_uid(meeting_id: int, occurrence_date: date) -> str:
    """`meeting-12-2026-11-12@ulbi.soadap.com`: the original local date, stable across moves."""
    return f"meeting-{meeting_id}-{occurrence_date.isoformat()}@{UID_DOMAIN}"


# Linear on any input (R1 WR-01): every pattern below fails in time proportional to the unit it
# tried, never to the rest of the line. A link's text and URL hold no bracket (and the URL no
# parenthesis or `<`), an emphasis span never crosses its own delimiter, and the quantifiers a
# failed match would otherwise retry are possessive, so a 10,000-character agenda of unclosed
# openers (`[a](` or `**a ` repeated) is a few milliseconds, not a quadratic scan per opener.
_FENCE_RE = re.compile(r"^[ \t]*(?:```|~~~).*$\n?", re.MULTILINE)
# A heading line is captured whole (greedy, no backtracking) and its closing `#`s are stripped in
# Python (R2 WR-01): a lazy capture with an optional closing group retried the rest of a run of
# spaces once per position, 0.5 s on one 10,000-character heading.
_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+([^\n]*)$", re.MULTILINE)
_CLOSING_HASHES_RE = re.compile(r"[ \t]#++$")
_QUOTE_RE = re.compile(r"^[ \t]{0,3}>[ \t]?", re.MULTILINE)
_LINK_RE = re.compile(r"!?\[([^\[\]\n]*+)\]\(\s*+<?([^()\[\]<>\s]++)>?(?:\s++\"[^\"\n]*+\")?\s*+\)")
_AUTOLINK_RE = re.compile(r"<((?:https?|mailto):[^<>\s]++)>")
_CODE_RE = re.compile(r"`([^`\n]++)`")
_STRONG_STAR_RE = re.compile(r"\*\*(?=\S)((?:[^*\n]|\*(?!\*))+?)(?<=\S)\*\*")
_STRONG_UNDER_RE = re.compile(r"__(?=\S)((?:[^_\n]|_(?!_))+?)(?<=\S)__")
_EM_STAR_RE = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])")
_EM_UNDER_RE = re.compile(r"(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])")
_STRIKE_RE = re.compile(r"~~(?=\S)((?:[^~\n]|~(?!~))+?)(?<=\S)~~")
_BLANK_RUN_RE = re.compile(r"\n{3,}")


def _heading(match: re.Match[str]) -> str:
    """The heading's text without its optional closing sequence (`## Title ##` is `Title`)."""
    text = match.group(1).rstrip(" \t")
    if text.endswith("#"):
        text = _CLOSING_HASHES_RE.sub("", text).rstrip(" \t")
    return text


def _link(match: re.Match[str]) -> str:
    text, url = match.group(1).strip(), match.group(2)
    return url if text in ("", url) else f"{text} ({url})"


def plain_text(md: str, limit: int = DESCRIPTION_MAX) -> str:
    """An agenda as plain text: Markdown emphasis, headings, quotes, code marks and link syntax
    dropped (a link keeps its text and its URL), cut to `limit` characters on a word with `…`."""
    text = md.replace("\r\n", "\n").replace("\r", "\n")
    text = _FENCE_RE.sub("", text)
    text = _CODE_RE.sub(r"\1", text)
    text = _LINK_RE.sub(_link, text)
    text = _AUTOLINK_RE.sub(r"\1", text)
    text = _HEADING_RE.sub(_heading, text)
    text = _QUOTE_RE.sub("", text)
    text = _STRONG_STAR_RE.sub(r"\1", text)
    text = _STRONG_UNDER_RE.sub(r"\1", text)
    text = _EM_STAR_RE.sub(r"\1", text)
    text = _EM_UNDER_RE.sub(r"\1", text)
    text = _STRIKE_RE.sub(r"\1", text)
    text = _BLANK_RUN_RE.sub("\n\n", text).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    space = max(cut.rfind(" "), cut.rfind("\n"))
    if space > 0:
        cut = cut[:space]
    return cut.rstrip() + ELLIPSIS


def _safe_url(url: str | None) -> str | None:
    if not url:
        return None
    for ch in url:
        if ch.isspace() or unicodedata.category(ch).startswith("C"):
            return None
    return url


def _event_lines(event: IcsEvent) -> list[str]:
    if event.status not in STATUSES:
        raise ValueError("status must be CONFIRMED or CANCELLED")
    if (
        isinstance(event.sequence, bool)
        or not isinstance(event.sequence, int)
        or event.sequence < 0
    ):
        raise ValueError("sequence must be a whole number from 0")
    summary = event.summary
    if event.status == "CANCELLED":
        summary = CANCELLED_PREFIX + summary
    lines = [
        "BEGIN:VEVENT",
        f"UID:{escape_text(event.uid)}",
        f"DTSTAMP:{format_utc(event.dtstamp)}",
        f"DTSTART:{format_utc(event.start)}",
        f"DTEND:{format_utc(event.end)}",
        f"SEQUENCE:{event.sequence}",
        f"SUMMARY:{escape_text(summary)}",
        f"DESCRIPTION:{escape_text(event.description)}",
    ]
    url = _safe_url(event.url)
    if url is not None:
        lines += [f"URL:{url}", f"LOCATION:{escape_text(url)}"]
    lines += [f"STATUS:{event.status}", "END:VEVENT"]
    return lines


def render_calendar(events: Iterable[IcsEvent]) -> str:
    """The whole VCALENDAR (D-27 header properties), CRLF endings, folded lines."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(CAL_NAME)}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]
    for event in events:
        lines += _event_lines(event)
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)
