"""The `**Зависимости.**` line of one ticket body, read for the dependency backfill (Phase 9 D-11,
D-13). Pure: no I/O and no service import.

The team wrote each ticket's dependencies into its body as one line, e.g.
`**Зависимости.** Нужны: UL-141, UL-142, UL-207 (лента). Разблокирует: UL-160.` The rule never
guesses: only the plain `UL-n` items of the needs clause become links, everything else is reported.

1. The anchor is a line that starts (after an optional `- ` or `* ` bullet) with the bold
   `**Зависимости.**`. The bare word elsewhere is not an anchor.
2. The needs clause starts at the first capitalised `Нужны`, `Нужна`, `Нужно` or `Нужен` at the
   start of the rest of the line or right after `. ` / `; `, colon optional, and ends at the first
   `.` followed by whitespace or the end of the line, outside parentheses, «» and backticks.
   Lower-case `нужен` is never an anchor. The regex alternative is `Нужн[ыао]|Нужен`: `Нужен` is
   not `Нужн` + `ен`.
3. The clause's head runs up to its first `;` outside parentheses; its items are split at the
   commas outside parentheses. An item is plain when, with its parentheticals removed, it is one
   or more `UL-n` keys joined by ` и ` or `/`. Only plain items' keys are needs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

ANCHOR = re.compile(r"^\s*(?:[-*]\s+)?\*\*Зависимости\.\*\*\s*(.*)$")
NEEDS = re.compile(r"(?:^|(?<=[.;]\s))(?:Нужн[ыао]|Нужен)(?=[\s:])\s*:?\s*")
UNBLOCKS = re.compile(r"(?:^|(?<=[.;]\s))Разблокирует\b\s*:?\s*")
EXPLICIT_NONE = re.compile(r"^(?:Ничего не ждёт|Ничего не нужно)")
# The boundaries of `report_format.TICKET_KEY_IN_TEXT`: no letter or digit right before the key
# and no digit right after it, so `UL-123` is ticket 123 and never 12. At most 9 digits, so a key
# is always a small number (a longer run is no ticket key at all).
KEY = re.compile(r"(?<![A-Za-z0-9])UL-([0-9]{1,9})(?![0-9])")
_PLAIN_PART = re.compile(r"UL-[0-9]{1,9}")
_JOINERS = re.compile(r"\s+и\s+|\s*/\s*")

# A finding's excerpt is at most this many characters.
EXCERPT_MAX = 160

_OPEN = "(«"
_CLOSE = ")»"


@dataclass(frozen=True)
class Finding:
    """One thing the parser reports instead of linking: a reason from the vocabulary in the
    module docstring, the keys it names (as ticket ids, suggestions only) and a short excerpt."""

    reason: str
    keys: list[int]
    text: str


@dataclass(frozen=True)
class ParsedLine:
    """What one body says. `needs` are the ids of the plain items (in order, deduplicated);
    `ambiguous` findings are never linked and want a person's look; `info` findings are notes."""

    needs: list[int] = field(default_factory=list)
    ambiguous: list[Finding] = field(default_factory=list)
    info: list[Finding] = field(default_factory=list)
    unblocks: list[int] = field(default_factory=list)
    unblock_ranges: list[str] = field(default_factory=list)
    clause: str | None = None


def keys_in(text: str) -> list[int]:
    """The ids of the `UL-n` keys in `text`, deduplicated in order."""
    return list(dict.fromkeys(int(m.group(1)) for m in KEY.finditer(text)))


def excerpt(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT_MAX else text[: EXCERPT_MAX - 1] + "…"


def sentence_end(text: str, start: int) -> int:
    """The index of the first `.` at or after `start` that ends a sentence (followed by whitespace
    or the end of the text) outside parentheses, «» and backticks; `len(text)` when none does."""
    depth = 0
    tick = False
    for i in range(start, len(text)):
        c = text[i]
        if c == "`":
            tick = not tick
        elif tick:
            continue
        elif c in _OPEN:
            depth += 1
        elif c in _CLOSE:
            depth = max(0, depth - 1)
        elif depth == 0 and c == "." and (i + 1 == len(text) or text[i + 1].isspace()):
            return i
    return len(text)


def split_top(text: str, sep: str) -> list[str]:
    """`text` split at every `sep` outside parentheses, «» and backticks."""
    parts: list[str] = []
    depth = 0
    tick = False
    cur: list[str] = []
    for c in text:
        if c == "`":
            tick = not tick
        elif not tick:
            if c in _OPEN:
                depth += 1
            elif c in _CLOSE:
                depth = max(0, depth - 1)
            elif c == sep and depth == 0:
                parts.append("".join(cur))
                cur = []
                continue
        cur.append(c)
    parts.append("".join(cur))
    return parts


def strip_parentheticals(text: str) -> tuple[str, str]:
    """`text` without its `(…)` groups (nested ones included), and the removed text."""
    kept: list[str] = []
    removed: list[str] = []
    depth = 0
    for c in text:
        if c == "(":
            depth += 1
        if depth:
            removed.append(c)
        else:
            kept.append(c)
        if c == ")" and depth:
            depth -= 1
            if not depth:
                removed.append(" ")
    return "".join(kept), "".join(removed)


def is_plain(item: str) -> bool:
    """True when `item`, its parentheticals removed, is one or more keys joined by ` и ` or `/`."""
    bare, _ = strip_parentheticals(item)
    parts = [p.strip() for p in _JOINERS.split(bare.strip())]
    return bool(parts) and all(_PLAIN_PART.fullmatch(p) for p in parts)


def anchor_lines(body_md: str | None) -> list[str]:
    """The rest of every `**Зависимости.**` line of the body, after the bold anchor."""
    out = []
    for line in (body_md or "").splitlines():
        m = ANCHOR.match(line)
        if m:
            out.append(m.group(1).strip())
    return out


def parse_body(body_md: str | None) -> ParsedLine:
    """Read one ticket body's dependency line (the rule in the module docstring)."""
    lines = anchor_lines(body_md)
    if not lines:
        return ParsedLine(info=[Finding("no_dependency_line", [], "")])
    if len(lines) > 1:
        keys = keys_in(" ".join(lines))
        return ParsedLine(
            ambiguous=[Finding("several_dependency_lines", keys, excerpt(" / ".join(lines)))]
        )
    rest = lines[0]
    info: list[Finding] = []
    ambiguous: list[Finding] = []
    if EXPLICIT_NONE.match(rest):
        info.append(Finding("explicit_none", [], excerpt(rest)))
    needs: list[int] = []
    clause: str | None = None
    m = NEEDS.search(rest)
    if m is not None:
        end = sentence_end(rest, m.end())
        clause = rest[m.end() : end]
        head = split_top(clause, ";")[0]
        for raw in split_top(head, ","):
            item = raw.strip()
            if not item:
                continue
            if is_plain(item):
                needs.extend(keys_in(strip_parentheticals(item)[0]))
            else:
                ambiguous.append(Finding("prose_item", keys_in(item), excerpt(item)))
    unblocks: list[int] = []
    u = UNBLOCKS.search(rest)
    if u is not None:
        unblocks = keys_in(rest[u.end() : sentence_end(rest, u.end())])
    return ParsedLine(
        needs=list(dict.fromkeys(needs)),
        ambiguous=ambiguous,
        info=info,
        unblocks=unblocks,
        clause=clause,
    )
