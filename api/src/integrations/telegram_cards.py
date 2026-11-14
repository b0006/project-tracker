"""The text of the bot's answers to query commands (Phase 10, ADR 0028, D-08, D-09, D-10, D-24).
Pure: no I/O, nothing from the app but `telegram_format` and the command list, so the worker, the
query service and the tests share one renderer.

Answers are plain text: no parse mode, so nothing is escaped and no markup can be injected. But
every people-written string (a ticket title, a display name) goes through `safe`, so a title like
"ask @ivan" never pings anyone and "run /stop" never becomes a tappable command (D-24): `@` turns
into the full-width at sign (U+FF20), a `/` that starts a word into the full-width solidus
(U+FF0F), control and bidi characters are dropped and whitespace is folded. The bot's own copy (keys, statuses, usage and
help lines) is not passed through `safe`.

Lengths are measured in UTF-16 code units (`telegram_format.u16`) against the budget the caller
passes (`TELEGRAM_TEXT_BUDGET`); a cut never splits a surrogate pair.

The inputs are plain frozen dataclasses built by `telegram_query_service`, never ORM rows.

- `render_cards(views, notes=..., budget=...)`: the `/t` answer, one card per ticket separated by
  a blank line, then the note lines.
- `fit_lines(lines, budget)`: lines joined with newlines, within the budget.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .telegram_format import Line, cut_line, cut_words, u16

GENERIC_ERROR = "Something went wrong. Try again later."
# Rows one list answer shows at most (D-08).
LIST_CAP = 15
# A ticket title on a card, in characters at most.
CARD_TITLE_MAX = 200

DOT = " · "
# What `safe` puts in place of `@` and of a word-leading `/` (D-24).
FULLWIDTH_AT = "\N{FULLWIDTH COMMERCIAL AT}"
FULLWIDTH_SLASH = "\N{FULLWIDTH SOLIDUS}"

# C0 and C1 controls (but the ASCII whitespace `\t\n\v\f\r`, folded below) and the bidi
# controls: LRM, RLM, the embeddings and overrides U+202A..U+202E, the isolates U+2066..U+2069.
_CONTROLS = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
# A `/` that starts a word (not after a word character or another `/`) followed by what a bot
# command name starts with.
_COMMAND_SLASH = re.compile(r"(?<![\w/])/(?=[A-Za-z0-9_])")


def safe(text: str) -> str:
    """People-written `text` made inert for a plain-text message (D-24)."""
    text = _CONTROLS.sub("", text)
    text = text.replace("@", FULLWIDTH_AT)
    text = _COMMAND_SLASH.sub(FULLWIDTH_SLASH, text)
    return " ".join(text.split())


@dataclass(frozen=True)
class CardView:
    """The facts of one ticket card."""

    key: str
    title: str
    status: str
    area: str
    assignees: tuple[str, ...]
    link: str


def _card_lines(view: CardView) -> list[str]:
    lines = [
        f"{view.key}{DOT}{cut_words(safe(view.title), CARD_TITLE_MAX)}",
        f"{view.status}{DOT}{view.area}",
    ]
    names = [safe(name) for name in view.assignees]
    lines.append(f"Assignees: {', '.join(names)}" if names else "Unassigned")
    lines.append(view.link)
    return lines


def fit_lines(lines: list[str], budget: int) -> str:
    """`lines` joined with newlines, at most `budget` UTF-16 units: a line longer than the budget
    is cut (`telegram_format.cut_line`), and the lines that no longer fit are left out."""
    kept: list[str] = []
    used = 0
    for line in lines:
        for piece in cut_line(Line(line), budget):
            cost = u16(piece.text) + (1 if kept else 0)
            if used + cost > budget:
                return "\n".join(kept)
            kept.append(piece.text)
            used += cost
    return "\n".join(kept)


def _join(cards: list[list[str]], notes: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for card in cards:
        if out:
            out.append("")
        out.extend(card)
    if notes:
        if out:
            out.append("")
        out.extend(notes)
    return out


def render_cards(views: list[CardView], *, notes: tuple[str, ...] = (), budget: int) -> str:
    """The `/t` answer within `budget`: whole trailing cards go first, then lines are cut."""
    cards = [_card_lines(v) for v in views]
    while len(cards) > 1 and u16("\n".join(_join(cards, notes))) > budget:
        cards.pop()
    return fit_lines(_join(cards, notes), budget)
