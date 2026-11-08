"""GitHub automation, flush-only (adapters commit).

The webhook inbox (D-09). The public receiver (`api/v1/github_webhook.py`) verifies the HMAC
over the raw bytes, then asks `inbox_row` (pure) what to store and `enqueue` to store it once,
keyed by `X-GitHub-Delivery` (a redelivery is a no-op).

Snapshot + recompute (D-14, D-15, D-16). The worker (`worker/inbox.py`) takes one pending row at
a time (`next_pending`) and runs `process_delivery` in its own transaction. A `pull_request`
delivery becomes a `PrSnapshot` (`github_parser`, pure); `apply_pr_snapshot` upserts one
`ticket_git_links` row per existing ticket the PR names (`github_keys.pr_keys`: head ref, title
and closing-keyword body keys drive, other body keys only link; reverts, forks and bot authors
only link), then `recompute` asks the pure `desired_status` for the ticket's target over *all*
its links and applies it through `ticket_service.update_ticket(event_extra={source: "github",
…})`, so history, cycle auto-add and notifications happen as for a person's move.

Staleness: a PR snapshot whose `updated_at` is strictly older than the stored `gh_updated_at`
changes nothing (field-wise); an equal one is applied, since GitHub timestamps have 1 s
granularity. A failure is recorded by `record_failure` (attempts + 1, `failed` at the cap).

Until 04-06 binds identities, every GitHub-driven move is credited to the `github` system user.

No network code here, ever: anything that talks to api.github.com lives in the worker runners,
which fetch first and then call this module in short transactions.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import github_keys
from ..core.errors import BadRequestError
from ..models import GithubDelivery, Ticket, TicketGitLink
from . import github_parser, ticket_service, user_service
from .authz import Actor
from .github_parser import PrSnapshot

# Events the worker turns into ticket moves; every other event is stored `ignored` without its
# payload (D-10 as amended). 04-06 widens this to every INTEGRATE row of COVERAGE.md.
HANDLED_EVENTS: frozenset[str] = frozenset({"pull_request"})

_ACTION_MAX = 64
_REPO_MAX = 200


class InvalidDeliveryError(BadRequestError):
    code = "invalid_delivery"
    detail = "That is not a valid GitHub delivery."


def _short(value: Any, limit: int) -> str | None:
    return value[:limit] if isinstance(value, str) and value else None


def inbox_row(*, event: str, delivery_id: str, raw: bytes, org: str) -> dict[str, Any]:
    """The `github_deliveries` values for one verified delivery. Pure: no DB, settings or clock.

    Raises `invalid_delivery` when the body is not a non-empty JSON object. `ping`, events
    outside `HANDLED_EVENTS` and repositories owned by anyone but `org` (case-insensitive) are
    kept as `ignored` rows with no payload, so the inbox never holds data it will not use.
    """
    try:
        text = raw.decode("utf-8")
        payload = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        raise InvalidDeliveryError() from None
    if not isinstance(payload, dict) or not payload:
        raise InvalidDeliveryError()

    repo = payload.get("repository")
    full_name = repo.get("full_name") if isinstance(repo, dict) else None
    owner = full_name.split("/", 1)[0] if isinstance(full_name, str) else None
    in_org = bool(owner) and owner.casefold() == org.casefold()
    handled = event in HANDLED_EVENTS and in_org

    return {
        "delivery_id": delivery_id,
        "event": event,
        "action": _short(payload.get("action"), _ACTION_MAX),
        "repo_full_name": _short(full_name, _REPO_MAX),
        "payload_json": text if handled else None,
        "status": "pending" if handled else "ignored",
    }


async def enqueue(db: AsyncSession, row: dict[str, Any]) -> bool:
    """Insert the delivery once. False when that `delivery_id` is already stored (a redelivery or
    a concurrent duplicate): ON CONFLICT DO NOTHING on uq_github_deliveries_delivery_id."""
    stmt = (
        sqlite_insert(GithubDelivery)
        .values(**row)
        .on_conflict_do_nothing(index_elements=["delivery_id"])
        .returning(GithubDelivery.id)
    )
    stored = (await db.execute(stmt)).scalar_one_or_none()
    await db.flush()
    return stored is not None


# ── The drain side: one delivery, one transaction (the worker commits) ──────────────────────


async def next_pending(
    db: AsyncSession, *, max_attempts: int, skip_ids: Collection[int] = ()
) -> GithubDelivery | None:
    """The next pending delivery under the attempt cap, fewest attempts first, then oldest, so a
    retried row never starves the ones behind it. `skip_ids` are rows already tried this pass."""
    stmt = (
        select(GithubDelivery)
        .where(GithubDelivery.status == "pending", GithubDelivery.attempts < max_attempts)
        .order_by(GithubDelivery.attempts, GithubDelivery.id)
        .limit(1)
    )
    if skip_ids:
        stmt = stmt.where(GithubDelivery.id.not_in(list(skip_ids)))
    return (await db.execute(stmt)).scalar_one_or_none()


async def process_delivery(db: AsyncSession, row: GithubDelivery, *, now: datetime) -> None:
    """Apply one stored delivery and mark it `done`. Any exception leaves the row to the caller,
    which rolls back and calls `record_failure`."""
    if row.event == "pull_request" and row.payload_json:
        snap = github_parser.parse_pull_request(json.loads(row.payload_json))
        actor = await user_service.github_system_user(db)
        await apply_pr_snapshot(db, snap, actor=actor, delivery_id=row.delivery_id)
        row.status = "done"
    else:
        # Nothing to apply (an event this build no longer handles): never retried.
        row.status = "ignored"
    row.processed_at = now
    row.error = None
    await db.flush()


async def record_failure(db: AsyncSession, row_id: int, error: str, *, max_attempts: int) -> None:
    """Count one failed attempt; the row ends `failed` at `max_attempts`. `error` must already be
    a short, single-line description with no payload text (the worker builds it)."""
    row = await db.get(GithubDelivery, row_id)
    if row is None:
        return
    row.attempts += 1
    row.error = error
    if row.attempts >= max_attempts:
        row.status = "failed"
    await db.flush()


# ── Pull request snapshots ───────────────────────────────────────────────────────────────────


async def _existing_ticket_ids(db: AsyncSession, ids: set[int]) -> set[int]:
    if not ids:
        return set()
    rows = await db.execute(select(Ticket.id).where(Ticket.id.in_(sorted(ids))))
    return set(rows.scalars())


def _reviewers(snap: PrSnapshot) -> list[dict[str, Any]]:
    return [{"login": r.login, "id": r.github_id} for r in snap.requested_reviewers]


async def apply_pr_snapshot(
    db: AsyncSession, snap: PrSnapshot, *, actor: Actor, delivery_id: str | None
) -> dict[int, bool]:
    """Upsert the PR's link on every existing ticket it names, then recompute those tickets.

    Returns `{ticket_id: closed_unmerged_now}` for each ticket whose link took this snapshot
    (stale snapshots are skipped). `closed_unmerged_now` is true only when this very snapshot
    moved the ticket's driving link from `open` to `closed` (unmerged), the one case that may
    move a ticket backwards (D-16 as amended).
    """
    drive, link = github_keys.pr_keys(snap.head_ref, snap.title, snap.body)
    revert = github_keys.is_revert(snap.head_ref, snap.title)
    if snap.is_fork or snap.author.is_bot:  # D-13: forks and bots only link
        link |= drive
        drive = set()
    tickets = await _existing_ticket_ids(db, drive | link)
    if not tickets:
        return {}

    stored = {
        r.ticket_id: r
        for r in (
            await db.execute(
                select(
                    TicketGitLink.ticket_id,
                    TicketGitLink.state,
                    TicketGitLink.drives,
                    TicketGitLink.gh_updated_at,
                    TicketGitLink.ready_at,
                ).where(
                    TicketGitLink.kind == "pr",
                    TicketGitLink.repo_full_name == snap.repo,
                    TicketGitLink.pr_number == snap.number,
                    TicketGitLink.ticket_id.in_(sorted(tickets)),
                )
            )
        ).all()
    }
    now = datetime.now(UTC)
    ready = snap.state == "open" and not snap.draft
    applied: dict[int, bool] = {}
    for ticket_id in sorted(tickets):
        prev = stored.get(ticket_id)
        if (
            prev is not None
            and prev.gh_updated_at is not None
            and snap.updated_at < prev.gh_updated_at
        ):
            continue  # strictly older: ignored field-wise (equal seconds apply)
        drives = ticket_id in drive
        ready_at = prev.ready_at if prev is not None and prev.ready_at is not None else None
        if ready_at is None and ready:
            ready_at = snap.updated_at
        values: dict[str, Any] = {
            "ticket_id": ticket_id,
            "repo_full_name": snap.repo,
            "kind": "pr",
            "pr_number": snap.number,
            "ref": snap.head_ref,
            "title": snap.title,
            "url": snap.url,
            "state": snap.state,
            "draft": snap.draft,
            "base_ref": snap.base_ref,
            "default_branch": snap.default_branch,
            "is_revert": revert,
            "drives": drives,
            "source": "webhook",
            "author_login": snap.author.login,
            "author_github_id": snap.author.github_id,
            "head_sha": snap.head_sha,
            "requested_reviewers_json": _reviewers(snap),
            "ready_at": ready_at,
            "gh_updated_at": snap.updated_at,
            "merged_at": snap.merged_at,
            "created_at": now,
            "updated_at": now,
        }
        stmt = sqlite_insert(TicketGitLink).values(**values)
        # `source` and `created_at` keep their first values (a manual link stays manual).
        refreshed = [k for k in values if k not in {"ticket_id", "kind", "source", "created_at"}]
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticket_id", "repo_full_name", "pr_number"],
            index_where=text("kind = 'pr'"),
            set_={k: getattr(stmt.excluded, k) for k in refreshed},
        )
        await db.execute(stmt)
        applied[ticket_id] = (
            prev is not None and prev.state == "open" and snap.state == "closed" and drives
        )
    await db.flush()

    extra = {
        "source": "github",
        "repo": snap.repo,
        "pr": snap.number,
        "ref": snap.head_ref,
        "delivery_id": delivery_id,
    }
    for ticket_id, closed_now in applied.items():
        ticket = await db.get(Ticket, ticket_id)
        if ticket is not None:
            await recompute(db, ticket, actor=actor, closed_unmerged_now=closed_now, extra=extra)
    return applied


# ── The status rule (pure) ───────────────────────────────────────────────────────────────────

# Forward order of the statuses automation may move between. TODO and BACKLOG share a rank, so
# either may jump straight to any later target (D-16).
FORWARD: dict[str, int] = {"BACKLOG": 0, "TODO": 0, "IN_PROGRESS": 1, "IN_REVIEW": 2, "DONE": 3}
# A person parked or finished these: automation never touches them (GH-04).
UNTOUCHED: frozenset[str] = frozenset({"BLOCKED", "WONTFIX", "IDEA", "DONE"})


@dataclass(frozen=True)
class LinkFacts:
    """What `desired_status` needs from one stored link."""

    kind: str  # "pr" | "branch"
    drives: bool  # False for revert / fork / bot / body-only links
    state: str  # "open" | "closed" | "merged" | "unknown" (branch: open = exists, closed = deleted)
    draft: bool = False
    base_ref: str | None = None
    default_branch: str | None = None


def desired_status(
    current: str, links: Sequence[LinkFacts], *, closed_unmerged_now: bool
) -> str | None:
    """The status a ticket should move to, or None. Pure; precedence over driving links (D-15):

    1. a PR merged into its repo's default branch and no other driving PR still open → DONE;
    2. else an open ready PR, or a PR merged into another branch → IN_REVIEW;
    3. else an open draft PR, an existing branch or a PR closed unmerged → IN_PROGRESS;
    4. else nothing.

    Guards (D-16 as amended): BLOCKED, WONTFIX, IDEA and DONE never change; moves are forward
    only, except IN_REVIEW → IN_PROGRESS in the one unit that saw a driving PR close unmerged
    (`closed_unmerged_now`). Applying the result and recomputing again returns None.
    """
    if current in UNTOUCHED or current not in FORWARD:
        return None
    driving = [link for link in links if link.drives and link.state != "unknown"]
    prs = [link for link in driving if link.kind == "pr"]
    open_prs = [p for p in prs if p.state == "open"]
    merged_default = any(p.state == "merged" and p.base_ref == p.default_branch for p in prs)
    merged_other = any(p.state == "merged" and p.base_ref != p.default_branch for p in prs)
    if merged_default and not open_prs:
        target = "DONE"
    elif any(not p.draft for p in open_prs) or merged_other:
        target = "IN_REVIEW"
    elif (
        open_prs
        or any(link.kind == "branch" and link.state == "open" for link in driving)
        or any(p.state == "closed" for p in prs)
    ):
        target = "IN_PROGRESS"
    else:
        return None
    if target == current:
        return None
    if FORWARD[target] > FORWARD[current]:
        return target
    # The one backward move: only in the unit that saw a driving PR close unmerged, and only if
    # such a PR is among the links (a stray flag alone never moves a ticket back).
    closed_pr = any(p.state == "closed" for p in prs)
    if current == "IN_REVIEW" and target == "IN_PROGRESS" and closed_unmerged_now and closed_pr:
        return target
    return None


async def link_facts(db: AsyncSession, ticket_id: int) -> list[LinkFacts]:
    """Every stored link of one ticket, read as plain columns (never stale ORM objects)."""
    rows = await db.execute(
        select(
            TicketGitLink.kind,
            TicketGitLink.drives,
            TicketGitLink.state,
            TicketGitLink.draft,
            TicketGitLink.base_ref,
            TicketGitLink.default_branch,
        )
        .where(TicketGitLink.ticket_id == ticket_id)
        .order_by(TicketGitLink.id)
    )
    return [
        LinkFacts(
            kind=r.kind,
            drives=bool(r.drives),
            state=r.state,
            draft=bool(r.draft),
            base_ref=r.base_ref,
            default_branch=r.default_branch,
        )
        for r in rows.all()
    ]


async def recompute(
    db: AsyncSession,
    ticket: Ticket,
    *,
    actor: Actor,
    closed_unmerged_now: bool,
    extra: dict[str, Any],
) -> str | None:
    """Move `ticket` to its desired status through `ticket_service.update_ticket` (history, cycle
    auto-add, notifications as usual), labelled with `extra`. Returns the new status or None."""
    target = desired_status(
        ticket.status, await link_facts(db, ticket.id), closed_unmerged_now=closed_unmerged_now
    )
    if target is None:
        return None
    await ticket_service.update_ticket(
        db, actor=actor, ticket=ticket, patch={"status": target}, event_extra=extra
    )
    return target
