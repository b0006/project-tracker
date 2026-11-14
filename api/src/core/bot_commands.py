"""The bot's query commands (Phase 10, ADR 0028, D-01, D-10): the one parser of what a teammate
types to the bot in the team chat or a linked private chat. Pure: no I/O and no service import.

Group privacy mode stays on, so in a group Telegram delivers `/cmd@this_bot` reliably and a bare
`/cmd` only when this bot was the last one to post; the help text teaches the `@bot` form.

- `parse(text, bot_username=...)`: a message that starts with `/name`, an optional `@target` and
  the arguments. ASCII only (`[A-Za-z0-9_]`, never `\\w`, which would take any Unicode letter or
  digit). A target that is not this bot (compared case-insensitively; any target while the bot's
  name is unknown) is another bot's command: None, like `telegram_service`'s bind rule. A name
  outside `QUERY_COMMANDS` is None too, so `/start` and `/bindchat` are never queries (their
  regexes run first in `telegram_service`). `raw` is the remainder, stripped and cut to
  `RAW_MAX` characters, and the arguments are split from `raw` (never from the uncut remainder)
  on ASCII whitespace and commas, at most `MAX_ARGS`: one whitespace rule for the command and its
  arguments (review IN-07).
- `parse_refs(args)`: the ticket refs of `/t`, each through `ticket_keys.parse_ticket_ref` only
  (never a key regex of its own), deduplicated in order and cut to `MAX_REFS`.
- `COMMANDS`: the commands in the order the help text and the bot's menu list them, each with its
  argument hint and an English description of 3..256 characters (the Bot API's limits).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import UnprocessableError
from .ticket_keys import parse_ticket_ref


@dataclass(frozen=True)
class CommandSpec:
    """One query command: its name, the argument hint the help shows and its description."""

    name: str
    args: str
    description: str


COMMANDS: tuple[CommandSpec, ...] = (
    CommandSpec("t", "UL-123", "A ticket card: status, people, readiness, PR (up to 3 tickets)"),
    CommandSpec("who", "", "Who is working on what this week"),
    CommandSpec("me", "", "Your tickets this week and the PRs waiting for you"),
    CommandSpec("week", "", "This week's progress and tickets by status"),
    CommandSpec("free", "", "Unassigned tickets of this week, ready first"),
    CommandSpec("stuck", "", "Stuck tickets and why"),
    CommandSpec("blocked", "", "Blocked tickets and tickets waiting for others"),
    CommandSpec("review", "", "The review queue and the PRs waiting for review"),
    CommandSpec("daily", "", "Today's daily: who posted and the blockers"),
    CommandSpec("meetings", "", "The next team meetings"),
    CommandSpec("phase", "9", "A roadmap phase: status, progress, readiness"),
    CommandSpec("roadmap", "", "The open roadmap phases"),
    CommandSpec("tz", "", "Spec coverage: covered and planned"),
    CommandSpec("find", "text", "Search tickets"),
    CommandSpec("help", "", "This list of commands"),
)
QUERY_COMMANDS = frozenset(spec.name for spec in COMMANDS)

# The remainder of a command kept at most, in characters, and the arguments split from it.
RAW_MAX = 200
MAX_ARGS = 10
# Tickets one `/t` shows at most.
MAX_REFS = 3

# `/name`, an optional `@target`, then whitespace and the rest, or the end. `re.ASCII` keeps `\s`
# to ASCII whitespace, here and in the argument split; the name and the target classes are
# spelled out.
_CMD_RE = re.compile(r"/([A-Za-z0-9_]{1,32})(?:@([A-Za-z0-9_]{1,64}))?(?:\s+(.*))?", re.S | re.A)
_ARG_SPLIT = re.compile(r"[\s,]+", re.A)


@dataclass(frozen=True)
class Command:
    """A parsed query command: the lower-cased name, its arguments and the cut remainder."""

    name: str
    args: tuple[str, ...]
    raw: str


def parse(text: str, *, bot_username: str | None) -> Command | None:
    """The query command `text` holds, or None (plain text, another bot's or an unknown command,
    a command not at the start)."""
    m = _CMD_RE.fullmatch(text.strip())
    if m is None:
        return None
    name, target, rest = m.group(1).lower(), m.group(2), m.group(3) or ""
    if target is not None and (not bot_username or target.casefold() != bot_username.casefold()):
        return None  # a command for another bot
    if name not in QUERY_COMMANDS:
        return None
    raw = rest.strip()[:RAW_MAX]
    args = tuple(part for part in _ARG_SPLIT.split(raw) if part)[:MAX_ARGS]
    return Command(name=name, args=args, raw=raw)


@dataclass(frozen=True)
class Refs:
    """The tickets of one `/t`: their ids in order (at most `MAX_REFS`), whether any argument was
    not a ticket ref, and whether more than `MAX_REFS` were named."""

    ids: tuple[int, ...]
    malformed: bool
    more: bool


def parse_refs(args: tuple[str, ...] | list[str]) -> Refs:
    ids: list[int] = []
    malformed = False
    for arg in args:
        try:
            ticket_id = parse_ticket_ref(arg)
        except UnprocessableError:
            malformed = True
            continue
        if ticket_id not in ids:
            ids.append(ticket_id)
    return Refs(ids=tuple(ids[:MAX_REFS]), malformed=malformed, more=len(ids) > MAX_REFS)
