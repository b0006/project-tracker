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

- `size_of(labels)`: a ticket's size, the first known `size:*` label (the UI's rule).
- `render_cards(views, notes=..., budget=...)`: the `/t` answer, one card per ticket separated by
  a blank line, then the note lines (a not-found key, the "up to 3" note). A card: the key and
  title; status, area and size; the assignees; phase and week (with the carry count); readiness
  (none for a closed ticket); how many open tickets it blocks; the PR; the stuck mark; the link.
  Never the body or the comments (D-10).
- `fit_lines(lines, budget)`: lines joined with newlines, within the budget.
- `help_text(scope, bot_username)`: the command list (`bot_commands.COMMANDS`). In the team chat
  the commands carry `@<bot>`, because with privacy mode on a group delivers a bare command only
  when this bot posted last; a linked private chat's list ends with how to disconnect.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.bot_commands import COMMANDS
from .telegram_format import Line, cut_line, cut_words, u16

GENERIC_ERROR = "Something went wrong. Try again later."
# Rows one list answer shows at most (D-08).
LIST_CAP = 15
# A ticket title on a card, in characters at most.
CARD_TITLE_MAX = 200

DOT = " · "
READY_MARK = "\N{CHECK MARK}"
WAITING_MARK = "\N{BALLOT X}"
STUCK_MARK = "\N{WARNING SIGN}"
# The carry mark of the week part: "Week 2026-W46 (carried ×2)".  # noqa: RUF003
TIMES = "\N{MULTIPLICATION SIGN}"

USAGE_T = "Usage: /t UL-123 (up to 3 tickets, e.g. /t UL-12 UL-15)"
MORE_REFS = "Up to 3 tickets at a time."

REVIEW_WORDS = {
    "review_required": "review needed",
    "approved": "approved",
    "changes_requested": "changes requested",
}
CI_WORDS = {"pending": "CI running", "success": "CI passing", "failure": "CI failing"}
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


# Mirrors `ui/src/shared/lib/tickets/difficulty.ts` (`DIFFICULTIES`, `difficultyOf`): keep both
# in sync.
SIZES = ("XS", "S", "M", "L", "XL")
SIZE_PREFIX = "size:"


def size_of(labels: list[str] | tuple[str, ...]) -> str | None:
    """The first known `size:*` label, case-insensitive; None when the ticket has none. As in
    `difficulty.ts`: the first five characters compared lower-cased with `size:`, then the rest
    trimmed and upper-cased."""
    for label in labels:
        if label[: len(SIZE_PREFIX)].lower() != SIZE_PREFIX:
            continue
        size = label[len(SIZE_PREFIX) :].strip().upper()
        if size in SIZES:
            return size
    return None


@dataclass(frozen=True)
class PrLine:
    """A ticket's PR summary (`github_service.pr_summaries`)."""

    state: str
    review: str
    ci: str
    count: int = 1


@dataclass(frozen=True)
class CardView:
    """The facts of one ticket card. `waiting` holds the key and status of each open need."""

    key: str
    title: str
    status: str
    area: str
    assignees: tuple[str, ...]
    link: str
    size: str | None = None
    phase_num: str | None = None
    week_key: str | None = None
    carry_count: int = 0
    closed: bool = False
    ready: bool = True
    waiting: tuple[tuple[str, str], ...] = ()
    blocks_open: int = 0
    pr: PrLine | None = None
    stuck_days: int | None = None
    stuck_blocker: bool = False


def not_found(key: str) -> str:
    return f"{key}: not found"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _place_line(view: CardView) -> str | None:
    parts = []
    if view.phase_num is not None:
        parts.append(f"Phase {view.phase_num}")
    if view.week_key is not None:
        week = f"Week {view.week_key}"
        if view.carry_count > 0:
            week += f" (carried {TIMES}{view.carry_count})"
        parts.append(week)
    return DOT.join(parts) or None


def _readiness_line(view: CardView) -> str | None:
    if view.closed:
        return None
    if view.ready or not view.waiting:
        return f"{READY_MARK} Ready"
    needs = ", ".join(f"{key} ({status})" for key, status in view.waiting)
    return f"{WAITING_MARK} Waiting for {needs}"


def _pr_line(pr: PrLine) -> str:
    parts = [pr.state]
    if pr.review in REVIEW_WORDS:
        parts.append(REVIEW_WORDS[pr.review])
    if pr.ci in CI_WORDS:
        parts.append(CI_WORDS[pr.ci])
    line = "PR: " + DOT.join(parts)
    if pr.count > 1:
        line += f" (+{pr.count - 1} more)"
    return line


def _stuck_line(view: CardView) -> str | None:
    if view.stuck_days is None and not view.stuck_blocker:
        return None
    head = f"{STUCK_MARK} Stuck"
    if view.stuck_days is not None:
        head += " " + _plural(view.stuck_days, "day")
    if view.stuck_blocker:
        head += DOT + "named in a daily blocker"
    return head


def _card_lines(view: CardView) -> list[str]:
    head = f"{view.status}{DOT}{view.area}"
    if view.size is not None:
        head += f"{DOT}size {view.size}"
    lines = [f"{view.key}{DOT}{cut_words(safe(view.title), CARD_TITLE_MAX)}", head]
    names = [safe(name) for name in view.assignees]
    lines.append(f"Assignees: {', '.join(names)}" if names else "Unassigned")
    optional = [
        _place_line(view),
        _readiness_line(view),
        f"Blocks {_plural(view.blocks_open, 'open ticket')}" if view.blocks_open > 0 else None,
        _pr_line(view.pr) if view.pr is not None else None,
        _stuck_line(view),
    ]
    lines.extend(line for line in optional if line is not None)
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


HELP_HEADER = "Ulbi Tracker commands (read-only):"
HELP_STOP = "Send /stop to disconnect."


def help_text(scope: str, bot_username: str | None) -> str:
    """The command list for the team chat (`scope` "team") or a linked private chat. The bot
    username is the cached, checked one (`[A-Za-z0-9_]`), so it is not passed through `safe`."""
    suffix = f"@{bot_username}" if scope == "team" and bot_username else ""
    lines = [HELP_HEADER]
    for spec in COMMANDS:
        command = f"/{spec.name}{suffix}" + (f" {spec.args}" if spec.args else "")
        lines.append(f"{command} \N{EM DASH} {spec.description}")
    if scope == "team":
        if bot_username:
            lines.append(f"If the bot doesn't answer a bare command, add @{bot_username} to it.")
    else:
        lines.append(HELP_STOP)
    return "\n".join(lines)
