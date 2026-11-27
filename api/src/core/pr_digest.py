"""The PR digest's selection rule (Phase 12, D-02, D-03, D-08, D-17). Pure: no settings, no
database, no clock; every instant is an input.

A digest lists only PRs that are open when it is built: a merged or closed PR is finished and
is in no section, so one opened and merged (or closed) between two digests is never listed and
never triggers one.

A digest has two sections. **New**: the open PRs the store got since the subscription's
committed state (`id` above `committed_seq`, the store's AUTOINCREMENT id, so a delivery
processed after the last digest is never missed) that GitHub says were opened at or after the
subscription's `since` (so a deploy, or an old PR first seen now, floods nothing). **Waiting for review**: the
open, ready PRs whose review state is `review_required` (`is_waiting`, the rule of
`github_service.prs_waiting_review`) and whose reviews the store can vouch for (`review_known`:
the store first saw the PR soon after GitHub opened it, so no review of it can predate the
store; review WR-02). A PR first seen long after it opened (before the deploy, found by the
nightly discovery, or back after a lost delivery) may have been approved where the store never
heard of it, so it is never listed as waiting. Nor is a `stale` open PR (GitHub has not touched
it for `github_service.PR_STALE_AFTER`, a month: its close, rename or transfer was most likely
missed; review WR-03). A PR in New is not repeated in Waiting.

Both sections leave out the recipient's own PRs (`is_own`: by the bound numeric GitHub id, else
the login ignoring case, the `github_service.review_requests_for` rule; a lead with neither
excludes nothing) and bot authors (D-14; `INCLUDE_BOTS` brings them back). Drafts are New and
tagged `draft`; a New PR that also waits is tagged `waiting for review` (`tags_of`). New is
ordered by GitHub's `created_at`, Waiting oldest first by `ready_at` (opened or last marked
ready); ages are `age_label`.

A digest is due (`trigger`) only when something is new since the committed state: a PR in New,
or a waiting PR that was not waiting then. Otherwise nothing is sent, so the same list never
goes out twice. When it is sent it shows the whole Waiting list; `waiting_ids` counts every
waiting PR the recipient may see (the header's number), the ones shown in New included. `seq`
covers every PR read, the excluded ones too, so an own, a bot or a finished PR never comes back
as New.

`org_pr_url` is the only way a digest link is built (D-08): `https://github.com/<repo>/pull/<n>`
for a repo of the configured org only; the stored `html_url` is never rendered.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

_GITHUB = "https://github.com"
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")

# D-14: bot-authored PRs (Dependabot, Renovate, any `is_bot` author) are left out of both
# sections, so a bot never triggers a digest alone. Set True to bring them back.
INCLUDE_BOTS = False

TAG_DRAFT = "draft"
TAG_WAITING = "waiting for review"

_HOUR = 3600
_DAY = 24 * _HOUR


@dataclass(frozen=True)
class PrRow:
    """One stored PR as the digest reads it (`github_service.digest_prs`)."""

    id: int
    repo: str
    number: int
    title: str
    author_login: str | None
    author_github_id: int | None
    author_is_bot: bool
    state: str
    draft: bool
    review_state: str
    gh_created_at: datetime
    ready_at: datetime | None
    # The store has seen every review of this PR (`github_service.digest_prs`: first seen
    # within `REVIEW_KNOWN_WINDOW` of GitHub's `created_at`). False keeps it out of Waiting.
    review_known: bool = True
    # GitHub has not touched this open PR for a month (`github_service.digest_prs`): most likely
    # a close the store missed, so it never waits.
    stale: bool = False


@dataclass(frozen=True)
class Recipient:
    """Who a digest is for: the GitHub account behind the lead (the own-PR rule)."""

    github_user_id: int | None
    github_login: str | None


@dataclass(frozen=True)
class Selection:
    """What one digest would show, and the state it would commit once sent."""

    new: tuple[PrRow, ...]
    waiting: tuple[PrRow, ...]
    trigger: bool
    # The highest store id seen (the next committed `seq`).
    seq: int
    # Every PR waiting now that the recipient may see (the next committed `waiting` and the
    # header's count), in id order; the ones shown in New included.
    waiting_ids: tuple[int, ...]


def is_open(pr: PrRow) -> bool:
    """Not finished: neither merged nor closed. Only an open PR is ever listed."""
    return pr.state == "open"


def is_waiting(pr: PrRow) -> bool:
    """Open, ready, nobody approved or asked for changes (`prs_waiting_review`), the store
    knows the PR's reviews (`review_known`, review WR-02) and it is not stale (WR-03)."""
    return (
        pr.state == "open"
        and not pr.draft
        and pr.review_state == "review_required"
        and pr.review_known
        and not pr.stale
    )


