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
   or more `UL-n` keys joined by ` и ` or `/`, and the whole item, its parentheticals included,
   has no hedge word and no range. Only plain items' keys are needs.
4. `Разблокирует` (colon optional) starts the unblocks sentence. Its keys are claims the backfill
   cross-checks against the needs, never links; ranges (`UL-6…UL-12`, an en or em dash between two keys,
   `UL-6-UL-12`) are kept as text and never expanded.

Reasons (a stable vocabulary; the report groups by them):

- info (a note, nothing to do): `no_dependency_line` (the body has no anchor), `explicit_none`
  (`Ничего не ждёт` / `Ничего не нужно`), `key_in_parentheses` (a key inside a plain item's
  parentheses, as UL-183 in UL-186's `UL-185 (… UL-183)`: UL-183 is not a need),
  `mentioned_elsewhere` (keys in other sentences of the line, outside the needs clause and the
  unblocks sentence).
- ambiguous (never linked; the keys are suggestions for a person): `several_dependency_lines`
  (two or more anchors: nothing is read), `no_needs_clause` (an anchor line with no capitalised
  needs word that is not an explicit none), `keys_after_semicolon` (keys in the needs clause after
  its first `;`), `hedged_item` (an item with `или`, `либо`, `если`, `желател…`, `лучше`,
  `по роадмапу`, `опционал…`, `необязательн…`, `по/при возможности`, `вместо`, `взамен`,
  `альтернатив…`, a negation `не`, `без` or `кроме`, or a range, anywhere in the item, its
  parentheses included, but not inside «» or backticks, which quote a name; the suggestion names
  every key of the item), `no_key_item` (an item with
  no key), `prose_item` (keys with words around them), `keys_after_abbreviation` (a `.` after an
  abbreviation such as `т. д.` or `см.` cuts the needs clause there; the keys from the
  abbreviation to the real sentence end are suggestions).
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
RANGE = re.compile(r"UL-[0-9]{1,9}\s*(?:\u2026|\u2013|\u2014|-|\.\.\.?)\s*UL-[0-9]{1,9}(?![0-9])")
# Words that make an item a judgement call (D-13: never guess). They are looked for in the whole
# item, its parentheses included: `UL-7 (опционально)`, `UL-7 (или UL-9)` and
# `UL-7 (не обязательно)` are hedged, never plain. `или`, `либо`, `вместо`, `взамен` and
# `альтернатив…` also catch a key in the parentheses named as an alternative.
HEDGES = re.compile(
    r"\b(?:или|либо|если|желател\w*|лучше|по роадмапу|опционал\w*|необязательн\w*|"
    r"по возможности|при возможности|вместо|взамен|альтернатив\w*|не|без|кроме)\b",
    re.IGNORECASE,
)
# An abbreviation right before a `.` (`т. д.`, `см.`): that `.` ends no sentence. One lower-case
# Cyrillic letter, or a short word from the list, as a whole word; `т.д.` and `т. д.` are one
# abbreviation.
_ABBR = r"(?:[а-яё]|см|ср|др|пр|стр|напр|рис|табл|гл|прим)"  # noqa: RUF001
ABBREVIATION = re.compile(rf"(?<![А-Яа-яЁёA-Za-z0-9])(?:{_ABBR}\.\s?)*{_ABBR}$")  # noqa: RUF001
# A quoted name (in «» or backticks) is a name, not a hedge: the hedge check skips it.
_QUOTED = re.compile(r"«[^»]*»|`[^`]*`")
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
    `need_items` maps each need to the item that named it, as written (its note in parentheses
    included), so the report shows a reviewer what each link rests on; `ambiguous` findings are
    never linked and want a person's look; `info` findings are notes."""

    needs: list[int] = field(default_factory=list)
    need_items: dict[int, str] = field(default_factory=dict)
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


def _abbreviation_cut(text: str, start: int, end: int, stop: int | None) -> tuple[int | None, int]:
    """When the `.` at `end` closes an abbreviation (`т. д.`, `см.`), the abbreviation's start and
    the real sentence end after it (never past `stop`, the unblocks sentence); else `(None, end)`.
    """
    if end >= len(text) or text[end] != ".":
        return None, end
    m = ABBREVIATION.search(text, start, end)
    if m is None:
        return None, end
    cut = m.start()
    while end < len(text) and text[end] == "." and ABBREVIATION.search(text, start, end):
        end = sentence_end(text, end + 1)
    if stop is not None and cut < stop < end:
        end = stop
    return cut, end


def _blank(text: str, start: int, end: int) -> str:
    """`text` with `[start, end)` replaced by spaces (positions kept)."""
    return text[:start] + " " * (end - start) + text[end:]


def _classify_item(
    item: str,
    needs: list[int],
    ambiguous: list[Finding],
    info: list[Finding],
    need_items: dict[int, str],
) -> None:
    """Put one item of the needs head where it belongs: a plain item's keys into `needs`, any
    other item into `ambiguous` with its keys as suggestions. The hedge check reads the whole item,
    parentheses included, before an item counts as plain (CR-01): a hedged item's suggestion names
    every key of the item, the ones in its parentheses too (`UL-7 (или UL-9)` suggests both).
    Otherwise keys inside an item's parentheses are never needs (`key_in_parentheses`)."""
    bare, removed = strip_parentheticals(item)
    keys = keys_in(bare)
    hedged = bool(HEDGES.search(_QUOTED.sub(" ", item)) or RANGE.search(item))
    if is_plain(item) and not hedged:
        needs.extend(keys)
        for k in keys:
            need_items.setdefault(k, excerpt(item))
    elif hedged and keys_in(item):
        keys = keys_in(bare + " " + removed)
        ambiguous.append(Finding("hedged_item", keys, excerpt(item)))
    elif not keys:
        ambiguous.append(Finding("no_key_item", [], excerpt(item)))
    else:
        ambiguous.append(Finding("prose_item", keys, excerpt(item)))
    in_parens = [k for k in keys_in(removed) if k not in keys]
    if in_parens:
        info.append(Finding("key_in_parentheses", in_parens, excerpt(item)))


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
    need_items: dict[int, str] = {}
    clause: str | None = None
    masked = rest  # the line with the needs clause and the unblocks sentence blanked out
    u = UNBLOCKS.search(rest)
    u_end = sentence_end(rest, u.end()) if u is not None else len(rest)
    m = NEEDS.search(rest)
    if m is not None:
        end = sentence_end(rest, m.end())
        if u is not None and m.end() <= u.start() < end:
            end = u.start()  # `Нужны: UL-1; Разблокирует: UL-2.`: the claim is not a need
        cut, end = _abbreviation_cut(rest, m.end(), end, u.start() if u is not None else None)
        if cut is not None:
            # `Нужны: UL-7, т. д. UL-8.`: the clause stops before the abbreviation; the keys
            # from there to the real sentence end are suggestions, never links (IN-04).
            after = rest[cut:end]
            if keys_in(after):
                ambiguous.append(Finding("keys_after_abbreviation", keys_in(after), excerpt(after)))
        clause = rest[m.end() : cut if cut is not None else end].rstrip(" ,;")
        if cut is not None:
            clause = re.sub(r"\s+и$", "", clause)  # `UL-7 и т. д.`: the `и` joins nothing
        head, *tails = split_top(clause, ";")
        for raw in split_top(head, ","):
            item = raw.strip()
            if item:
                _classify_item(item, needs, ambiguous, info, need_items)
        tail = ";".join(tails).strip()
        if keys_in(tail):
            ambiguous.append(Finding("keys_after_semicolon", keys_in(tail), excerpt(tail)))
        masked = _blank(masked, m.start(), end)
    unblocks: list[int] = []
    ranges: list[str] = []
    if u is not None:
        part = rest[u.end() : u_end]
        ranges = [r.group(0) for r in RANGE.finditer(part)]
        unblocks = keys_in(RANGE.sub(" ", part))
        masked = _blank(masked, u.start(), u_end)
    elsewhere = keys_in(masked)
    if m is None and not EXPLICIT_NONE.match(rest):
        ambiguous.append(Finding("no_needs_clause", elsewhere, excerpt(rest)))
    elif elsewhere:
        info.append(Finding("mentioned_elsewhere", elsewhere, excerpt(masked)))
    return ParsedLine(
        needs=list(dict.fromkeys(needs)),
        need_items=need_items,
        ambiguous=ambiguous,
        info=info,
        unblocks=unblocks,
        unblock_ranges=ranges,
        clause=clause,
    )
