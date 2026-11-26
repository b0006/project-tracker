"""The PR digest's Telegram HTML (Phase 12, D-02, D-08, D-10). Pure: the org, the time and the
budget are inputs.

```text
<b>PR digest · 1 new · 2 waiting for review</b>
<b>New</b>
<a href="https://github.com/org/api/pull/12">api#12</a> Add login rate limit — alice
<b>Waiting for review</b>
<a href="https://github.com/org/web/pull/9">web#9</a> Fix sidebar — bob
```

Every people-written string (the title, the author's login, the repo's short name) goes through
`telegram_cards.safe` (no mention, no command, no control character) and then
`telegram_format.esc`. A link is only ever `core.pr_digest.org_pr_url` (a repo of the configured
org, the number an int), through `attr`; the stored `html_url` is never rendered. English copy,
like every DM (D-10).
"""

from __future__ import annotations

from datetime import datetime

from ..core.pr_digest import PrRow, Selection, org_pr_url
from .telegram_cards import safe
from .telegram_format import attr, esc

MIDDLE_DOT = "·"
EM_DASH = "—"


def _short_name(pr: PrRow) -> str:
    name = pr.repo.split("/", 1)[1] if "/" in pr.repo else pr.repo
    return f"{esc(safe(name))}#{int(pr.number)}"


def _row(pr: PrRow, *, org: str) -> str:
    label = _short_name(pr)
    url = org_pr_url(pr.repo, pr.number, org)
    head = f'<a href="{attr(url)}">{label}</a>' if url is not None else label
    line = f"{head} {esc(safe(pr.title))}"
    if pr.author_login:
        line += f" {EM_DASH} {esc(safe(pr.author_login))}"
    return line


def render(selection: Selection, *, org: str, now: datetime, budget: int) -> str:
    """The digest for `selection`: a header with both counts, then the New and the Waiting for
    review sections, each only when it has rows."""
    header = (
        f"<b>PR digest {MIDDLE_DOT} {len(selection.new)} new {MIDDLE_DOT} "
        f"{len(selection.waiting)} waiting for review</b>"
    )
    lines = [header]
    if selection.new:
        lines.append("<b>New</b>")
        lines.extend(_row(pr, org=org) for pr in selection.new)
    if selection.waiting:
        lines.append("<b>Waiting for review</b>")
        lines.extend(_row(pr, org=org) for pr in selection.waiting)
    return "\n".join(lines)
