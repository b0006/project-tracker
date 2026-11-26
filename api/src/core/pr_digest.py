"""The PR digest's selection rule (Phase 12, D-02, D-03, D-08, D-17). Pure: no settings, no
database, no clock; every instant is an input.

A digest has two sections. **New**: the PRs the store got since the subscription's committed
state (`id` above `committed_seq`, the store's AUTOINCREMENT id, so a delivery processed after
the last digest is never missed) that GitHub says were opened at or after the subscription's
`since` (so a deploy, or an old PR first seen now, floods nothing). **Waiting for review**: the
open, ready PRs whose review state is `review_required` (`is_waiting`, the rule of
`github_service.prs_waiting_review`, so the digest and the Team page agree). A PR in New is not
repeated in Waiting.

A digest is due (`trigger`) only when something is new since the committed state: a PR in New,
or a waiting PR that was not waiting then. Otherwise nothing is sent, so the same list never
goes out twice.

`org_pr_url` is the only way a digest link is built (D-08): `https://github.com/<repo>/pull/<n>`
for a repo of the configured org only; the stored `html_url` is never rendered.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

_GITHUB = "https://github.com"
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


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
    # Every PR waiting now (the next committed `waiting`), in id order.
    waiting_ids: tuple[int, ...]


def is_waiting(pr: PrRow) -> bool:
    """Open, ready, and nobody approved or asked for changes (`prs_waiting_review`)."""
    return pr.state == "open" and not pr.draft and pr.review_state == "review_required"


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
    new = tuple(p for p in rows if p.id > committed_seq and p.gh_created_at >= since)
    shown = {p.id for p in new}
    waiting_all = [p for p in rows if is_waiting(p)]
    waiting = tuple(p for p in waiting_all if p.id not in shown)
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