def is_own(pr: PrRow, recipient: Recipient) -> bool:
    """`pr` was opened by the recipient's GitHub account: by the numeric id when both sides have
    one (a login match alone does not count then), else by the login ignoring case. A recipient
    with neither handle owns nothing."""
    if recipient.github_user_id is not None and pr.author_github_id is not None:
        return pr.author_github_id == recipient.github_user_id
    login = (recipient.github_login or "").casefold()
    return bool(login) and (pr.author_login or "").casefold() == login


def _shown_to(pr: PrRow, recipient: Recipient) -> bool:
    if pr.author_is_bot and not INCLUDE_BOTS:
        return False
    return not is_own(pr, recipient)


def age_label(start: datetime, now: datetime) -> str:
    """`<1h` under an hour, whole hours `5h` under a day, then whole days `3d`."""
    seconds = int((now - start).total_seconds())
    if seconds < _HOUR:
        return "<1h"
    if seconds < _DAY:
        return f"{seconds // _HOUR}h"
    return f"{seconds // _DAY}d"


def waiting_since(pr: PrRow) -> datetime:
    """Where a waiting PR's age counts from: last marked ready, else opened."""
    return pr.ready_at or pr.gh_created_at


def tags_of(pr: PrRow) -> tuple[str, ...]:
    """A New row's tags: `draft`, `waiting for review` (New rows are open PRs only)."""
    tags: list[str] = []
    if pr.draft and is_open(pr):
        tags.append(TAG_DRAFT)
    if is_waiting(pr):
        tags.append(TAG_WAITING)
    return tuple(tags)


def select(
    prs: list[PrRow] | tuple[PrRow, ...],
    *,
    recipient: Recipient,
    committed_seq: int,
    committed_waiting: list[int] | tuple[int, ...] | set[int] | frozenset[int],
    since: datetime,
) -> Selection:
    """The digest's two sections over `prs` (open PRs plus every PR above `committed_seq`)."""
    rows = sorted(prs, key=lambda p: p.id)
    visible = [p for p in rows if _shown_to(p, recipient)]
    new = tuple(
        sorted(
            (
                p
                for p in visible
                if is_open(p) and p.id > committed_seq and p.gh_created_at >= since
            ),
            key=lambda p: (p.gh_created_at, p.id),
        )
    )
    shown = {p.id for p in new}
    waiting_all = [p for p in visible if is_waiting(p)]
    waiting = tuple(
        sorted(
            (p for p in waiting_all if p.id not in shown),
            key=lambda p: (waiting_since(p), p.id),
        )
    )
    waiting_ids = tuple(p.id for p in waiting_all)
    committed = set(committed_waiting)
    trigger = bool(new) or any(pid not in committed for pid in waiting_ids)
    seq = max([committed_seq, *(p.id for p in rows)])
    return Selection(new=new, waiting=waiting, trigger=trigger, seq=seq, waiting_ids=waiting_ids)


def org_pr_url(repo: str, number: int, org: str) -> str | None:
    """`https://github.com/<repo>/pull/<n>` when `repo` is a plain `owner/name` of `org`
    (case-insensitive), else None: the row is then shown without a link (D-08)."""
    if not org or not _REPO_RE.match(repo):
        return None
    owner = repo.split("/", 1)[0]
    if owner.casefold() != org.casefold():
        return None
    return f"{_GITHUB}/{repo}/pull/{int(number)}"
