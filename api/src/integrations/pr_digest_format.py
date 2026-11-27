"""The PR digest's Telegram HTML (Phase 12, D-02, D-08, D-10, D-15). Pure: the org, the time
and the budget are inputs.

```text
<b>PR digest · 2 new · 3 waiting for review</b>
<b>New</b>
<a href="https://github.com/org/api/pull/12">api#12</a> Add login rate limit — alice (3h) · draft
<a href="https://github.com/org/api/pull/14">api#14</a> Fix the cycle close — bob (<1h)
<b>Waiting for review</b>
<a href="https://github.com/org/web/pull/9">web#9</a> Fix sidebar — carol (2d)
…and 2 more
```

The header counts every New PR and every PR waiting for review (a New PR that waits is counted
there too, and shown only in New). Both sections hold open PRs only (`core.pr_digest.select`
leaves out merged and closed ones). A section is shown only when it has PRs. New rows carry their
tags (`core.pr_digest.tags_of`); every row its age (`age_label`: New from GitHub's `created_at`,
Waiting from `ready_at`). At most `SECTION_MAX` rows a section, then `…and N more` as plain text
with no link (D-15); rows are added, the two sections taking turns, only while the visible text
of the whole message, the closing lines included, stays within `budget` UTF-16 units, so the
digest is always one Telegram message. A row that does not fit is counted in its section's
closing line: nothing is ever cut inside a tag or an entity.

Every people-written string (the title, the author's login, the repo's name) is cut on its plain
text first (`cut_words`, titles at `TITLE_MAX`), then goes through `telegram_cards.safe` (no
mention, no command, no control character) and then `telegram_format.esc`. A link is only ever
`core.pr_digest.org_pr_url` (a repo of the configured org, the number an int), through `attr`;
a repo of another owner, or with a character outside `[A-Za-z0-9._-]`, is shown in full with no
link, and the stored `html_url` is never rendered. English copy, like every DM (D-10).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ..core.pr_digest import PrRow, Selection, age_label, org_pr_url, tags_of, waiting_since
from .telegram_cards import safe
from .telegram_format import ELLIPSIS, attr, cut_words, esc, u16, visible_text

MIDDLE_DOT = "·"
EM_DASH = "—"

# Rows a section shows at most; the rest are counted in its closing line.
SECTION_MAX = 10
# A title in a row, in characters at most (cut on words).
TITLE_MAX = 100
# GitHub logins are at most 39 characters; a longer stored one is cut the same way.
LOGIN_MAX = 39

HEADING_NEW = "New"
HEADING_WAITING = "Waiting for review"


def header_text(new: int, waiting: int) -> str:
    """The digest's first line, as plain text."""
    return f"PR digest {MIDDLE_DOT} {new} new {MIDDLE_DOT} {waiting} waiting for review"


def more_line(n: int) -> str:
    """A cut section's closing line: plain text, no link (D-15)."""
    return f"{ELLIPSIS}and {n} more"


def _label(pr: PrRow, *, org: str) -> str:
    url = org_pr_url(pr.repo, pr.number, org)
    if url is None:
        return f"{esc(safe(pr.repo))}#{int(pr.number)}"
    name = pr.repo.split("/", 1)[1]
    return f'<a href="{attr(url)}">{esc(safe(name))}#{int(pr.number)}</a>'


def _row(pr: PrRow, *, org: str, age: str, tags: tuple[str, ...] = ()) -> str:
    parts = [_label(pr, org=org)]
    title = esc(safe(cut_words(pr.title or "", TITLE_MAX)))
    if title:
        parts.append(title)
    line = " ".join(parts)
    author = esc(safe(cut_words(pr.author_login or "", LOGIN_MAX)))
    if author:
        line += f" {EM_DASH} {author}"
    line += f" ({esc(age)})"  # `<1h` holds a `<`
    for tag in tags:
        line += f" {MIDDLE_DOT} {tag}"
    return line


@dataclass(frozen=True)
class _Section:
    heading: str
    rows: tuple[str, ...]  # the candidate rows, at most SECTION_MAX
    total: int  # every PR of the section


def _lines(header: str, sections: list[_Section], shown: list[int]) -> list[str]:
    lines = [f"<b>{header}</b>"]
    for section, k in zip(sections, shown, strict=True):
        if section.total == 0:
            continue
        lines.append(f"<b>{section.heading}</b>")
        lines.extend(section.rows[:k])
        if section.total > k:
            lines.append(esc(more_line(section.total - k)))
    return lines


def _fits(lines: list[str], budget: int) -> bool:
    return u16(visible_text("\n".join(lines))) <= budget


def render(selection: Selection, *, org: str, now: datetime, budget: int) -> str:
    """The digest for `selection`: a header with both counts, then the New and the Waiting for
    review sections, each only when it has PRs, within `budget` (see the module docstring)."""
    header = esc(header_text(len(selection.new), len(selection.waiting_ids)))
    sections = [
        _Section(
            HEADING_NEW,
            tuple(
                _row(pr, org=org, age=age_label(pr.gh_created_at, now), tags=tags_of(pr))
                for pr in selection.new[:SECTION_MAX]
            ),
            len(selection.new),
        ),
        _Section(
            HEADING_WAITING,
            tuple(
                _row(pr, org=org, age=age_label(waiting_since(pr), now))
                for pr in selection.waiting[:SECTION_MAX]
            ),
            len(selection.waiting),
        ),
    ]
    shown = [0] * len(sections)
    if not _fits(_lines(header, sections, shown), budget):
        return f"<b>{header}</b>"
    stopped = [False] * len(sections)
    grew = True
    while grew:
        grew = False
        for i, section in enumerate(sections):
            if stopped[i] or shown[i] >= len(section.rows):
                continue
            trial = [*shown]
            trial[i] += 1
            if _fits(_lines(header, sections, trial), budget):
                shown = trial
                grew = True
            else:
                stopped[i] = True  # keep the order: never skip to a shorter later row
    return "\n".join(_lines(header, sections, shown))
