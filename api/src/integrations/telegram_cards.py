"""The text of the bot's answers to query commands (Phase 10, ADR 0028, D-08, D-09, D-10, D-24).
Pure: no I/O, nothing from the app but `telegram_format`, the command list and the one ticket key
rule (`core/report_format.find_ticket_keys`, `core/ticket_keys`), so the worker, the query
service and the tests share one renderer.

Answers are plain text: no parse mode, so nothing is escaped and no markup can be injected. But
every people-written string (a ticket title, a display name) goes through `safe`, so a title like
"ask @ivan" never pings anyone and "run /stop" never becomes a tappable command (D-24): `@` turns
into the full-width at sign (U+FF20), a `/` that starts a word into the full-width solidus
(U+FF0F), control, bidi and hidden format characters are dropped (the zero-width joiner and
non-joiner stay) and whitespace is folded. The bot's own copy (keys, statuses, usage and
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
- `fit_text(lines, budget)`: lines joined with newlines, within the budget (the card's fitter).
- `fit_lines(header, rows, cap=, link=, budget=)` / `fit_sections(...)`: a list answer (D-08):
  the header, at most `cap` rows while they fit the budget, then `…and N more → <link>` when
  rows were left out, else the bare link. Section headings (a status, "Blocked") are not rows.
- `render_who`, `render_stuck`, `render_review`, `render_daily`, `render_week`, `render_free`,
  `render_blocked`: the team answers (D-04, D-11), from the Team, Cycles and Daily pages' read
  models. No per-person count, score or ranking, and never a daily's Progress or Help text.
- `render_me`: one person's week and reviews; their mentions and report status only in a private
  chat (the service leaves them None for the team chat, D-11).
- `render_phase`, `render_roadmap`, `render_tz`, `render_find`: the plan answers (D-11, D-21).
  `/find` lists tickets only, each row with its own link, and never shows the query.
- `render_meetings`: the coming meetings (D-11, D-23); the times arrive worded by the service, so
  this module needs no zone rule. Never a call link, a doc or notes path, an RSVP or an id.
- `help_text(scope, bot_username)`: the command list (`bot_commands.COMMANDS`). In the team chat
  the commands carry `@<bot>`, because with privacy mode on a group delivers a bare command only
  when this bot posted last; a linked private chat's list ends with how to disconnect.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..core.bot_commands import COMMANDS
from ..core.report_format import find_ticket_keys
from ..core.ticket_keys import _MAX_ID, format_ticket_key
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

# C0 and C1 controls (but the ASCII whitespace `\t\n\v\f\r`, folded below), the bidi
# controls (the Arabic letter mark U+061C, LRM, RLM, the embeddings and overrides
# U+202A..U+202E, the isolates U+2066..U+2069) and the hidden format characters: the zero-width
# space U+200B, the word joiner and invisible operators U+2060..U+2064, the BOM U+FEFF and the
# interlinear annotation marks U+FFF9..U+FFFB. The same set the meeting-title rule refuses
# (`meeting_service._TITLE_HIDDEN`, review IN-01); the zero-width joiner and non-joiner
# (U+200C, U+200D) stay, as there, since emoji and some scripts need them.
_CONTROLS = re.compile(
    "[\x00-\x08\x0e-\x1f\x7f-\x9f\u061c\u200b\u200e\u200f\u202a-\u202e"
    "\u2060-\u2064\u2066-\u2069\ufeff\ufff9-\ufffb]"
)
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


def fit_text(lines: list[str], budget: int) -> str:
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
    return fit_text(_join(cards, notes), budget)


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


# ── List answers (D-08, D-11) ────────────────────────────────────────────────

# A ticket or PR title in a list row, in characters at most.
TITLE_IN_LIST = 60
UNASSIGNED = "Unassigned"


def more_line(n: int, link: str) -> str:
    """The closing line of a cut list (D-08)."""
    return f"…and {n} more → {link}"


@dataclass(frozen=True)
class Section:
    """Rows under an optional heading (a status, "Blocked"). The heading is shown only above a
    shown row and is not a row: it does not count toward the cap."""

    heading: str | None
    rows: tuple[str, ...]


def fit_sections(
    header: str, sections: Sequence[Section], *, cap: int, link: str, budget: int
) -> str:
    """`header`, then the sections' rows while fewer than `cap` are shown and the text plus a
    closing line still fits `budget` UTF-16 units, then `…and N more → <link>` (N = the rows
    left out) or the bare `link`. A first row longer than the room is cut
    (`telegram_format.cut_line`). The result never passes the budget."""
    total = sum(len(s.rows) for s in sections)
    # The longest closing line this answer can end with, reserved while rows are added.
    reserve = 1 + max(u16(link), u16(more_line(total, link)))
    lines = [header] if header else []
    used = u16("\n".join(lines))
    shown = 0
    full = False
    for section in sections:
        heading_due = section.heading is not None
        for row in section.rows:
            if shown >= cap:
                full = True
                break
            extra = [section.heading] if heading_due and section.heading is not None else []
            cost = sum(u16(x) + 1 for x in [*extra, row]) - (0 if lines else 1)
            if used + cost + reserve > budget:
                room = budget - reserve - used - sum(u16(x) + 1 for x in extra) - 1
                if shown > 0 or room <= 0:
                    full = True
                    break
                row = cut_line(Line(row), room)[0].text
                cost = sum(u16(x) + 1 for x in [*extra, row]) - (0 if lines else 1)
            lines.extend([*extra, row])
            used += cost
            shown += 1
            heading_due = False
        if full:
            break
    left = total - shown
    lines.append(more_line(left, link) if left else link)
    return fit_text(lines, budget)


def fit_lines(header: str, rows: Sequence[str], *, cap: int, link: str, budget: int) -> str:
    """A one-section list answer: see `fit_sections`."""
    return fit_sections(header, [Section(None, tuple(rows))], cap=cap, link=link, budget=budget)


def empty_answer(sentence: str, link: str) -> str:
    """An empty list: one plain sentence and the page link (D-08)."""
    return f"{sentence}\n{link}"


@dataclass(frozen=True)
class TicketRef:
    key: str
    title: str
    status: str


def short(ref: TicketRef) -> str:
    """`UL-1 <title>`, the title made inert and cut for a list row."""
    return f"{ref.key} {cut_words(safe(ref.title), TITLE_IN_LIST)}"


def _names(names: Sequence[str]) -> str:
    return ", ".join(safe(n) for n in names) if names else UNASSIGNED


@dataclass(frozen=True)
class PersonLine:
    """One person of `/who` (the Team page's row): the tickets, never a count (D-11)."""

    name: str
    current: tuple[TicketRef, ...] = ()
    in_review: tuple[TicketRef, ...] = ()
    blocked: tuple[TicketRef, ...] = ()
    free: bool = False
    next: TicketRef | None = None


def _who_row(person: PersonLine) -> str:
    parts: list[str] = []
    if person.current:
        parts.append(", ".join(f"{short(r)} ({r.status})" for r in person.current))
    if person.in_review:
        parts.append("in review " + ", ".join(short(r) for r in person.in_review))
    if person.blocked:
        parts.append("blocked " + ", ".join(short(r) for r in person.blocked))
    if person.free:
        parts.append("free" + (f"{DOT}next {short(person.next)}" if person.next else ""))
    return f"{safe(person.name)}: " + ("; ".join(parts) or "nothing in progress")


def render_who(week_key: str, people: Sequence[PersonLine], *, link: str, budget: int) -> str:
    """`/who` (D-11): one row per person in the Team page's order, at most `LIST_CAP` people."""
    return fit_lines(
        f"Who's on what{DOT}Week {week_key}",
        [_who_row(p) for p in people],
        cap=LIST_CAP,
        link=link,
        budget=budget,
    )


# A daily's Blocker in `/daily`, in characters at most (D-04), before the keys the cut lost.
BLOCKER_MAX = 120
# The ticket keys a cut Blocker lost that its line names again, at most (D-04: keys kept).
BLOCKER_KEYS_MAX = 5
# The "Not posted yet" names line of `/daily`, in characters at most.
MISSING_MAX = 600


@dataclass(frozen=True)
class StuckLine:
    """One row of `/stuck` (`team_status.stuck`): `days` only when stuck by age, the daily
    blocker's author and day (`YYYY-MM-DD`) when named in one."""

    ref: TicketRef
    days: int | None = None
    blocker_by: str | None = None
    blocker_day: str | None = None
    assignees: tuple[str, ...] = ()


def _stuck_row(line: StuckLine) -> str:
    parts = [short(line.ref), line.ref.status]
    if line.days is not None:
        parts.append("stuck " + _plural(line.days, "day"))
    if line.blocker_by is not None:
        parts.append(f"daily blocker ({safe(line.blocker_by)}, {line.blocker_day})")
    parts.append(_names(line.assignees))
    return DOT.join(parts)


def render_stuck(lines: Sequence[StuckLine], *, link: str, budget: int) -> str:
    """`/stuck` (D-11): the Team page's stuck list in its order, with the days and the reasons."""
    if not lines:
        return empty_answer("Nothing is stuck.", link)
    return fit_lines(
        "Stuck tickets", [_stuck_row(x) for x in lines], cap=LIST_CAP, link=link, budget=budget
    )


@dataclass(frozen=True)
class PrRow:
    """A PR waiting for review: its ticket keys, title, author (name, else the login) and the
    review and CI states. Never the PR number, repo or URL."""

    keys: tuple[str, ...]
    title: str | None
    author: str | None
    review: str
    ci: str


@dataclass(frozen=True)
class ReviewView:
    """The team's review queue (`team_status.wip.review`) and `prs_waiting_review`."""

    count: int
    limit: int
    full: bool
    over: bool
    prs: tuple[PrRow, ...] = ()


def _review_row(pr: PrRow) -> str:
    title = cut_words(safe(pr.title), TITLE_IN_LIST) if pr.title and pr.title.strip() else ""
    parts = [
        ", ".join(pr.keys),
        title or "(no title)",
        safe(pr.author) if pr.author else "unknown author",
    ]
    if pr.review in REVIEW_WORDS:
        parts.append(REVIEW_WORDS[pr.review])
    if pr.ci in CI_WORDS:
        parts.append(CI_WORDS[pr.ci])
    return DOT.join(parts)


def render_review(view: ReviewView, *, link: str, budget: int) -> str:
    """`/review` (D-11): the queue against its limit, as the Team page words it, then the PRs."""
    header = f"Review queue: {view.count} of {view.limit}"
    if view.over:
        header += f"{DOT}over the limit"
    elif view.full:
        header += f"{DOT}full"
    if not view.prs:
        return f"{header}\nNo PRs waiting for review.\n{link}"
    return fit_lines(
        header, [_review_row(pr) for pr in view.prs], cap=LIST_CAP, link=link, budget=budget
    )


@dataclass(frozen=True)
class DailyView:
    """Today's daily (D-04): the team's posted of expected, who has not posted and each
    non-empty Blocker as `(name, text)`. Never the Progress or Help text."""

    day: str
    posted: int
    expected: int
    missing: tuple[str, ...] = ()
    blockers: tuple[tuple[str, str], ...] = ()


def _blocker(text: str) -> str:
    """A Blocker cut to `BLOCKER_MAX`, then the ticket keys the cut left out in parentheses
    (D-04: the keys are kept; review WR-02), at most `BLOCKER_KEYS_MAX` of them. Keys come from
    the one key rule, `report_format.find_ticket_keys`, in first-appearance order."""
    flat = safe(text)
    cut = cut_words(flat, BLOCKER_MAX)
    if cut == flat:
        return cut
    kept = set(find_ticket_keys(cut))
    lost = [format_ticket_key(n) for n in find_ticket_keys(flat) if n not in kept and n <= _MAX_ID]
    if not lost:
        return cut
    more = ", …" if len(lost) > BLOCKER_KEYS_MAX else ""
    return f"{cut} ({', '.join(lost[:BLOCKER_KEYS_MAX])}{more})"


def render_daily(view: DailyView, *, link: str, budget: int) -> str:
    """`/daily` (D-04): one cut line per Blocker (with the keys the cut lost), under a
    "Blockers:" heading when any."""
    header = [f"Daily{DOT}{view.day}{DOT}posted {view.posted} of {view.expected}"]
    if view.missing:
        names = ", ".join(safe(n) for n in view.missing)
        header.append("Not posted yet: " + cut_words(names, MISSING_MAX))
    rows = tuple(f"{safe(name)}: {_blocker(text)}" for name, text in view.blockers)
    return fit_sections(
        "\n".join(header), [Section("Blockers:", rows)], cap=LIST_CAP, link=link, budget=budget
    )


# The `/week` groups, in this order (D-11): every open status, so the listed rows and the
# header's total agree (a week may hold a BACKLOG or IDEA ticket: planning takes any open one,
# and a planned ticket can move back; review WR-03). DONE is counted in the header only, and
# WONTFIX nowhere (`cycle_progress` leaves it out of the total).
WEEK_GROUPS = ("IN_PROGRESS", "IN_REVIEW", "BLOCKED", "TODO", "BACKLOG", "IDEA")


@dataclass(frozen=True)
class WeekRow:
    ref: TicketRef
    assignees: tuple[str, ...] = ()


@dataclass(frozen=True)
class WeekView:
    """The active cycle (`cycle_progress` and its tickets by status, `WEEK_GROUPS` order)."""

    key: str
    done: int
    total: int
    groups: tuple[tuple[str, tuple[WeekRow, ...]], ...] = ()


def render_week(view: WeekView, *, link: str, budget: int) -> str:
    """`/week` (D-11): `Week <key> · D of T done`, then the open tickets under their status."""
    header = f"Week {view.key}{DOT}{view.done} of {view.total} done"
    sections = [
        Section(status, tuple(f"{short(r.ref)}{DOT}{_names(r.assignees)}" for r in rows))
        for status, rows in view.groups
        if rows
    ]
    if not sections:
        return f"{header}\nNo open tickets this week.\n{link}"
    return fit_sections(header, sections, cap=LIST_CAP, link=link, budget=budget)


def _waits(blocked_by: Sequence[str]) -> str:
    return "waits for " + ", ".join(blocked_by)


@dataclass(frozen=True)
class FreeRow:
    """An unassigned open ticket of the week with its size and readiness (`row_summaries`)."""

    ref: TicketRef
    size: str | None = None
    ready: bool = True
    blocked_by: tuple[str, ...] = ()


def _free_row(row: FreeRow) -> str:
    parts = [short(row.ref)]
    if row.size is not None:
        parts.append(f"size {row.size}")
    ready = row.ready or not row.blocked_by
    parts.append(f"{READY_MARK} ready" if ready else f"{WAITING_MARK} {_waits(row.blocked_by)}")
    return DOT.join(parts)


def render_free(week_key: str, rows: Sequence[FreeRow], *, link: str, budget: int) -> str:
    """`/free` (D-11): read-only, in the order given (ready first)."""
    if not rows:
        return empty_answer("No unassigned tickets this week.", link)
    return fit_lines(
        f"Unassigned tickets{DOT}Week {week_key}",
        [_free_row(r) for r in rows],
        cap=LIST_CAP,
        link=link,
        budget=budget,
    )


@dataclass(frozen=True)
class BlockedRow:
    ref: TicketRef
    assignees: tuple[str, ...] = ()
    blocked_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class BlockedView:
    """The week's BLOCKED tickets, then its other open tickets that are not ready."""

    week_key: str
    blocked: tuple[BlockedRow, ...] = ()
    waiting: tuple[BlockedRow, ...] = ()


def render_blocked(view: BlockedView, *, link: str, budget: int) -> str:
    """`/blocked` (D-11): two sections; a ticket appears once."""
    if not view.blocked and not view.waiting:
        return empty_answer("Nothing is blocked this week.", link)
    blocked = tuple(
        DOT.join(
            [short(r.ref), _names(r.assignees)] + ([_waits(r.blocked_by)] if r.blocked_by else [])
        )
        for r in view.blocked
    )
    waiting = tuple(
        DOT.join([short(r.ref), r.ref.status, _waits(r.blocked_by)]) for r in view.waiting
    )
    return fit_sections(
        f"Blocked and waiting{DOT}Week {view.week_key}",
        [Section("Blocked", blocked), Section("Waiting on other tickets", waiting)],
        cap=LIST_CAP,
        link=link,
        budget=budget,
    )


# ── Meetings (D-11, D-23) ────────────────────────────────────────────────────

# Occurrences `/meetings` lists at most, and the days it looks ahead.
MEETINGS_CAP = 10
MEETINGS_DAYS = 7
NO_MEETINGS = f"No meetings in the next {MEETINGS_DAYS} days."


@dataclass(frozen=True)
class MeetingRow:
    """One coming occurrence: `when` is worded by the service (`core/meeting_time`), ready to
    show; the title is people-written. Never a call link, a doc or notes path, an RSVP or an
    id."""

    when: str
    title: str


def render_meetings(rows: Sequence[MeetingRow], *, header: str, link: str, budget: int) -> str:
    """`/meetings` (D-11): `<when> · <title>` per occurrence, in start order, at most
    `MEETINGS_CAP`."""
    if not rows:
        return empty_answer(NO_MEETINGS, link)
    return fit_lines(
        header,
        [f"{r.when}{DOT}{cut_words(safe(r.title), TITLE_IN_LIST)}" for r in rows],
        cap=MEETINGS_CAP,
        link=link,
        budget=budget,
    )


# ── /me (D-11) ───────────────────────────────────────────────────────────────

LINK_TO_USE_ME = "Link Telegram in Settings to use /me."
NOTHING_THIS_WEEK = "Nothing assigned to you this week."
REPORT_WORDS = {
    "not_started": "not started",
    "draft": "draft",
    "submitted": "submitted",
    "edited_after_submit": "edited after submit",
}


@dataclass(frozen=True)
class MeView:
    """One person's My work (`team_query_service.my_work`): this week's tickets by status, the
    PRs waiting for their review, and only in a private chat their unread mentions (ticket key
    and title, never the comment) and the Friday report status. `mentions` and `report` are None
    when not shown (the team chat)."""

    name: str
    week_key: str
    groups: tuple[tuple[str, tuple[TicketRef, ...]], ...] = ()
    reviews: tuple[PrRow, ...] = ()
    mentions: tuple[TicketRef, ...] | None = None
    report: str | None = None


def _my_review_row(pr: PrRow) -> str:
    title = cut_words(safe(pr.title), TITLE_IN_LIST) if pr.title and pr.title.strip() else ""
    author = safe(pr.author) if pr.author else "unknown author"
    return DOT.join([", ".join(pr.keys), title or "(no title)", author])


def render_me(view: MeView, *, link: str, budget: int) -> str:
    """`/me` (D-11): `<name> · Week <key>`, the report status (private only), then the week's
    tickets under their status, the reviews and the mentions (private only)."""
    header = [f"{safe(view.name)}{DOT}Week {view.week_key}"]
    if view.report is not None:
        header.append("Friday report: " + REPORT_WORDS.get(view.report, view.report))
    groups = [(status, rows) for status, rows in view.groups if rows]
    if not groups:
        header.append(NOTHING_THIS_WEEK)
    sections = [Section(status, tuple(short(r) for r in rows)) for status, rows in groups]
    sections.append(
        Section("Reviews waiting for you:", tuple(_my_review_row(pr) for pr in view.reviews))
    )
    if view.mentions is not None:
        sections.append(Section("Mentions:", tuple(short(r) for r in view.mentions)))
    return fit_sections("\n".join(header), sections, cap=LIST_CAP, link=link, budget=budget)


# ── /phase, /roadmap, /tz, /find (D-11, D-21) ────────────────────────────────

USAGE_PHASE = "Usage: /phase 9"


def phase_not_found(num: str) -> str:
    """`num` is a number `phase_nums.normalise_num` accepted (digits and dots only)."""
    return f"Phase {num}: not found"


@dataclass(frozen=True)
class PhaseCard:
    """One roadmap phase (`roadmap_service.detail` and `dependency_service.phase_graph`): `done`
    of `total` tickets (WONTFIX not counted), `ready` and `blocked` among its open tickets, the
    phase numbers it depends on and blocks."""

    num: str
    title: str
    status: str
    done: int
    total: int
    ready: int
    blocked: int
    depends_on: tuple[str, ...]
    blocks: tuple[str, ...]
    link: str


def render_phase(card: PhaseCard) -> str:
    """`/phase 9` (D-11): the number and title, the status and progress, readiness (when it has
    open tickets), the dependencies (the parts it has) and the link."""
    lines = [
        f"Phase {card.num}{DOT}{cut_words(safe(card.title), CARD_TITLE_MAX)}",
        f"{card.status}{DOT}{card.done} of {card.total} tickets done",
    ]
    if card.ready or card.blocked:
        lines.append(f"Ready to start: {card.ready}{DOT}Blocked: {card.blocked}")
    links = []
    if card.depends_on:
        links.append("Depends on: " + ", ".join(card.depends_on))
    if card.blocks:
        links.append("Blocks: " + ", ".join(card.blocks))
    if links:
        lines.append(DOT.join(links))
    lines.append(card.link)
    return "\n".join(lines)


@dataclass(frozen=True)
class RoadmapRow:
    """An open numbered phase (`roadmap_service.overview().open`)."""

    num: str
    title: str
    status: str
    done: int
    total: int


def render_roadmap(rows: Sequence[RoadmapRow], *, open_count: int, link: str, budget: int) -> str:
    """`/roadmap` (D-11): the open numbered phases in number order, at most `LIST_CAP`; the
    backlog is never listed."""
    if not rows:
        return empty_answer("No open phases.", link)
    return fit_lines(
        f"Roadmap{DOT}{open_count} open phase{'' if open_count == 1 else 's'}",
        [
            DOT.join(
                [
                    f"Phase {r.num}",
                    cut_words(safe(r.title), TITLE_IN_LIST),
                    r.status,
                    f"{r.done} of {r.total} done",
                ]
            )
            for r in rows
        ],
        cap=LIST_CAP,
        link=link,
        budget=budget,
    )


# The spec's name as the team writes it (Cyrillic "ТЗ").
TZ_NAME = "\N{CYRILLIC CAPITAL LETTER TE}\N{CYRILLIC CAPITAL LETTER ZE}"


def render_tz(done_pct: int, linked_pct: int, uncovered: int, *, link: str) -> str:
    """`/tz` (D-11): the coverage of the required items, as the ТЗ page's tiles say it."""
    items = "1 item" if uncovered == 1 else f"{uncovered} items"
    return (
        f"{TZ_NAME} coverage (required items): Covered {done_pct}%{DOT}Planned {linked_pct}%"
        f"{DOT}{items} without a ticket\n{link}"
    )


# Tickets `/find` lists at most; the query's length in characters, after trimming.
FIND_CAP = 10
FIND_MIN = 2
FIND_MAX = 100
USAGE_FIND = f"Usage: /find text ({FIND_MIN} to {FIND_MAX} characters)"
FIND_MORE = "More matches: narrow the search."
NO_TICKETS_FOUND = "No tickets found."


@dataclass(frozen=True)
class FindRow:
    """A ticket `/find` matched. Each row carries its own link: the tracker has no all-tickets
    search page (its `?q=` lists filter by view), so there is no search link (D-21)."""

    key: str
    status: str
    title: str
    link: str


def render_find(rows: Sequence[FindRow], *, more: bool, budget: int) -> str:
    """`/find text` (D-11, D-21): `UL-n · STATUS · <title> → <link>` per ticket, best match
    first, then `FIND_MORE` when more matched. The query itself is never shown."""
    if not rows:
        return NO_TICKETS_FOUND
    lines = [
        f"{r.key}{DOT}{r.status}{DOT}{cut_words(safe(r.title), TITLE_IN_LIST)} → {r.link}"
        for r in rows[:FIND_CAP]
    ]
    if more:
        tail = [FIND_MORE]
        while lines and u16("\n".join(lines + tail)) > budget:
            lines.pop()
        return fit_text(lines + tail, budget)
    return fit_text(lines, budget)
