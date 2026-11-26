"""GitHub automation, flush-only (adapters commit).

The webhook inbox (D-09). The public receiver (`api/v1/github_webhook.py`) verifies the HMAC
over the raw bytes, then asks `inbox_row` (pure) what to store and `enqueue` to store it once,
keyed by `X-GitHub-Delivery` (a redelivery is a no-op).

Snapshot + recompute (D-14, D-15, D-16). The worker (`worker/inbox.py`) takes one pending row at
a time (`next_pending`) and runs `process_delivery` in its own transaction. `github_parser.
parse_delivery` (pure) turns the stored payload into one snapshot or fact, and one `apply_*`
function upserts it into `ticket_git_links`:

- `apply_pr_snapshot`: one row per existing ticket the PR names (`github_keys.pr_keys`: head
  ref, title and closing-keyword body keys drive, other body keys only link), plus every ticket
  with a driving branch link on the same repo + head ref. Reverts, forks and Bot authors only
  link (D-12, D-13). Non-manual rows of tickets the PR no longer names are deleted (a title
  edit dropped the key). A new head sha resets the CI facts to those already received for it
  (`_stored_ci_facts`, WR-01), else to `none` until a fact for that sha arrives (WR-02).
- `apply_branch_snapshot`: pushes and branch create/delete, by `uq_git_links_branch`; tags and
  the default branch are skipped, a deleted branch is state `closed`.
- `apply_ci_fact` (check suites and commit statuses, matched by PR number and by
  `(repo, head_sha)`; a fact for a sha no PR row holds yet is kept in its inbox row and folded in
  when a PR snapshot reaches that head, so CI does not depend on delivery order) and
  `apply_review_fact` (newest review per reviewer; `commented` changes nothing). Neither moves a
  ticket.

After a PR or branch upsert, `recompute` asks the pure `desired_status` for the ticket's target
over *all* its links and applies it through `ticket_service.update_ticket(event_extra={source:
"github", …})`, so history, cycle auto-add and notifications happen as for a person's move.

Staleness is per dimension (RESEARCH Pattern 5): a PR snapshot older than the newest one stored
for that PR changes nothing (equal seconds apply, GitHub timestamps have 1 s granularity); a
branch snapshot older than the newest stored for that ref only adds links; CI entries per app or
context and reviews per reviewer keep the newest. So deliveries replayed in any order, any number
of times, end in the same PR and branch snapshots and the same statuses.

Manual links (D-25): `link_pr` (MCP) previews, then stores one `source: manual` PR row and a
GIT_LINK `linked_manually` event, without recomputing; every later upsert keeps manual rows.

`GIT_LINK` events (D-17) are written only on a change: `linked`, `revert_linked`, `unlinked`,
`review_changed`, `ci_changed`, all with `notify=False`, except a review turning
`changes_requested` and CI turning `failure`, which notify exactly the ticket's assignees.

Identity (D-17, D-19, D-21): `resolve_actor` credits every move and event to the teammate behind
the GitHub account (numeric id first, then a case-insensitive login match that binds the id), or
to the `github` system user, queueing the unknown account in `github_unmapped_accounts`.

Read side (D-25): `development` (a ticket's PRs and branches in the Edge 13 order, authors
mapped to teammates) and `pr_summaries` (the most advanced driving PR per ticket, one query per
page) read stored snapshots only. The team read model (D-26) takes its PR rows from here too:
`open_prs_by_user` (each person's open ready and draft PRs as author) and `prs_waiting_review`
(open ready PRs whose review state is `review_required`, oldest ready first), each one
`ticket_git_links` query per request, a PR once per list with all its ticket keys; and
`review_requests_for` (My work: open PRs where the caller's handle is a requested reviewer).

The PR store (Phase 12, D-04, D-17): `record_pr_snapshot` keeps one `github_pull_requests` row
per org PR, whether or not it names a ticket; it, `record_pr_review` and `prune_pull_requests`
(the daily prune: closed and merged PRs after `PR_RETENTION`, open ones never) are the table's only
writers, and this module the only one that touches it. It is the first statement of
`apply_pr_snapshot`, before the ticket links' own stale return, so every snapshot the webhook or
the reconcile hands over reaches it in the same inbox transaction (a failing delivery rolls both
back). Its stale guard is its own: a snapshot older than the stored `gh_updated_at` changes
nothing (equal seconds apply). `review_state` is `review_state_for` over the stored reviews, and
`ready_at` is since when the PR has been open and ready (opened ready, or last marked ready). The
body is never stored. Reviews reach it through `record_pr_review`, called by `apply_review_fact`
before the ticket links: the newest review per reviewer is kept in `reviews_json` (a dismissal
wins a tie), so a review of a PR that names no ticket still decides its `review_state`. The
nightly reconcile feeds it through the same writer (`apply_reconciled` through
`apply_pr_snapshot` and `apply_review_fact`, `apply_discovered` also for a PR that names no
ticket, source `reconcile`). `link_pr` leaves it alone: it runs in the api process, and the next
delivery or reconcile fills the row. The hourly PR digest reads it through `digest_prs` only; a
PR the store first saw more than `REVIEW_KNOWN_WINDOW` after it opened is never "waiting" there,
since its earlier reviews may never have reached the store (discovery fetches no reviews), and
neither is an open PR GitHub has not touched for `PR_STALE_AFTER` (a close the store missed).

No network code here, ever: anything that talks to api.github.com lives in the worker runners,
which fetch first and then call this module in short transactions.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import github_keys, pr_digest
from ..core.config import settings
from ..core.errors import BadRequestError, ConflictError, NotFoundError
from ..core.ticket_keys import format_ticket_key
from ..models import (
    GithubDelivery,
    GithubPullRequest,
    GithubUnmappedAccount,
    ScheduledRun,
    Ticket,
    TicketGitLink,
    User,
)
from ..schemas import (
    DeliveryRow,
    DevBranch,
    DevPullRequest,
    GitAuthor,
    JobRun,
    JobState,
    LastDelivery,
    PrSummary,
    QueueCounts,
    WorkerHealth,
)
from . import db_schema_service, github_parser, ticket_service, user_service
from .authz import Actor, require_lead
from .event_logger import log_event
from .github_parser import ActorRef, BranchSnapshot, CiFact, PrSnapshot, ReviewFact

# Events the worker applies (every INTEGRATE row of COVERAGE.md); everything else, and the
# actions `github_parser.is_handled` filters out (other pull_request actions, a check_suite that
# is not completed, an edited review, a tag create/delete), is stored `ignored` without its
# payload (D-10 as amended).
HANDLED_EVENTS: frozenset[str] = frozenset(
    {"pull_request", "pull_request_review", "push", "create", "delete", "check_suite", "status"}
)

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
    action = payload.get("action")
    handled = (
        event in HANDLED_EVENTS
        and github_parser.is_handled(event, action if isinstance(action, str) else None)
        and (event not in {"create", "delete"} or payload.get("ref_type") == "branch")
        and in_org
    )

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
    which rolls back and calls `record_failure`. A `push` also asks for a DB schema page refresh
    when it may touch the schema file (`db_schema_service.note_push`, Phase 11): a request bump in
    this same transaction, no network, a no-op for every other repository and branch."""
    payload = json.loads(row.payload_json) if row.payload_json else None
    parsed = (
        github_parser.parse_delivery(row.event, row.action, payload)
        if row.event in HANDLED_EVENTS and payload is not None
        else github_parser.ParsedDelivery(kind="ignored")
    )
    if parsed.kind == "ignored":
        # Nothing to apply (an event or action this build does not handle): never retried.
        row.status = "ignored"
    else:
        await apply_parsed(db, parsed, delivery_id=row.delivery_id, now=now)
        row.status = "done"
    if row.event == "push" and isinstance(payload, dict):
        await db_schema_service.note_push(db, payload, now=now)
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


# ── Dispatch ─────────────────────────────────────────────────────────────────────────────────


async def apply_parsed(
    db: AsyncSession, parsed: github_parser.ParsedDelivery, *, delivery_id: str, now: datetime
) -> None:
    """Apply one parsed delivery, crediting the teammate behind each GitHub account (D-17):
    PR state → the PR author, a push / create / delete → the sender, a review → the reviewer,
    CI → the author of each linked PR."""
    if parsed.pr is not None:
        snap = parsed.pr
        actor = await resolve_actor(db, snap.author, sample_ref=snap.head_ref, now=now)
        await apply_pr_snapshot(db, snap, actor=actor, delivery_id=delivery_id)
    elif parsed.branch is not None:
        branch = parsed.branch
        actor = await resolve_actor(db, branch.sender, sample_ref=branch.ref, now=now)
        await apply_branch_snapshot(db, branch, actor=actor, delivery_id=delivery_id)
    elif parsed.review is not None:
        review = parsed.review
        # The embedded PR first, so a review that arrives before `opened` still links.
        author = await resolve_actor(db, review.pr.author, sample_ref=review.pr.head_ref, now=now)
        await apply_pr_snapshot(db, review.pr, actor=author, delivery_id=delivery_id)
        reviewer = await resolve_actor(db, review.reviewer, sample_ref=review.pr.head_ref, now=now)
        await apply_review_fact(db, review, actor=reviewer, delivery_id=delivery_id)
    elif parsed.ci is not None:
        await apply_ci_fact(db, parsed.ci, actor=None, delivery_id=delivery_id, now=now)


# ── Identity (D-19 binding, D-21 capture) ────────────────────────────────────────────────────

_LOGIN_MAX = 64
_SAMPLE_REF_MAX = 300


async def _login_holder(
    db: AsyncSession, login: str, *, except_id: int | None = None
) -> User | None:
    stmt = select(User).where(
        func.lower(User.github_login) == login.lower(), User.is_system.is_(False)
    )
    if except_id is not None:
        stmt = stmt.where(User.id != except_id)
    return (await db.execute(stmt.limit(1))).scalar_one_or_none()


async def resolve_actor(
    db: AsyncSession,
    ref: ActorRef,
    *,
    sample_ref: str | None,
    now: datetime,
    capture: bool = True,
) -> User:
    """The tracker user behind one GitHub account (RESEARCH Pattern 10). Only flushes.

    1. A user whose `github_user_id` is the account's numeric id: that user. Their stored login
       is refreshed when GitHub reports a new one (a rename, not a case change) and no other
       user holds it, so renames are safe.
    2. Else a user whose `github_login` matches case-insensitively and has no id bound yet: the
       id is bound now (and any unmapped row for it removed). A login never re-binds a user who
       already has another id (T-04-16).
    3. Else the `github` system user, and the account is upserted once into
       `github_unmapped_accounts` (keyed by the id; `login`, `last_seen` and `sample_ref`
       refreshed, `first_seen` and `dismissed_at` kept) for the lead's mapping prompt (D-21).

    A Bot is always the system user and never captured. A mapped but deactivated user is
    credited as the system user. `capture=False` resolves without writing the unmapped row
    (CI facts, whose actor is a stored PR author rather than the delivery's own).
    """
    system = await user_service.github_system_user(db)
    if ref.is_bot:
        return system
    user = (
        await db.execute(
            select(User)
            .where(User.github_user_id == ref.github_id, User.is_system.is_(False))
            .limit(1)
        )
    ).scalar_one_or_none()
    if user is not None:
        login = ref.login[:_LOGIN_MAX]
        if (
            login
            and (user.github_login or "").lower() != login.lower()
            and await _login_holder(db, login, except_id=user.id) is None
        ):
            user.github_login = login
            await db.flush()
        return user if user.is_active else system
    user = await _login_holder(db, ref.login)
    if user is not None and user.github_user_id is None:
        user.github_user_id = ref.github_id
        await db.execute(
            delete(GithubUnmappedAccount).where(
                GithubUnmappedAccount.github_user_id == ref.github_id
            )
        )
        await db.flush()
        return user if user.is_active else system
    if capture:
        values = {
            "github_user_id": ref.github_id,
            "login": ref.login[:_LOGIN_MAX],
            "first_seen": now,
            "last_seen": now,
            "sample_ref": (sample_ref or "")[:_SAMPLE_REF_MAX] or None,
        }
        stmt = sqlite_insert(GithubUnmappedAccount).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=["github_user_id"],
            set_={k: getattr(stmt.excluded, k) for k in ("login", "last_seen", "sample_ref")},
        )
        await db.execute(stmt)
        await db.flush()
    return system


# ── Shared helpers ───────────────────────────────────────────────────────────────────────────


async def _existing_ticket_ids(db: AsyncSession, ids: Iterable[int]) -> set[int]:
    wanted = sorted(set(ids))
    if not wanted:
        return set()
    rows = await db.execute(select(Ticket.id).where(Ticket.id.in_(wanted)))
    return set(rows.scalars())


def reviewer_entries(
    reviewers: Iterable[ActorRef], previous: Iterable[Any], *, at: datetime
) -> list[dict[str, Any]]:
    """The stored `requested_reviewers_json`: `[{login, id, requested_at}]` in the snapshot's
    order. A reviewer already stored (same numeric id, else same login ignoring case) keeps the
    `requested_at` first seen; a new one is requested `at` (the snapshot's `updated_at`). Pure."""
    seen: dict[Any, str] = {}
    for entry in previous:
        if not isinstance(entry, dict) or not isinstance(entry.get("requested_at"), str):
            continue
        if entry.get("id") is not None:
            seen.setdefault(("id", entry["id"]), entry["requested_at"])
        if isinstance(entry.get("login"), str):
            seen.setdefault(("login", entry["login"].lower()), entry["requested_at"])
    stamp = _iso(at)
    return [
        {
            "login": r.login,
            "id": r.github_id,
            "requested_at": seen.get(("id", r.github_id))
            or seen.get(("login", r.login.lower()))
            or stamp,
        }
        for r in reviewers
    ]


def new_reviewers(reviewers: Iterable[ActorRef], previous: Iterable[Any]) -> list[ActorRef]:
    """The snapshot's requested reviewers who are not in the stored `requested_reviewers_json`
    (the same numeric id, else the same login ignoring case, is already requested), in the
    snapshot's order. Bots are left out. Pure; the `review_requested` diff (A16)."""
    ids: set[Any] = set()
    logins: set[str] = set()
    for entry in previous:
        if not isinstance(entry, dict):
            continue
        if entry.get("id") is not None:
            ids.add(entry["id"])
        if isinstance(entry.get("login"), str):
            logins.add(entry["login"].lower())
    return [
        r
        for r in reviewers
        if not r.is_bot and r.github_id not in ids and r.login.lower() not in logins
    ]


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value is not None else None


def _parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _empty_checks(head_sha: str | None) -> dict[str, Any]:
    return {"head_sha": head_sha, "by_app": {}, "statuses": {}}


def _ci_entry(fact: CiFact) -> dict[str, Any]:
    if fact.source == "suite":
        return {
            "conclusion": fact.conclusion,
            "updated_at": _iso(fact.updated_at),
            "suite_id": fact.suite_id,
        }
    return {"state": fact.conclusion, "updated_at": _iso(fact.updated_at)}


def fold_ci_fact(checks: dict[str, Any], fact: CiFact) -> dict[str, Any] | None:
    """`checks` with `fact` folded in (per app or context the newest `updated_at` wins; a fact for
    another sha starts from empty checks), or None when it changes nothing. Pure."""
    if checks.get("head_sha") != fact.head_sha:
        checks = _empty_checks(fact.head_sha)
    bucket = "by_app" if fact.source == "suite" else "statuses"
    entries = dict(checks.get(bucket) or {})
    entry = _ci_entry(fact)
    current = entries.get(fact.name)
    if current == entry:
        return None
    current_at = _parse_iso(current.get("updated_at")) if isinstance(current, dict) else None
    if current_at is not None and fact.updated_at < current_at:
        return None
    entries[fact.name] = entry
    return {**checks, bucket: entries}


# How far back a PR snapshot looks for CI deliveries of its new head (WR-01): a branch pushed
# and built some days before its PR was opened still gets its CI result.
CI_SEED_WINDOW = timedelta(days=7)
_CI_EVENTS = ("check_suite", "status")


async def _stored_ci_facts(
    db: AsyncSession, repo: str, head_sha: str | None, *, now: datetime
) -> list[CiFact]:
    """The CI facts already received for `(repo, head_sha)` (WR-01): `check_suite` / `status`
    deliveries applied while no PR row held that sha (CI that finished before the PR was opened,
    or before a `synchronize` was processed) changed nothing then, but their payloads stay in the
    inbox for 30 days. Read in delivery order; unreadable rows are skipped."""
    if not head_sha:
        return []
    rows = await db.execute(
        select(GithubDelivery.event, GithubDelivery.action, GithubDelivery.payload_json)
        .where(
            GithubDelivery.status == "done",
            GithubDelivery.event.in_(_CI_EVENTS),
            GithubDelivery.repo_full_name == repo,
            GithubDelivery.received_at >= now - CI_SEED_WINDOW,
            GithubDelivery.payload_json.contains(head_sha, autoescape=True),
        )
        .order_by(GithubDelivery.id)
    )
    facts: list[CiFact] = []
    for event, action, payload in rows.tuples():
        try:
            parsed = github_parser.parse_delivery(event, action, json.loads(payload or ""))
        except (ValueError, ValidationError):
            continue
        fact = parsed.ci
        if fact is not None and fact.repo == repo and fact.head_sha == head_sha:
            facts.append(fact)
    return facts


def ci_state_for(checks: dict[str, Any]) -> str:
    """The aggregate CI state of one head sha: any failure → failure, else any pending →
    pending, else any success → success, else none. Pure."""
    seen = [e.get("conclusion") for e in (checks.get("by_app") or {}).values()]
    seen += [e.get("state") for e in (checks.get("statuses") or {}).values()]
    for state in ("failure", "pending", "success"):
        if state in seen:
            return state
    return "none"


def review_state_for(state: str, draft: bool, reviews: dict[str, Any]) -> str:
    """The PR's review state from the newest review per reviewer (RESEARCH Pattern 5). Pure.

    Any `changes_requested` wins, then any `approved`; `dismissed` and `commented` count for
    nothing. An open ready PR with neither is `review_required` (nobody on this team requests
    reviewers, so a ready PR is waiting); a draft is `none`; a closed or merged PR keeps the
    verdict or `none`.
    """
    latest = {v.get("state") for v in reviews.values() if isinstance(v, dict)}
    verdict = (
        "changes_requested"
        if "changes_requested" in latest
        else ("approved" if "approved" in latest else None)
    )
    if state == "open":
        return "none" if draft else (verdict or "review_required")
    return verdict or "none"


async def _git_link_event(
    db: AsyncSession,
    ticket_id: int,
    *,
    actor: Actor,
    payload: dict[str, Any],
    notify_assignees: bool = False,
    recipients: dict[int, str] | None = None,
) -> None:
    """One GIT_LINK event, written through `log_event` (the only Notification writer).

    `notify_assignees` sends it to the ticket's assignees only, reason `blocked_on_you`: every
    such caller is a D-17 notice (CI turning `failure`, a review turning `changes_requested`),
    D-07. `recipients` (`{user_id: reason}`) sends it to exactly those people instead (the
    `review_requested` producer). Otherwise nobody is notified. The actor is always excluded.
    """
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        return
    only: dict[int, str] | None = None
    if recipients is not None:
        only = dict(recipients)
    elif notify_assignees:
        only = {u.id: "blocked_on_you" for u in ticket.assignees or []}
    await log_event(
        db,
        ticket=ticket,
        actor_id=actor.id if isinstance(actor, User) else None,
        kind="GIT_LINK",
        payload={k: v for k, v in payload.items() if v is not None},
        notify=only is not None,
        only_recipients=only,
    )


async def _recompute_ids(
    db: AsyncSession,
    ticket_ids: Iterable[int],
    *,
    actor: Actor,
    extra: dict[str, Any],
    closed_now: dict[int, bool] | None = None,
) -> None:
    for ticket_id in sorted(set(ticket_ids)):
        ticket = await db.get(Ticket, ticket_id)
        if ticket is not None:
            await recompute(
                db,
                ticket,
                actor=actor,
                closed_unmerged_now=(closed_now or {}).get(ticket_id, False),
                extra=extra,
            )


# ── Pull request snapshots ───────────────────────────────────────────────────────────────────


async def _driving_branch_tickets(db: AsyncSession, repo: str, ref: str) -> set[int]:
    """Tickets with a driving branch link on `repo` + `ref`: a commit `fixes UL-5` pushed to
    `chore/x` carries UL-5 into the PR for `chore/x` (RESEARCH Pattern 4)."""
    rows = await db.execute(
        select(TicketGitLink.ticket_id).where(
            TicketGitLink.kind == "branch",
            TicketGitLink.repo_full_name == repo,
            TicketGitLink.ref == ref,
            TicketGitLink.drives.is_(True),
        )
    )
    return set(rows.scalars())


def _reviewer_refs(refs: Iterable[ActorRef]) -> list[dict[str, Any]]:
    return [{"login": r.login, "id": r.github_id} for r in refs]


async def record_pr_snapshot(
    db: AsyncSession, snap: PrSnapshot, *, now: datetime, source: str = "webhook"
) -> None:
    """Upsert the store's row of this PR (Phase 12, D-04, D-17), the one writer of
    `github_pull_requests`. A snapshot older than the stored `gh_updated_at` changes nothing
    (equal seconds apply, GitHub timestamps have 1 s granularity). `ready_at`: a new ready row
    takes GitHub's `created_at`; a stored draft or closed row that is ready now takes the
    snapshot's `updated_at` (it was just marked ready or reopened); otherwise it is kept.
    `review_state` is recomputed from the stored reviews. A snapshot that changes no field (a
    redelivery) leaves the row alone, `updated_at` included. Only flushes."""
    stored = (
        await db.execute(
            select(GithubPullRequest).where(
                GithubPullRequest.repo_full_name == snap.repo,
                GithubPullRequest.pr_number == snap.number,
            )
        )
    ).scalar_one_or_none()
    ready = snap.state == "open" and not snap.draft
    if stored is None:
        db.add(
            GithubPullRequest(
                repo_full_name=snap.repo,
                pr_number=snap.number,
                title=snap.title,
                url=snap.url,
                state=snap.state,
                draft=snap.draft,
                author_login=snap.author.login,
                author_github_id=snap.author.github_id,
                author_is_bot=snap.author.is_bot,
                requested_reviewers_json=_reviewer_refs(snap.requested_reviewers),
                reviews_json={},
                review_state=review_state_for(snap.state, snap.draft, {}),
                source=source,
                gh_created_at=snap.created_at,
                gh_updated_at=snap.updated_at,
                ready_at=snap.created_at if ready else None,
                merged_at=snap.merged_at,
                first_seen_at=now,
                updated_at=now,
            )
        )
        await db.flush()
        return
    if snap.updated_at < stored.gh_updated_at:
        return  # strictly older than what the store holds: ignored (equal seconds apply)
    was_ready = stored.state == "open" and not stored.draft
    values: dict[str, Any] = {
        "title": snap.title,
        "url": snap.url,
        "state": snap.state,
        "draft": snap.draft,
        "author_login": snap.author.login,
        "author_github_id": snap.author.github_id,
        "author_is_bot": snap.author.is_bot,
        "requested_reviewers_json": _reviewer_refs(snap.requested_reviewers),
        "review_state": review_state_for(snap.state, snap.draft, dict(stored.reviews_json or {})),
        "gh_created_at": snap.created_at,
        "gh_updated_at": snap.updated_at,
        "merged_at": snap.merged_at,
    }
    if ready and not was_ready:
        values["ready_at"] = snap.updated_at
    changed = {k: v for k, v in values.items() if getattr(stored, k) != v}
    if not changed:
        return  # a redelivery: the row, `updated_at` included, stays as it is
    for name, value in changed.items():
        setattr(stored, name, value)
    stored.updated_at = now
    await db.flush()


# Closed and merged PRs leave the store a month after GitHub last touched them; open ones stay.
PR_RETENTION = timedelta(days=30)

# A PR the store first saw within this long of GitHub's `created_at` has had every review
# delivered since (review WR-02): its review state is known. One first seen later (opened before
# the deploy, found by the nightly discovery, back after a lost delivery) may carry reviews the
# store never got, so the digest never lists it as waiting. Generous enough for a worker outage
# of a few hours; small enough that only PRs opened just before the deploy can slip through.
REVIEW_KNOWN_WINDOW = timedelta(hours=6)

# An open PR GitHub has not touched for this long is stale (review WR-03): its `closed` delivery
# was most likely lost, or its repo was renamed, transferred or deleted (discovery lists open
# PRs only, so it can never close the row). The digest never lists it as waiting. The row is
# kept, not pruned: if the PR is alive, its next delivery updates the same row (same id, its
# reviews kept) and it is back, never announced as New again.
PR_STALE_AFTER = timedelta(days=30)


async def prune_pull_requests(db: AsyncSession, *, now: datetime) -> int:
    """Delete the stored PRs that are closed or merged and whose `gh_updated_at` is more than
    `PR_RETENTION` old (Phase 12, D-04, D-17), for the worker's daily `prune`. Open PRs are kept
    whatever their age; the id is AUTOINCREMENT, so a deleted id never comes back. Only
    flushes. Returns how many rows went."""
    result = await db.execute(
        delete(GithubPullRequest).where(
            GithubPullRequest.state.in_(("closed", "merged")),
            GithubPullRequest.gh_updated_at < now - PR_RETENTION,
        )
    )
    await db.flush()
    return result.rowcount or 0


async def digest_prs(db: AsyncSession, *, since_id: int, now: datetime) -> list[pr_digest.PrRow]:
    """What the PR digest reads (Phase 12): every open PR plus every PR stored with an id above
    `since_id`, in id order, as plain rows. One query. `review_known` is true when the store
    first saw the PR within `REVIEW_KNOWN_WINDOW` of GitHub's `created_at` (review WR-02);
    `stale` when it is open and GitHub last touched it more than `PR_STALE_AFTER` before `now`
    (review WR-03)."""
    stale_before = now - PR_STALE_AFTER
    rows = await db.execute(
        select(GithubPullRequest)
        .where(or_(GithubPullRequest.state == "open", GithubPullRequest.id > since_id))
        .order_by(GithubPullRequest.id)
    )
    return [
        pr_digest.PrRow(
            id=pr.id,
            repo=pr.repo_full_name,
            number=pr.pr_number,
            title=pr.title,
            author_login=pr.author_login,
            author_github_id=pr.author_github_id,
            author_is_bot=pr.author_is_bot,
            state=pr.state,
            draft=pr.draft,
            review_state=pr.review_state,
            gh_created_at=pr.gh_created_at,
            ready_at=pr.ready_at,
            review_known=pr.first_seen_at - pr.gh_created_at <= REVIEW_KNOWN_WINDOW,
            stale=pr.state == "open" and pr.gh_updated_at < stale_before,
        )
        for pr in rows.scalars()
    ]


async def apply_pr_snapshot(
    db: AsyncSession,
    snap: PrSnapshot,
    *,
    actor: Actor,
    delivery_id: str | None,
    source: str = "webhook",
    event_extra: dict[str, Any] | None = None,
    ci_seed_after: datetime | None = None,
) -> dict[int, bool]:
    """Upsert the PR's link on every existing ticket it names, delete the rows of tickets it no
    longer names, write the GIT_LINK events, then recompute those tickets.

    A reviewer this snapshot requests who is not in the ticket's stored (or sibling's)
    `requested_reviewers_json` is newly asked: while the PR is open, each linked ticket gets one
    `review_requested` GIT_LINK to the mapped teammates among them (D-07, A16, A17), so a replay
    or an equal-second redelivery stays silent and a request recovered by reconcile notifies.

    `source` labels a link created now (`webhook`, or `reconcile` for a refetch; an existing
    row keeps its first source). `event_extra` is merged into every STATUS_CHANGE this causes
    (reconcile adds `via: "reconcile"`). `ci_seed_after` (reconcile with GitHub's whole CI
    answer, fetched at that instant) seeds a new head only from stored CI facts newer than the
    fetch: `replace_ci` applies the older ones from GitHub's answer right after, so a failure
    GitHub already superseded is neither written nor pinged first (WR-02 R2).

    Returns `{ticket_id: closed_unmerged_now}` for each ticket whose link took this snapshot (a
    stale snapshot returns `{}`). `closed_unmerged_now` is true only when this very snapshot
    moved the ticket's driving link from `open` to `closed` (unmerged), the one case that may
    move a ticket backwards (D-16 as amended).

    The PR store's row is written first (`record_pr_snapshot`, Phase 12), before the ticket
    links' stale return, so a PR that names no ticket is stored too.
    """
    now = datetime.now(UTC)
    await record_pr_snapshot(db, snap, now=now, source=source)
    drive, link = github_keys.pr_keys(snap.head_ref, snap.title, snap.body)
    revert = github_keys.is_revert(snap.head_ref, snap.title)
    if revert or snap.is_fork or snap.author.is_bot:  # D-12, D-13: these only link
        link |= drive
        drive = set()
    else:
        drive |= await _driving_branch_tickets(db, snap.repo, snap.head_ref)
        link -= drive

    stored = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.ticket_id,
                TicketGitLink.state,
                TicketGitLink.drives,
                TicketGitLink.source,
                TicketGitLink.gh_updated_at,
                TicketGitLink.ready_at,
                TicketGitLink.head_sha,
                TicketGitLink.ci_state,
                TicketGitLink.checks_json,
                TicketGitLink.reviews_json,
                TicketGitLink.requested_reviewers_json,
            )
            .where(
                TicketGitLink.kind == "pr",
                TicketGitLink.repo_full_name == snap.repo,
                TicketGitLink.pr_number == snap.number,
            )
            .order_by(TicketGitLink.id)
        )
    ).all()
    stamps = [r.gh_updated_at for r in stored if r.gh_updated_at is not None]
    if stamps and snap.updated_at < max(stamps):
        return {}  # strictly older than what we hold for this PR: ignored (equal seconds apply)

    by_ticket = {r.ticket_id: r for r in stored}
    manual = {r.ticket_id for r in stored if r.source == "manual"}
    tickets = await _existing_ticket_ids(db, drive | link) | manual
    # The freshest sibling row lends its CI and review facts to a ticket linked only now.
    sibling = (
        max(stored, key=lambda r: (r.gh_updated_at is not None, r.gh_updated_at, r.id))
        if (stored)
        else None
    )
    # A Bot editing a person's PR refreshes the snapshot but never adds a driving link (D-13).
    bot_sender = snap.sender is not None and snap.sender.is_bot and not snap.author.is_bot

    ready = snap.state == "open" and not snap.draft
    applied: dict[int, bool] = {}
    new_links: list[int] = []
    seed: list[CiFact] | None = None  # CI already received for the new head, read once (WR-01)
    ci_seeded: list[tuple[int, str]] = []
    requested: dict[int, list[ActorRef]] = {}  # reviewers this snapshot newly asks, per ticket
    for ticket_id in sorted(tickets):
        prev = by_ticket.get(ticket_id)
        drives = ticket_id in drive
        if prev is not None and (bot_sender or ticket_id not in drive | link):
            drives = bool(prev.drives)  # a bot's edit, or a manual link: keep what was stored
            if prev.source == "manual" and (revert or snap.is_fork or snap.author.is_bot):
                drives = False  # a manual link to a revert, fork or Bot PR only links (D-12, D-13)
        elif bot_sender:
            drives = False
        ready_at = prev.ready_at if prev is not None and prev.ready_at is not None else None
        if ready_at is None and ready:
            ready_at = snap.updated_at

        base = prev if prev is not None else sibling
        fresh_head = base is None
        if base is None:
            checks, ci_state, reviews = _empty_checks(snap.head_sha), "none", {}
        else:
            checks = dict(base.checks_json or {})
            ci_state = base.ci_state
            reviews = dict(base.reviews_json or {})
            if base.head_sha != snap.head_sha or checks.get("head_sha") not in (
                None,
                snap.head_sha,
            ):
                # A new head sha: the old CI facts no longer apply. Until a fact for the new
                # sha arrives the state is `none`, never `pending`: a push that runs no CI
                # (`paths:` filter, `[skip ci]`) would otherwise read "pending" for good (WR-02).
                ci_state, checks, fresh_head = "none", _empty_checks(snap.head_sha), True
            elif checks.get("head_sha") is None:
                checks = {**_empty_checks(snap.head_sha), **checks, "head_sha": snap.head_sha}
        # The CI baseline this row's timeline already shows: `none` for a row linked only now
        # (even when a sibling lends it its CI) and after a head reset, the stored state
        # otherwise. It is the state the live path compares with when the CI fact arrives after
        # the snapshot, so a push that fails again, or a ticket linked to an already failing
        # PR, writes the same `ci_changed` and pings the assignees in either delivery order
        # (WR-01 R2; comparing with the old head's state made one order silent).
        base_ci = ci_state if prev is not None else "none"
        if fresh_head and snap.head_sha:
            # CI that finished before this snapshot reached the head (WR-01).
            if seed is None:
                seed = await _stored_ci_facts(db, snap.repo, snap.head_sha, now=now)
            seeded = [f for f in seed if ci_seed_after is None or f.updated_at > ci_seed_after]
            for fact in seeded:
                checks = fold_ci_fact(checks, fact) or checks
            if seeded:
                ci_state = ci_state_for(checks)
        if ci_state != base_ci:
            ci_seeded.append((ticket_id, ci_state))

        asked = new_reviewers(
            snap.requested_reviewers,
            (base.requested_reviewers_json or []) if base is not None else [],
        )
        if asked:
            requested[ticket_id] = asked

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
            "source": source,
            "author_login": snap.author.login,
            "author_github_id": snap.author.github_id,
            "head_sha": snap.head_sha,
            "review_state": review_state_for(snap.state, snap.draft, reviews),
            "ci_state": ci_state,
            "requested_reviewers_json": reviewer_entries(
                snap.requested_reviewers,
                (base.requested_reviewers_json or []) if base is not None else [],
                at=snap.updated_at,
            ),
            "reviews_json": reviews,
            "checks_json": checks,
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
        if prev is None:
            new_links.append(ticket_id)
        applied[ticket_id] = (
            prev is not None and prev.state == "open" and snap.state == "closed" and drives
        )

    # The PR no longer names these tickets (a title edit dropped the key): unlink them.
    gone = [r for r in stored if r.ticket_id not in tickets and r.source != "manual"]
    if gone:
        await db.execute(delete(TicketGitLink).where(TicketGitLink.id.in_([r.id for r in gone])))
    await db.flush()

    base_payload = {
        "kind": "pr",
        "repo": snap.repo,
        "pr": snap.number,
        "ref": snap.head_ref,
        "title": snap.title,
        "source": "github",
        "delivery_id": delivery_id,
    }
    for ticket_id in new_links:
        change = "revert_linked" if revert else "linked"
        await _git_link_event(
            db,
            ticket_id,
            actor=actor,
            payload={"change": change, **base_payload, "author_login": snap.author.login},
        )
    for r in gone:
        await _git_link_event(
            db, r.ticket_id, actor=actor, payload={"change": "unlinked", **base_payload}
        )
    for ticket_id, ci_state in ci_seeded:
        await _git_link_event(
            db,
            ticket_id,
            actor=actor,
            payload={"change": "ci_changed", **base_payload, "ci": ci_state},
            notify_assignees=ci_state == "failure",
        )
    if requested and snap.state == "open":  # A17: a closed or merged PR asks nobody
        await _review_requested_events(db, requested, actor=actor, payload=base_payload)

    extra = {
        "source": "github",
        "repo": snap.repo,
        "pr": snap.number,
        "ref": snap.head_ref,
        "delivery_id": delivery_id,
        **(event_extra or {}),
    }
    await _recompute_ids(
        db, [*applied, *(r.ticket_id for r in gone)], actor=actor, extra=extra, closed_now=applied
    )
    return applied


async def _review_requested_events(
    db: AsyncSession,
    requested: dict[int, list[ActorRef]],
    *,
    actor: Actor,
    payload: dict[str, Any],
) -> None:
    """One `review_requested` GIT_LINK per ticket, to the newly requested reviewers who are
    active teammates and nobody else (D-07, A16). Reviewers are mapped read-only with the
    `_authors` rule (`_match_accounts`): never `resolve_actor`, so a reviewer's login can
    neither bind an id nor queue an unmapped account (T-06-05). The system user, deactivated
    users and unmapped accounts are skipped; team requests never reach `requested_reviewers`.
    A ticket whose only mapped reviewer is the actor (the PR author) gets no event."""
    refs = list(
        {(r.github_id, r.login.lower()): r for rs in requested.values() for r in rs}.values()
    )
    users = await _match_accounts(db, [(r.github_id, r.login) for r in refs])
    mapped = {
        (r.github_id, r.login.lower()): u.id
        for r, u in zip(refs, users, strict=True)
        if u is not None and u.is_active
    }
    actor_id = actor.id if isinstance(actor, User) else None
    for ticket_id in sorted(requested):
        recipients = {
            uid: "review_requested"
            for r in requested[ticket_id]
            if (uid := mapped.get((r.github_id, r.login.lower()))) is not None and uid != actor_id
        }
        if recipients:
            await _git_link_event(
                db,
                ticket_id,
                actor=actor,
                payload={"change": "review_requested", **payload},
                recipients=recipients,
            )


# ── Manual links (MCP `link_pr`, D-25) ───────────────────────────────────────────────────────


@dataclass(frozen=True)
class LinkPreview:
    """What `link_pr` would store (or stored, or already holds). `applied` is true only when
    this call wrote the link; `already_linked` when the ticket already had a link to the PR."""

    ticket_key: str
    repo: str
    number: int
    url: str
    state: str  # open | closed | merged | unknown (no token: GitHub was not asked)
    draft: bool
    title: str | None
    head_ref: str | None
    author_login: str | None
    drives: bool
    applied: bool
    already_linked: bool


def pr_url(repo: str, number: int) -> str:
    """The canonical `https://github.com/{repo}/pull/{n}`, escaped like `branch_url`."""
    return f"{_GITHUB}/{quote(repo, safe='/')}/pull/{int(number)}"


async def _stored_repo_name(db: AsyncSession, repo: str) -> str:
    """`repo` as the tracker already spells it on a stored link (GitHub names are
    case-insensitive; deliveries carry GitHub's spelling), else as given."""
    stored = (
        await db.execute(
            select(TicketGitLink.repo_full_name)
            .where(func.lower(TicketGitLink.repo_full_name) == repo.lower())
            .order_by(TicketGitLink.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return stored or repo


async def link_pr(
    db: AsyncSession,
    *,
    actor: User,
    ticket: Ticket,
    repo: str,
    number: int,
    snapshot: PrSnapshot | None,
    confirm: bool,
    now: datetime,
) -> LinkPreview:
    """Link `ticket` to PR `repo#number` by hand (D-25). Only flushes.

    `snapshot` is the PR as fetched with the server token (the caller fetched it with no session
    open), or None without a token: the link is then state `unknown` with the canonical URL.
    Without `confirm` nothing is written. With it, one `source: manual` row and one GIT_LINK
    `linked_manually` event (nobody notified). The link drives, unless the snapshot shows a
    revert, a fork or a Bot author (D-12, D-13). Nothing is recomputed here: the ticket follows the
    PR from its next delivery or resync, whose upserts keep manual rows. A ticket that already
    has a link to the PR (any source) gets `already_linked` and no write.
    """
    if snapshot is not None:
        repo = snapshot.repo
    else:
        repo = await _stored_repo_name(db, repo)
    key = format_ticket_key(ticket.id)
    existing = (
        await db.execute(
            select(TicketGitLink).where(
                TicketGitLink.ticket_id == ticket.id,
                TicketGitLink.kind == "pr",
                func.lower(TicketGitLink.repo_full_name) == repo.lower(),
                TicketGitLink.pr_number == number,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return LinkPreview(
            ticket_key=key,
            repo=existing.repo_full_name,
            number=number,
            url=existing.url or pr_url(existing.repo_full_name, number),
            state=existing.state,
            draft=bool(existing.draft),
            title=existing.title,
            head_ref=existing.ref or None,
            author_login=existing.author_login,
            drives=bool(existing.drives),
            applied=False,
            already_linked=True,
        )

    if snapshot is None:
        revert = False
        drives = True
        values: dict[str, Any] = {
            "ref": "",
            "title": None,
            "url": pr_url(repo, number),
            "state": "unknown",
        }
    else:
        revert = github_keys.is_revert(snapshot.head_ref, snapshot.title)
        drives = not (revert or snapshot.is_fork or snapshot.author.is_bot)
        ready = snapshot.state == "open" and not snapshot.draft
        values = {
            "ref": snapshot.head_ref,
            "title": snapshot.title,
            "url": pr_url(repo, number),
            "state": snapshot.state,
            "draft": snapshot.draft,
            "base_ref": snapshot.base_ref,
            "default_branch": snapshot.default_branch,
            "author_login": snapshot.author.login,
            "author_github_id": snapshot.author.github_id,
            "head_sha": snapshot.head_sha,
            "review_state": review_state_for(snapshot.state, snapshot.draft, {}),
            "requested_reviewers_json": reviewer_entries(
                snapshot.requested_reviewers, [], at=snapshot.updated_at
            ),
            "checks_json": _empty_checks(snapshot.head_sha),
            "ready_at": snapshot.updated_at if ready else None,
            "gh_updated_at": snapshot.updated_at,
            "merged_at": snapshot.merged_at,
        }
    preview = LinkPreview(
        ticket_key=key,
        repo=repo,
        number=number,
        url=values["url"],
        state=values["state"],
        draft=bool(values.get("draft", False)),
        title=values["title"],
        head_ref=values["ref"] or None,
        author_login=values.get("author_login"),
        drives=drives,
        applied=False,
        already_linked=False,
    )
    if not confirm:
        return preview

    stmt = (
        sqlite_insert(TicketGitLink)
        .values(
            ticket_id=ticket.id,
            repo_full_name=repo,
            kind="pr",
            pr_number=number,
            is_revert=revert,
            drives=drives,
            source="manual",
            created_at=now,
            updated_at=now,
            **values,
        )
        .on_conflict_do_nothing(
            index_elements=["ticket_id", "repo_full_name", "pr_number"],
            index_where=text("kind = 'pr'"),
        )
    )
    if (await db.execute(stmt)).rowcount == 0:  # a concurrent confirm got there first
        return replace(preview, already_linked=True)
    await db.flush()
    await _git_link_event(
        db,
        ticket.id,
        actor=actor,
        payload={
            "change": "linked_manually",
            "kind": "pr",
            "repo": repo,
            "pr": number,
            "ref": values["ref"] or None,
            "title": values["title"],
            "author_login": values.get("author_login"),
            "source": "manual",
        },
    )
    return replace(preview, applied=True)


# ── Branch snapshots (push, create, delete) ──────────────────────────────────────────────────


def _branch_is_newer(snap: BranchSnapshot, state: str, at: datetime | None) -> bool:
    """Whether `snap` supersedes the stored branch state taken at `at`. Equal seconds apply,
    except that a deletion wins a tie against an existing branch (order-independent)."""
    if at is None or snap.updated_at is None:
        return True
    if snap.updated_at != at:
        return snap.updated_at > at
    return not (state == "closed" and snap.exists)


async def apply_branch_snapshot(
    db: AsyncSession,
    snap: BranchSnapshot,
    *,
    actor: Actor,
    delivery_id: str | None,
    source: str = "webhook",
    event_extra: dict[str, Any] | None = None,
) -> set[int]:
    """Upsert the branch's link on every existing ticket it names (branch name and commit keys)
    and refresh every other link on the same ref, then recompute those tickets. Tags and the
    repository's default branch never link. Returns the ticket ids touched.

    A snapshot older than the newest stored for this ref only adds links (taking the stored
    state); `drives` only ever turns on, since a later push carries only its new commits.
    """
    if snap.ref_type != "branch" or snap.ref == snap.default_branch:
        return set()
    stored = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.ticket_id,
                TicketGitLink.state,
                TicketGitLink.drives,
                TicketGitLink.head_sha,
                TicketGitLink.gh_updated_at,
            )
            .where(
                TicketGitLink.kind == "branch",
                TicketGitLink.repo_full_name == snap.repo,
                TicketGitLink.ref == snap.ref,
            )
            .order_by(TicketGitLink.id)
        )
    ).all()
    newest = (
        max(stored, key=lambda r: (r.gh_updated_at is not None, r.gh_updated_at, r.id))
        if (stored)
        else None
    )
    fresh = newest is None or _branch_is_newer(snap, newest.state, newest.gh_updated_at)
    state = "open" if snap.exists else "closed"
    if fresh:
        eff_state, eff_at = state, snap.updated_at
        # A deleted branch has no head; a create (no sha) keeps the pushed one.
        eff_sha = (
            (snap.head_sha or (newest.head_sha if newest is not None else None))
            if snap.exists
            else None
        )
    else:
        assert newest is not None
        eff_state, eff_at, eff_sha = newest.state, newest.gh_updated_at, newest.head_sha

    linked = {r.ticket_id for r in stored}
    new_tickets = await _existing_ticket_ids(db, (snap.drive_keys | snap.link_keys) - linked)
    now = datetime.now(UTC)
    common = {
        "default_branch": snap.default_branch,
        "is_revert": snap.is_revert,
        "url": snap.url,
    }
    for r in stored:
        drives = bool(r.drives) or r.ticket_id in snap.drive_keys
        values: dict[str, Any] = {"drives": drives}
        if fresh:
            values.update(
                common,
                state=eff_state,
                head_sha=eff_sha,
                gh_updated_at=eff_at,
                author_login=snap.sender.login,
                author_github_id=snap.sender.github_id,
            )
        elif drives == bool(r.drives):
            continue
        await db.execute(update(TicketGitLink).where(TicketGitLink.id == r.id).values(**values))
    for ticket_id in sorted(new_tickets):
        values = {
            **common,
            "ticket_id": ticket_id,
            "repo_full_name": snap.repo,
            "kind": "branch",
            "pr_number": None,
            "ref": snap.ref,
            "state": eff_state,
            "drives": ticket_id in snap.drive_keys,
            "source": source,
            "author_login": snap.sender.login,
            "author_github_id": snap.sender.github_id,
            "head_sha": eff_sha,
            "gh_updated_at": eff_at,
            "created_at": now,
            "updated_at": now,
        }
        stmt = sqlite_insert(TicketGitLink).values(**values)
        stmt = stmt.on_conflict_do_nothing(
            index_elements=["ticket_id", "repo_full_name", "ref"],
            index_where=text("kind = 'branch'"),
        )
        await db.execute(stmt)
    await db.flush()

    for ticket_id in sorted(new_tickets):
        await _git_link_event(
            db,
            ticket_id,
            actor=actor,
            payload={
                "change": "revert_linked" if snap.is_revert else "linked",
                "kind": "branch",
                "repo": snap.repo,
                "ref": snap.ref,
                "author_login": snap.sender.login,
                "source": "github",
                "delivery_id": delivery_id,
            },
        )
    touched = linked | new_tickets
    extra = {
        "source": "github",
        "repo": snap.repo,
        "pr": None,
        "ref": snap.ref,
        "delivery_id": delivery_id,
        **(event_extra or {}),
    }
    await _recompute_ids(db, touched, actor=actor, extra=extra)
    return touched


# ── CI facts (check suites, commit statuses) ─────────────────────────────────────────────────


async def apply_ci_fact(
    db: AsyncSession,
    fact: CiFact,
    *,
    actor: Actor | None,
    delivery_id: str | None,
    now: datetime | None = None,
) -> None:
    """Record one CI fact on every PR link it belongs to (by PR number or by `(repo, head_sha)`,
    RESEARCH Pitfall 3). Facts for a sha other than the link's current head are ignored; per app
    (suites) or context (statuses) the newest `updated_at` wins. Writes `ci_changed` when the
    aggregate changes; turning `failure` notifies the assignees. Never moves a ticket. With
    `actor=None` each event is credited to the linked PR's author (`resolve_actor`, no capture)."""
    match = TicketGitLink.head_sha == fact.head_sha
    if fact.pr_numbers:
        match = or_(match, TicketGitLink.pr_number.in_(list(fact.pr_numbers)))
    rows = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.ticket_id,
                TicketGitLink.pr_number,
                TicketGitLink.ref,
                TicketGitLink.title,
                TicketGitLink.head_sha,
                TicketGitLink.ci_state,
                TicketGitLink.checks_json,
                TicketGitLink.author_login,
                TicketGitLink.author_github_id,
            )
            .where(
                TicketGitLink.kind == "pr",
                TicketGitLink.repo_full_name == fact.repo,
                match,
            )
            .order_by(TicketGitLink.id)
        )
    ).all()
    changed: list[tuple[Any, str]] = []
    for r in rows:
        if r.head_sha != fact.head_sha:
            # A fact for an older head, or one no PR row reached yet: the inbox row keeps it,
            # and `apply_pr_snapshot` folds it in when a snapshot reaches that head (WR-01).
            continue
        checks = fold_ci_fact(dict(r.checks_json or {}), fact)
        if checks is None:
            continue
        ci_state = ci_state_for(checks)
        await db.execute(
            update(TicketGitLink)
            .where(TicketGitLink.id == r.id)
            .values(checks_json=checks, ci_state=ci_state)
        )
        if ci_state != r.ci_state:
            changed.append((r, ci_state))
    await db.flush()
    await _ci_changed_events(
        db, changed, repo=fact.repo, actor=actor, delivery_id=delivery_id, now=now
    )


async def replace_ci(
    db: AsyncSession,
    *,
    repo: str,
    number: int,
    head_sha: str,
    facts: Sequence[CiFact],
    now: datetime,
    fetched_at: datetime | None = None,
) -> None:
    """Reconcile, when the token could read both check suites and statuses (WR-02): GitHub's
    answer replaces the CI dimension of the PR's rows at `head_sha` wholesale, so a stale
    `pending` (a suite that never completed, a status left pending) is cleared, and a sha with
    no completed suite and no status is `none`. Rows already at another head are left alone.
    Writes `ci_changed` like `apply_ci_fact`; credited to each PR's author.

    Newest wins, as on the fold path (WR-02 R2): the answer is as old as `fetched_at` (when the
    runner started asking for the CI), and the fetch phase can last minutes while the worker
    keeps applying deliveries. A stored entry for `head_sha` whose `updated_at` is after the
    fetch is kept over the answer, so a suite that completed meanwhile is never reset to the
    older answer."""
    answer = _empty_checks(head_sha)
    for fact in facts:
        if fact.head_sha == head_sha:
            answer = fold_ci_fact(answer, fact) or answer
    rows = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.ticket_id,
                TicketGitLink.pr_number,
                TicketGitLink.ref,
                TicketGitLink.title,
                TicketGitLink.ci_state,
                TicketGitLink.checks_json,
                TicketGitLink.author_login,
                TicketGitLink.author_github_id,
            )
            .where(
                TicketGitLink.kind == "pr",
                TicketGitLink.repo_full_name == repo,
                TicketGitLink.pr_number == number,
                TicketGitLink.head_sha == head_sha,
            )
            .order_by(TicketGitLink.id)
        )
    ).all()
    changed: list[tuple[Any, str]] = []
    for r in rows:
        checks = _newer_than_fetch(answer, r.checks_json, fetched_at)
        ci_state = ci_state_for(checks)
        if r.checks_json == checks and r.ci_state == ci_state:
            continue
        await db.execute(
            update(TicketGitLink)
            .where(TicketGitLink.id == r.id)
            .values(checks_json=checks, ci_state=ci_state)
        )
        if ci_state != r.ci_state:
            changed.append((r, ci_state))
    await db.flush()
    await _ci_changed_events(db, changed, repo=repo, actor=None, delivery_id=None, now=now)


def _newer_than_fetch(
    answer: dict[str, Any], stored: dict[str, Any] | None, fetched_at: datetime | None
) -> dict[str, Any]:
    """GitHub's CI `answer` for a head, with every entry of the `stored` checks for the same
    head that was updated after `fetched_at` folded back in (newest wins per app or context).
    Without `fetched_at` the answer alone. Pure."""
    if fetched_at is None or not isinstance(stored, dict):
        return answer
    if stored.get("head_sha") != answer.get("head_sha"):
        return answer
    merged = {**answer, "by_app": dict(answer["by_app"]), "statuses": dict(answer["statuses"])}
    for bucket in ("by_app", "statuses"):
        entries = stored.get(bucket)
        for name, entry in (entries if isinstance(entries, dict) else {}).items():
            at = _parse_iso(entry.get("updated_at")) if isinstance(entry, dict) else None
            if at is None or at <= fetched_at:
                continue
            current = merged[bucket].get(name)
            current_at = _parse_iso(current.get("updated_at")) if current else None
            if current_at is None or at > current_at:
                merged[bucket][name] = entry
    return merged


async def _ci_changed_events(
    db: AsyncSession,
    changed: Sequence[tuple[Any, str]],
    *,
    repo: str,
    actor: Actor | None,
    delivery_id: str | None,
    now: datetime | None,
) -> None:
    """One `ci_changed` GIT_LINK event per changed row; turning `failure` notifies the
    assignees. With `actor=None` each is credited to the row's PR author (no capture)."""
    authors: dict[int, User] = {}
    for r, ci_state in changed:
        credited: Actor
        if actor is not None:
            credited = actor
        elif r.author_github_id is None:
            credited = await user_service.github_system_user(db)
        else:
            if r.author_github_id not in authors:
                authors[r.author_github_id] = await resolve_actor(
                    db,
                    ActorRef(
                        login=r.author_login or "", github_id=r.author_github_id, is_bot=False
                    ),
                    sample_ref=r.ref,
                    now=now or datetime.now(UTC),
                    capture=False,
                )
            credited = authors[r.author_github_id]
        await _git_link_event(
            db,
            r.ticket_id,
            actor=credited,
            payload={
                "change": "ci_changed",
                "kind": "pr",
                "repo": repo,
                "pr": r.pr_number,
                "ref": r.ref,
                "title": r.title,
                "ci": ci_state,
                "source": "github",
                "delivery_id": delivery_id,
            },
            notify_assignees=ci_state == "failure",
        )


# ── Reviews ──────────────────────────────────────────────────────────────────────────────────


def _review_supersedes(fact: ReviewFact, current: Any) -> bool:
    """Newest `submitted_at` per reviewer wins; on a tie a dismissal wins (order-independent)."""
    if not isinstance(current, dict):
        return True
    at = _parse_iso(current.get("submitted_at"))
    if at is None or fact.submitted_at is None:
        return True
    if fact.submitted_at != at:
        return fact.submitted_at > at
    return fact.state == "dismissed" or current.get("state") != "dismissed"


def _review_entry(fact: ReviewFact) -> dict[str, Any]:
    """The per-reviewer entry of `reviews_json`, keyed by `str(reviewer.github_id)`."""
    return {
        "state": fact.state,
        "submitted_at": _iso(fact.submitted_at),
        "login": fact.reviewer.login,
    }


async def record_pr_review(db: AsyncSession, fact: ReviewFact, *, now: datetime) -> None:
    """Record one review on the PR store's row (Phase 12, D-02, D-04, D-17), whether or not the
    PR names a ticket. The newest review per reviewer is kept (`_review_supersedes`: newest
    `submitted_at`, a dismissal wins a tie), so a replay or a late older review changes nothing;
    `review_state` is recomputed with `review_state_for`. No row (the embedded snapshot normally
    created it first): nothing. `commented` never reaches here. Only flushes."""
    stored = (
        await db.execute(
            select(GithubPullRequest).where(
                GithubPullRequest.repo_full_name == fact.repo,
                GithubPullRequest.pr_number == fact.pr_number,
            )
        )
    ).scalar_one_or_none()
    if stored is None:
        return
    key = str(fact.reviewer.github_id)
    entry = _review_entry(fact)
    reviews = dict(stored.reviews_json or {})
    current = reviews.get(key)
    if current == entry or not _review_supersedes(fact, current):
        return
    reviews[key] = entry
    stored.reviews_json = reviews
    stored.review_state = review_state_for(stored.state, bool(stored.draft), reviews)
    stored.updated_at = now
    await db.flush()


async def apply_review_fact(
    db: AsyncSession, fact: ReviewFact, *, actor: Actor, delivery_id: str | None
) -> None:
    """Record one review on the PR store's row (`record_pr_review`, Phase 12) and on every link
    of its PR. `commented` changes nothing. Writes `review_changed` when a link's review state
    changes; turning `changes_requested` notifies the assignees. Never moves a ticket."""
    if fact.state == "commented":
        return
    # The store first: a review of a PR with no ticket link must still reach it.
    await record_pr_review(db, fact, now=datetime.now(UTC))
    rows = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.ticket_id,
                TicketGitLink.ref,
                TicketGitLink.title,
                TicketGitLink.state,
                TicketGitLink.draft,
                TicketGitLink.review_state,
                TicketGitLink.reviews_json,
            )
            .where(
                TicketGitLink.kind == "pr",
                TicketGitLink.repo_full_name == fact.repo,
                TicketGitLink.pr_number == fact.pr_number,
            )
            .order_by(TicketGitLink.id)
        )
    ).all()
    key = str(fact.reviewer.github_id)
    entry = _review_entry(fact)
    changed: list[tuple[Any, str]] = []
    for r in rows:
        reviews = dict(r.reviews_json or {})
        current = reviews.get(key)
        if current == entry or not _review_supersedes(fact, current):
            continue
        reviews[key] = entry
        review_state = review_state_for(r.state, bool(r.draft), reviews)
        await db.execute(
            update(TicketGitLink)
            .where(TicketGitLink.id == r.id)
            .values(reviews_json=reviews, review_state=review_state)
        )
        if review_state != r.review_state:
            changed.append((r, review_state))
    await db.flush()
    for r, review_state in changed:
        await _git_link_event(
            db,
            r.ticket_id,
            actor=actor,
            payload={
                "change": "review_changed",
                "kind": "pr",
                "repo": fact.repo,
                "pr": fact.pr_number,
                "ref": r.ref,
                "title": r.title,
                "review": review_state,
                "source": "github",
                "delivery_id": delivery_id,
            },
            notify_assignees=review_state == "changes_requested",
        )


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
    3. else an open draft PR, a pushed branch (existing or since deleted: a delete proves the
       push, so a delete that arrives before the push ends where the push would) or a PR closed
       unmerged → IN_PROGRESS;
    4. else nothing.

    Guards (D-16 as amended): BLOCKED, WONTFIX, IDEA and DONE never change; moves are forward
    only, except IN_REVIEW → IN_PROGRESS in the one unit that saw a driving PR close unmerged
    (`closed_unmerged_now`). Applying the result and recomputing again returns None.
    """
    if current in UNTOUCHED or current not in FORWARD:
        return None
    target = unguarded_target(links)
    if target is None or target == current:
        return None
    if FORWARD[target] > FORWARD[current]:
        return target
    # The one backward move: only in the unit that saw a driving PR close unmerged, and only if
    # such a PR is among the links (a stray flag alone never moves a ticket back).
    closed_pr = any(link.drives and link.kind == "pr" and link.state == "closed" for link in links)
    if current == "IN_REVIEW" and target == "IN_PROGRESS" and closed_unmerged_now and closed_pr:
        return target
    return None


def unguarded_target(links: Sequence[LinkFacts]) -> str | None:
    """The status the driving links point at, before any guard (rules 1-4 of `desired_status`).
    Pure. Reconcile uses it to say a protected ticket was held back (D-22)."""
    driving = [link for link in links if link.drives and link.state != "unknown"]
    prs = [link for link in driving if link.kind == "pr"]
    open_prs = [p for p in prs if p.state == "open"]
    merged_default = any(p.state == "merged" and p.base_ref == p.default_branch for p in prs)
    merged_other = any(p.state == "merged" and p.base_ref != p.default_branch for p in prs)
    if merged_default and not open_prs:
        return "DONE"
    if any(not p.draft for p in open_prs) or merged_other:
        return "IN_REVIEW"
    if (
        open_prs
        or any(link.kind == "branch" for link in driving)
        or any(p.state == "closed" for p in prs)
    ):
        return "IN_PROGRESS"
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


# ── Read side: a ticket's Development data and the PR summary on ticket rows (D-25) ──────────
#
# Stored snapshots only: nothing here calls GitHub or writes a row. REST
# (`GET /tickets/{ref}/development`, `TicketResponse.pr`) and MCP (`ticket_dev_status`, 04-14)
# read the same functions.

_GITHUB = "https://github.com"

# Edge 13: ready open, draft, merged, closed (unknown last) within driving, then linked-only.
_DEV_PR_RANK = {"open": 0, "draft": 1, "merged": 2, "closed": 3, "unknown": 4}
# D-25: the most advanced driving PR, merged > open ready > draft > closed.
_SUMMARY_RANK = {"merged": 0, "open": 1, "draft": 2, "closed": 3}


@dataclass(frozen=True)
class DevelopmentView:
    """A ticket's branches and PRs in the server-defined order (Edge 13)."""

    ticket_key: str
    pull_requests: list[DevPullRequest]
    branches: list[DevBranch]


def _pr_phase(state: str, draft: bool) -> str:
    """`open` (ready), `draft`, `merged`, `closed` or `unknown`."""
    if state == "open":
        return "draft" if draft else "open"
    return state


def merged_into_default(state: str, base_ref: str | None, default_branch: str | None) -> bool:
    """Whether a PR counts as merged for DONE: the same test `desired_status` applies (D-15)."""
    return state == "merged" and base_ref == default_branch


def _stamp(link: TicketGitLink) -> datetime:
    return link.gh_updated_at or link.updated_at


def _repo_name(repo: str) -> str:
    return repo.split("/", 1)[-1]


def branch_url(repo: str, ref: str) -> str:
    """`https://github.com/{repo}/tree/{ref}`, escaped, so a ref can never leave the path."""
    return f"{_GITHUB}/{quote(repo, safe='/')}/tree/{quote(ref, safe='/')}"


async def _match_accounts(
    db: AsyncSession, accounts: Sequence[tuple[int | None, str | None]]
) -> list[User | None]:
    """The mapped teammate behind each GitHub account `(numeric id, login)`, in one users query
    and in the input order: a user whose bound `github_user_id` is the account's id, else one
    whose `github_login` matches case-insensitively and is not bound to another id. The system
    user is never matched. Read-only: binds nothing and captures nothing (unlike
    `resolve_actor`). Inactive users are matched; callers that must skip them do."""
    ids = {gid for gid, _ in accounts if gid is not None}
    logins = {login.lower() for _, login in accounts if login}
    users: list[User] = []
    if ids or logins:
        conditions = []
        if ids:
            conditions.append(User.github_user_id.in_(sorted(ids)))
        if logins:
            conditions.append(func.lower(User.github_login).in_(sorted(logins)))
        rows = await db.execute(
            select(User).where(User.is_system.is_(False), or_(*conditions)).order_by(User.id)
        )
        users = list(rows.scalars())
    by_id = {u.github_user_id: u for u in users if u.github_user_id is not None}
    by_login: dict[str, User] = {}
    for u in users:
        if u.github_login:
            by_login.setdefault(u.github_login.lower(), u)

    out: list[User | None] = []
    for gid, login in accounts:
        user = by_id.get(gid) if gid is not None else None
        if user is None and login:
            held = by_login.get(login.lower())
            if held is not None and (
                held.github_user_id is None or gid is None or held.github_user_id == gid
            ):
                user = held
        out.append(user)
    return out


async def _authors(db: AsyncSession, links: Sequence[TicketGitLink]) -> dict[int, GitAuthor]:
    """The mapped teammate behind each link's GitHub account (`_match_accounts`)."""
    users = await _match_accounts(
        db, [(link.author_github_id, link.author_login) for link in links]
    )
    return {
        link.id: GitAuthor(
            login=link.author_login,
            user_id=user.id if user is not None else None,
            name=user.name if user is not None else None,
        )
        for link, user in zip(links, users, strict=True)
    }


async def development(db: AsyncSession, ticket: Ticket) -> DevelopmentView:
    """The ticket's PRs and branches from stored snapshots (D-25), in the Edge 13 order:

    - PRs: driving before linked-only; within each, ready open, draft, merged, closed (unknown
      last); newest GitHub update first; ties by PR number, then repo;
    - branches: driving before linked-only, existing before deleted, then by name (repo, id as
      the last tie-breakers). A branch that is the head of a listed PR is not repeated.
    """
    links = list(
        (
            await db.execute(
                select(TicketGitLink)
                .where(TicketGitLink.ticket_id == ticket.id)
                .order_by(TicketGitLink.id)
            )
        ).scalars()
    )
    prs = [link for link in links if link.kind == "pr"]
    heads = {(p.repo_full_name, p.ref) for p in prs}
    branches = [
        link
        for link in links
        if link.kind == "branch" and (link.repo_full_name, link.ref) not in heads
    ]
    authors = await _authors(db, [*prs, *branches])

    prs.sort(
        key=lambda p: (
            not p.drives,
            _DEV_PR_RANK.get(_pr_phase(p.state, p.draft), len(_DEV_PR_RANK)),
            -_stamp(p).timestamp(),
            p.pr_number or 0,
            p.repo_full_name,
            p.id,
        )
    )
    branches.sort(key=lambda b: (not b.drives, b.state != "open", b.ref, b.repo_full_name, b.id))
    return DevelopmentView(
        ticket_key=format_ticket_key(ticket.id),
        pull_requests=[
            DevPullRequest(
                id=p.id,
                repo=p.repo_full_name,
                repo_name=_repo_name(p.repo_full_name),
                number=p.pr_number or 0,
                title=p.title,
                url=p.url,
                state=p.state,
                draft=bool(p.draft),
                head_ref=p.ref,
                base_ref=p.base_ref,
                default_branch=p.default_branch,
                merged_into_default=merged_into_default(p.state, p.base_ref, p.default_branch),
                review_state=p.review_state,
                ci_state=p.ci_state,
                is_revert=bool(p.is_revert),
                drives=bool(p.drives),
                source=p.source,
                author=authors[p.id],
                updated_at=_stamp(p),
            )
            for p in prs
        ],
        branches=[
            DevBranch(
                id=b.id,
                repo=b.repo_full_name,
                repo_name=_repo_name(b.repo_full_name),
                ref=b.ref,
                url=branch_url(b.repo_full_name, b.ref),
                exists=b.state == "open",
                drives=bool(b.drives),
                author=authors[b.id],
                updated_at=_stamp(b),
            )
            for b in branches
        ],
    )


async def pr_summaries(db: AsyncSession, ticket_ids: Iterable[int]) -> dict[int, PrSummary]:
    """`{ticket_id: PrSummary}` for every ticket with at least one driving PR, in one
    `ticket_git_links` query for the whole page (D-25, T-04-21).

    Only driving, non-revert PRs in a known state count; the chosen PR is the most advanced
    (merged > open ready > draft > closed; newest update, then PR number, then repo break
    ties) and lends its review and CI state. Tickets with only linked-only or revert PRs, or no
    links, are absent (their rows carry `pr: null`).
    """
    wanted = sorted(set(ticket_ids))
    if not wanted:
        return {}
    rows = (
        await db.execute(
            select(
                TicketGitLink.ticket_id,
                TicketGitLink.repo_full_name,
                TicketGitLink.pr_number,
                TicketGitLink.state,
                TicketGitLink.draft,
                TicketGitLink.review_state,
                TicketGitLink.ci_state,
                TicketGitLink.gh_updated_at,
                TicketGitLink.updated_at,
            ).where(
                TicketGitLink.ticket_id.in_(wanted),
                TicketGitLink.kind == "pr",
                TicketGitLink.drives.is_(True),
                TicketGitLink.is_revert.is_(False),
                TicketGitLink.state.in_(("open", "closed", "merged")),
            )
        )
    ).all()
    grouped: dict[int, list[Any]] = {}
    for r in rows:
        grouped.setdefault(r.ticket_id, []).append(r)
    out: dict[int, PrSummary] = {}
    for ticket_id, prs in grouped.items():
        best = min(
            prs,
            key=lambda r: (
                _SUMMARY_RANK[_pr_phase(r.state, bool(r.draft))],
                -(r.gh_updated_at or r.updated_at).timestamp(),
                r.pr_number or 0,
                r.repo_full_name,
            ),
        )
        out[ticket_id] = PrSummary(
            count=len(prs),
            state=_pr_phase(best.state, bool(best.draft)),
            review=best.review_state,
            ci=best.ci_state,
        )
    return out


async def merged_prs_for(db: AsyncSession, ticket_ids: Iterable[int]) -> dict[int, list[int]]:
    """`{ticket_id: [PR number, …]}` (number order, once each) of the driving, non-revert, merged
    PRs of each ticket, for the Friday draft's «Что сделано» suffix (D-27). Tickets without one
    are absent. One `ticket_git_links` query."""
    wanted = sorted(set(ticket_ids))
    if not wanted:
        return {}
    rows = (
        await db.execute(
            select(TicketGitLink.ticket_id, TicketGitLink.pr_number).where(
                TicketGitLink.ticket_id.in_(wanted),
                TicketGitLink.kind == "pr",
                TicketGitLink.drives.is_(True),
                TicketGitLink.is_revert.is_(False),
                TicketGitLink.state == "merged",
                TicketGitLink.pr_number.is_not(None),
            )
        )
    ).all()
    out: dict[int, set[int]] = {}
    for r in rows:
        out.setdefault(r.ticket_id, set()).add(r.pr_number)
    return {tid: sorted(numbers) for tid, numbers in out.items()}


# ── Team read model rows (D-26) ──────────────────────────────────────────────────────────────
#
# PRs here are rows on work, never numbers on people (Phase 3 anti-surveillance rule): nothing
# counts, sums or orders people by their PRs. `team_query_service` and My work read these.


@dataclass(frozen=True)
class TeamPrRow:
    """One open PR (grouped over its ticket links) for the team read model."""

    repo: str
    number: int
    title: str | None
    url: str | None
    state: str  # `open` (ready) or `draft`
    review_state: str
    ci_state: str
    head_ref: str
    ticket_keys: tuple[str, ...]  # driving tickets first, then by ticket id
    author: GitAuthor
    ready_at: datetime | None  # the earliest instant any of its links saw it ready
    updated_at: datetime
    waiting_days: int | None = None
    requested_on: date | None = None

    @property
    def repo_name(self) -> str:
        return _repo_name(self.repo)


@dataclass(frozen=True)
class _OpenPr:
    """The freshest link of one open PR, with every link of it."""

    rep: TicketGitLink
    links: tuple[TicketGitLink, ...]


async def _open_prs(db: AsyncSession) -> list[_OpenPr]:
    """Every open PR in one `ticket_git_links` query, grouped per (repo, number)."""
    links = (
        await db.execute(
            select(TicketGitLink)
            .where(TicketGitLink.kind == "pr", TicketGitLink.state == "open")
            .order_by(TicketGitLink.id)
        )
    ).scalars()
    grouped: dict[tuple[str, int], list[TicketGitLink]] = {}
    for link in links:
        grouped.setdefault((link.repo_full_name, link.pr_number or 0), []).append(link)
    return [
        _OpenPr(
            rep=max(group, key=lambda r: (_stamp(r), r.updated_at, r.id)),
            links=tuple(group),
        )
        for group in grouped.values()
    ]


def _team_pr_row(pr: _OpenPr, author: GitAuthor, **extra: Any) -> TeamPrRow:
    rep = pr.rep
    ready = [link.ready_at for link in pr.links if link.ready_at is not None]
    ordered = sorted(pr.links, key=lambda link: (not link.drives, link.ticket_id))
    return TeamPrRow(
        repo=rep.repo_full_name,
        number=rep.pr_number or 0,
        title=rep.title,
        url=rep.url,
        state=_pr_phase(rep.state, bool(rep.draft)),
        review_state=rep.review_state,
        ci_state=rep.ci_state,
        head_ref=rep.ref,
        ticket_keys=tuple(dict.fromkeys(format_ticket_key(link.ticket_id) for link in ordered)),
        author=author,
        ready_at=min(ready) if ready else None,
        updated_at=_stamp(rep),
        **extra,
    )


def _newest_first(row: TeamPrRow) -> tuple[Any, ...]:
    """A person's PRs: ready before draft, newest update first, then number and repo."""
    return (row.state != "open", -row.updated_at.timestamp(), row.number, row.repo)


async def open_prs_by_user(db: AsyncSession, users: Iterable[User]) -> dict[int, list[TeamPrRow]]:
    """`{user_id: [TeamPrRow]}`: each given user's open ready and draft PRs as author, matched by
    the bound numeric GitHub id, else (before binding) by a case-insensitive login (`_authors`).
    Users with no open PR are absent. One `ticket_git_links` query and one users query."""
    wanted = {u.id for u in users}
    prs = await _open_prs(db)
    authors = await _authors(db, [pr.rep for pr in prs])
    out: dict[int, list[TeamPrRow]] = {}
    for pr in prs:
        author = authors[pr.rep.id]
        if author.user_id in wanted:
            out.setdefault(author.user_id, []).append(_team_pr_row(pr, author))
    for rows in out.values():
        rows.sort(key=_newest_first)
    return out


async def authored_open_prs(db: AsyncSession, user: User, *, today: date) -> list[TeamPrRow]:
    """`user`'s own open ready and draft PRs as author (the `open_prs_by_user` matching: bound
    numeric id, else a case-insensitive login before binding), for the Friday draft's GitHub
    hints (D-27). A ready PR whose review state is `review_required` carries `waiting_days` as in
    `prs_waiting_review` (whole TEAM_TZ days since it became ready, else since the tracker first
    saw it); others carry None. Oldest ready first, then repo and number. One `ticket_git_links`
    query and one users query."""
    from .team_query_service import team_date  # local: team_query_service imports this module

    prs = await _open_prs(db)
    authors = await _authors(db, [pr.rep for pr in prs])
    mine: list[tuple[float, TeamPrRow]] = []
    for pr in prs:
        author = authors[pr.rep.id]
        if author.user_id != user.id:
            continue
        ready = min((link.ready_at or link.created_at for link in pr.links), key=_ts)
        waiting = None
        if not pr.rep.draft and pr.rep.review_state == "review_required":
            waiting = max(0, (today - team_date(ready)).days)
        mine.append((_ts(ready), _team_pr_row(pr, author, waiting_days=waiting)))
    mine.sort(key=lambda item: (item[0], item[1].repo, item[1].number))
    return [row for _, row in mine]


async def prs_waiting_review(db: AsyncSession, *, today: date) -> list[TeamPrRow]:
    """Open ready PRs whose review state is `review_required` (a ready PR with no verdict waits,
    whether or not anyone was requested), oldest ready first, with `waiting_days` = whole
    TEAM_TZ days from the day it became ready to `today`. Unmapped authors are listed too
    (`author.user_id` null). One `ticket_git_links` query and one users query."""
    from .team_query_service import team_date  # local: team_query_service imports this module

    prs = [
        pr
        for pr in await _open_prs(db)
        if not pr.rep.draft and pr.rep.review_state == "review_required"
    ]
    authors = await _authors(db, [pr.rep for pr in prs])
    waiting: list[tuple[float, TeamPrRow]] = []
    for pr in prs:
        # A link stored before `ready_at` existed falls back to when the tracker first saw it.
        ready = min((link.ready_at or link.created_at for link in pr.links), key=_ts)
        row = _team_pr_row(
            pr, authors[pr.rep.id], waiting_days=max(0, (today - team_date(ready)).days)
        )
        waiting.append((_ts(ready), row))
    waiting.sort(key=lambda item: (item[0], item[1].repo, item[1].number))
    return [row for _, row in waiting]


def _ts(dt: datetime) -> float:
    return dt.timestamp()


async def review_requests_for(db: AsyncSession, user: User) -> list[TeamPrRow]:
    """Open PRs (ready or draft) where `user` is a requested reviewer: an entry of
    `requested_reviewers_json` with the user's bound numeric id, or (unbound entry or unbound
    user) the user's `github_login` ignoring case. `requested_on` is the TEAM_TZ day of the
    entry's `requested_at`, else of the snapshot. Oldest request first. A user without a handle
    has none. One `ticket_git_links` query and one users query."""
    from .team_query_service import team_date  # local: team_query_service imports this module

    login = (user.github_login or "").lower()
    if not login:
        return []
    gid = user.github_user_id

    def requested_at(link: TicketGitLink) -> datetime | None:
        for entry in link.requested_reviewers_json or []:
            if not isinstance(entry, dict):
                continue
            eid, elogin = entry.get("id"), entry.get("login")
            by_id = gid is not None and eid == gid
            by_login = (
                isinstance(elogin, str)
                and elogin.lower() == login
                and (gid is None or eid is None or eid == gid)
            )
            if by_id or by_login:
                return _parse_iso(entry.get("requested_at")) or _stamp(link)
        return None

    asked: list[tuple[_OpenPr, datetime]] = []
    for pr in await _open_prs(db):
        when = requested_at(pr.rep)
        if when is not None:
            asked.append((pr, when))
    authors = await _authors(db, [pr.rep for pr, _ in asked])
    rows = [
        (
            _ts(when),
            _team_pr_row(pr, authors[pr.rep.id], requested_on=team_date(when)),
        )
        for pr, when in asked
    ]
    rows.sort(key=lambda item: (item[0], item[1].repo, item[1].number))
    return [row for _, row in rows]


# ── Reconcile (D-22): scope, recompute from stored snapshots, apply refetched snapshots ───────
#
# `worker/runners.reconcile` drives these: it reads the scope in one short session, fetches from
# GitHub (with a token) with no session open, then calls `recompute_stored` / `apply_reconciled`
# once per ticket, each in its own short transaction. Moves are credited to the author of the
# driving link (the PR author, or the branch's last pusher), never to the lead who asked.

# Labels every STATUS_CHANGE a reconcile causes (on top of the `source: github` webhook labels).
RECONCILE_EXTRA: dict[str, Any] = {"source": "github", "via": "reconcile"}
# Statuses "resync all" leaves out of its scope (one named ticket is always checked).
_SETTLED: frozenset[str] = frozenset({"DONE", "WONTFIX"})


@dataclass(frozen=True)
class ScopePr:
    repo: str
    number: int


@dataclass(frozen=True)
class ScopeBranch:
    repo: str
    ref: str


@dataclass(frozen=True)
class ScopeTicket:
    ticket_id: int
    key: str
    prs: tuple[ScopePr, ...]
    branches: tuple[ScopeBranch, ...]


@dataclass(frozen=True)
class ReconcileScope:
    """What one reconcile looks at: the tickets (id order) with their PR and branch links, and
    the distinct repos (for resync all: every repo any stored link names, whose open PRs the
    runner lists). `single` is true for a resync of one named ticket."""

    tickets: tuple[ScopeTicket, ...]
    repos: tuple[str, ...]
    single: bool


@dataclass(frozen=True)
class TicketOutcome:
    """What a reconcile did to one ticket: `moved = (from, to)`, or `held = status` when the
    links point elsewhere but the status is protected (BLOCKED, WONTFIX, IDEA, DONE), or
    neither (already up to date, or the ticket was deleted meanwhile)."""

    ticket_id: int
    key: str
    moved: tuple[str, str] | None = None
    held: str | None = None


async def reconcile_scope(
    db: AsyncSession, *, actor: Actor, ticket_ref: str | int | None
) -> ReconcileScope:
    """The tickets a reconcile covers. Lead only, checked before any lookup (a member gets 403
    even for a missing ticket). `ticket_ref` names one ticket (422 `invalid_ticket_key` if
    malformed, 404 `not_found` if missing), whatever its status and links; `None` selects every
    ticket with any link whose status is not DONE or WONTFIX. Reads only."""
    require_lead(actor)
    if ticket_ref is not None:
        ids = [(await ticket_service.get_ticket_by_ref(db, ticket_ref)).id]
    else:
        rows = await db.execute(
            select(TicketGitLink.ticket_id)
            .join(Ticket, Ticket.id == TicketGitLink.ticket_id)
            .where(Ticket.status.not_in(sorted(_SETTLED)))
            .distinct()
        )
        ids = sorted(rows.scalars())
    links = (
        (
            await db.execute(
                select(
                    TicketGitLink.ticket_id,
                    TicketGitLink.kind,
                    TicketGitLink.repo_full_name,
                    TicketGitLink.pr_number,
                    TicketGitLink.ref,
                )
                .where(TicketGitLink.ticket_id.in_(ids))
                .order_by(TicketGitLink.id)
            )
        ).all()
        if ids
        else []
    )
    prs: dict[int, list[ScopePr]] = {i: [] for i in ids}
    branches: dict[int, list[ScopeBranch]] = {i: [] for i in ids}
    for r in links:
        if r.kind == "pr" and r.pr_number is not None:
            prs[r.ticket_id].append(ScopePr(repo=r.repo_full_name, number=r.pr_number))
        elif r.kind == "branch":
            branches[r.ticket_id].append(ScopeBranch(repo=r.repo_full_name, ref=r.ref))
    repos = {r.repo_full_name for r in links}
    if ticket_ref is None:
        # Resync all lists the open PRs of every repo the tracker knows (`list_open_pulls`),
        # including those whose only links sit on settled tickets.
        repos |= set((await db.execute(select(TicketGitLink.repo_full_name).distinct())).scalars())
    return ReconcileScope(
        tickets=tuple(
            ScopeTicket(
                ticket_id=i,
                key=format_ticket_key(i),
                prs=tuple(prs[i]),
                branches=tuple(branches[i]),
            )
            for i in ids
        ),
        repos=tuple(sorted(repos)),
        single=ticket_ref is not None,
    )


# Which driving link a target comes from, most telling first (the credit for a reconcile move).
_CREDIT_ORDER: dict[str, tuple[tuple[str, str], ...]] = {
    "DONE": (("pr", "merged_default"),),
    "IN_REVIEW": (("pr", "ready"), ("pr", "merged_other")),
    "IN_PROGRESS": (("pr", "draft"), ("pr", "closed"), ("branch", "any")),
}


def _credit_shape(kind: str, state: str, draft: bool, base: str | None, default: str | None) -> str:
    if kind == "branch":
        return "any"
    if state == "merged":
        return "merged_default" if base == default else "merged_other"
    if state == "open":
        return "draft" if draft else "ready"
    return state


async def _driving_author(db: AsyncSession, ticket_id: int, target: str, *, now: datetime) -> User:
    """The teammate behind the driving link that points the ticket at `target` (the newest such
    link), resolved like a delivery's author without queueing an unmapped account; the `github`
    system user when that account is unknown or the link has no author."""
    rows = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.kind,
                TicketGitLink.state,
                TicketGitLink.draft,
                TicketGitLink.base_ref,
                TicketGitLink.default_branch,
                TicketGitLink.ref,
                TicketGitLink.author_login,
                TicketGitLink.author_github_id,
                TicketGitLink.gh_updated_at,
            ).where(
                TicketGitLink.ticket_id == ticket_id,
                TicketGitLink.drives.is_(True),
                TicketGitLink.state != "unknown",
            )
        )
    ).all()
    shaped = [
        (r, (r.kind, _credit_shape(r.kind, r.state, bool(r.draft), r.base_ref, r.default_branch)))
        for r in rows
    ]
    best = None
    for wanted in _CREDIT_ORDER.get(target, ()):
        matching = [r for r, shape in shaped if shape == wanted]
        if matching:
            best = max(matching, key=lambda r: (r.gh_updated_at is not None, r.gh_updated_at, r.id))
            break
    if best is None or best.author_github_id is None:
        return await user_service.github_system_user(db)
    return await resolve_actor(
        db,
        ActorRef(login=best.author_login or "", github_id=best.author_github_id, is_bot=False),
        sample_ref=best.ref,
        now=now,
        capture=False,
    )


async def _settle(db: AsyncSession, ticket: Ticket, *, before: str, now: datetime) -> TicketOutcome:
    """Recompute `ticket` from its stored links (a move credited to the driving link's author)
    and say what happened since `before`. Only flushes."""
    links = await link_facts(db, ticket.id)
    target = desired_status(ticket.status, links, closed_unmerged_now=False)
    if target is not None:
        actor = await _driving_author(db, ticket.id, target, now=now)
        await recompute(db, ticket, actor=actor, closed_unmerged_now=False, extra=RECONCILE_EXTRA)
    key = format_ticket_key(ticket.id)
    if ticket.status != before:
        return TicketOutcome(ticket_id=ticket.id, key=key, moved=(before, ticket.status))
    if ticket.status in UNTOUCHED:
        wanted = unguarded_target(links)
        if wanted is not None and wanted != ticket.status:
            return TicketOutcome(ticket_id=ticket.id, key=key, held=ticket.status)
    return TicketOutcome(ticket_id=ticket.id, key=key)


async def recompute_stored(db: AsyncSession, *, ticket_id: int, now: datetime) -> TicketOutcome:
    """Reconcile without a token (D-24): recompute one ticket from the snapshots the tracker
    already holds. A ticket behind its links moves (forward only, never out of a protected
    status), labelled `via: reconcile` and credited to the driving PR's author. Only flushes."""
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:  # deleted after the scope was read
        return TicketOutcome(ticket_id=ticket_id, key=format_ticket_key(ticket_id))
    return await _settle(db, ticket, before=ticket.status, now=now)


@dataclass(frozen=True)
class FetchedPr:
    """One PR as GitHub reports it now: the snapshot, its submitted reviews and the CI facts for
    its head sha (only commit statuses when the token may not read check suites). `ci_complete`
    is true when both check suites and statuses were read, so `ci` is GitHub's whole CI answer
    for the head and replaces the stored one (WR-02)."""

    snapshot: PrSnapshot
    reviews: tuple[ReviewFact, ...]
    ci: tuple[CiFact, ...]
    ci_complete: bool = False
    # When the runner started asking for the CI: stored CI entries updated after it are newer
    # than the answer and are kept (WR-02 R2). None: no such guard.
    fetched_at: datetime | None = None


@dataclass(frozen=True)
class FetchedBranch:
    repo: str
    ref: str
    exists: bool


@dataclass(frozen=True)
class FetchedTicket:
    """Everything a reconcile fetched for one ticket's links."""

    ticket_id: int
    prs: tuple[FetchedPr, ...]
    branches: tuple[FetchedBranch, ...]


async def _apply_branch_existence(
    db: AsyncSession, fetched: FetchedBranch, *, now: datetime
) -> None:
    """Feed a refetched branch's existence through `apply_branch_snapshot` when it differs from
    the stored state (a delete or a re-create the webhooks missed). The stored link lends the
    rest of the snapshot (last pusher, sha, flags); keys are empty, so no new ticket links."""
    rows = (
        await db.execute(
            select(
                TicketGitLink.id,
                TicketGitLink.state,
                TicketGitLink.head_sha,
                TicketGitLink.is_revert,
                TicketGitLink.default_branch,
                TicketGitLink.url,
                TicketGitLink.author_login,
                TicketGitLink.author_github_id,
                TicketGitLink.gh_updated_at,
            ).where(
                TicketGitLink.kind == "branch",
                TicketGitLink.repo_full_name == fetched.repo,
                TicketGitLink.ref == fetched.ref,
            )
        )
    ).all()
    if not rows:
        return
    newest = max(rows, key=lambda r: (r.gh_updated_at is not None, r.gh_updated_at, r.id))
    if (newest.state != "closed") == fetched.exists:
        return
    # The stored pusher stays the link's author: the snapshot writes these back as they are
    # (None stays None when the pusher was never known; then the move credits `github`).
    sender = ActorRef(login=newest.author_login, github_id=newest.author_github_id, is_bot=False)
    if newest.author_github_id is None:
        actor: Actor = await user_service.github_system_user(db)
    else:
        actor = await resolve_actor(db, sender, sample_ref=fetched.ref, now=now, capture=False)
    snap = BranchSnapshot(
        repo=fetched.repo,
        ref=fetched.ref,
        ref_type="branch",
        exists=fetched.exists,
        head_sha=newest.head_sha if fetched.exists else None,
        sender=sender,
        updated_at=now,
        drive_keys=frozenset(),
        link_keys=frozenset(),
        is_revert=bool(newest.is_revert),
        default_branch=newest.default_branch,
        url=newest.url,
    )
    await apply_branch_snapshot(
        db, snap, actor=actor, delivery_id=None, source="reconcile", event_extra=RECONCILE_EXTRA
    )


async def apply_reconciled(
    db: AsyncSession, *, ticket_id: int, fetched: FetchedTicket, now: datetime
) -> TicketOutcome:
    """Reconcile with a token (D-22): apply what GitHub reports now for one ticket's links
    through the webhook path, then recompute. Only flushes; the runner fetched everything before
    this transaction began.

    Each PR snapshot goes through `apply_pr_snapshot` (credited to the PR author; staleness
    rules as for deliveries; `closed_unmerged_now` comes from the stored-vs-fetched transition,
    so a PR that closed unmerged while the deliveries were lost moves IN_REVIEW → IN_PROGRESS
    here), then its reviews (`apply_review_fact`, credited to each reviewer) and CI: with
    `ci_complete` GitHub's answer replaces the stored CI of the head (`replace_ci`, so a stale
    `pending` clears, WR-02; entries stored after the fetch are kept, and the snapshot seeds
    only from inbox facts newer than the fetch, WR-02 R2); otherwise the facts are folded in
    (`apply_ci_fact`; the stored suites stay when the token may not read them). Branches whose
    existence changed go through `apply_branch_snapshot`. New links are `source: reconcile`; every move is
    labelled `via: reconcile`. Returns `moved` or `held` like `recompute_stored`."""
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        return TicketOutcome(ticket_id=ticket_id, key=format_ticket_key(ticket_id))
    before = ticket.status
    for pr in fetched.prs:
        snap = pr.snapshot
        author = await resolve_actor(db, snap.author, sample_ref=snap.head_ref, now=now)
        complete = pr.ci_complete and bool(snap.head_sha)
        await apply_pr_snapshot(
            db,
            snap,
            actor=author,
            delivery_id=None,
            source="reconcile",
            event_extra=RECONCILE_EXTRA,
            ci_seed_after=pr.fetched_at if complete else None,
        )
        for review in pr.reviews:
            reviewer = await resolve_actor(db, review.reviewer, sample_ref=snap.head_ref, now=now)
            await apply_review_fact(db, review, actor=reviewer, delivery_id=None)
        if complete:
            await replace_ci(
                db,
                repo=snap.repo,
                number=snap.number,
                head_sha=snap.head_sha,
                facts=pr.ci,
                now=now,
                fetched_at=pr.fetched_at,
            )
        else:
            for fact in pr.ci:
                await apply_ci_fact(db, fact, actor=None, delivery_id=None, now=now)
    for branch in fetched.branches:
        await _apply_branch_existence(db, branch, now=now)
    return await _settle(db, ticket, before=before, now=now)


async def apply_discovered(
    db: AsyncSession, *, snap: PrSnapshot, now: datetime
) -> list[TicketOutcome]:
    """Resync all, discovery (D-22, RESEARCH Pattern 8): an open PR that GitHub lists for a
    known repo but the scope did not cover, typically one whose `opened` delivery was lost. It
    goes through `apply_pr_snapshot` exactly like a delivery (its keys decide the tickets; new
    links `source: reconcile`, moves `via: reconcile`, credited to the PR author), then each
    ticket it touched is settled. A PR that names no ticket is still stored in the PR store
    (`record_pr_snapshot`, source `reconcile`, Phase 12). Returns one outcome per touched ticket
    that was not DONE or WONTFIX before (those stay out of resync all). Only flushes."""
    drive, link = github_keys.pr_keys(snap.head_ref, snap.title, snap.body)
    stored = set(
        (
            await db.execute(
                select(TicketGitLink.ticket_id).where(
                    TicketGitLink.kind == "pr",
                    TicketGitLink.repo_full_name == snap.repo,
                    TicketGitLink.pr_number == snap.number,
                )
            )
        ).scalars()
    )
    named = drive | link | await _driving_branch_tickets(db, snap.repo, snap.head_ref)
    candidates = await _existing_ticket_ids(db, named) | stored
    if not candidates:
        # Names no ticket: nothing to link, but the PR store keeps it (Phase 12, D-04).
        await record_pr_snapshot(db, snap, now=now, source="reconcile")
        return []
    before = dict(
        (await db.execute(select(Ticket.id, Ticket.status).where(Ticket.id.in_(candidates)))).all()
    )
    author = await resolve_actor(db, snap.author, sample_ref=snap.head_ref, now=now)
    applied = await apply_pr_snapshot(
        db, snap, actor=author, delivery_id=None, source="reconcile", event_extra=RECONCILE_EXTRA
    )
    outcomes: list[TicketOutcome] = []
    for ticket_id in sorted(applied):
        status = before.get(ticket_id)
        ticket = await db.get(Ticket, ticket_id)
        if ticket is None or status is None or status in _SETTLED:
            continue
        outcomes.append(await _settle(db, ticket, before=status, now=now))
    return outcomes


# ── Lead status (D-07, D-23, D-24) ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class GithubStatusView:
    org: str
    webhook_configured: bool
    token_configured: bool
    sweep_configured: bool
    worker: WorkerHealth
    queue: QueueCounts
    unmapped_count: int
    last_delivery: LastDelivery | None


def token_configured() -> bool:
    return bool(settings.GITHUB_TOKEN)


def sweep_configured() -> bool:
    """The missed-delivery sweep needs the token, the hook id and the hook scope (D-23)."""
    return bool(settings.GITHUB_TOKEN and settings.GITHUB_HOOK_ID and settings.GITHUB_HOOK_SCOPE)


def worker_health(heartbeat: dict[str, Any] | None, now: datetime) -> WorkerHealth:
    """Whole seconds since the heartbeat's `ts` (rounded down, never negative), or null when
    there is no heartbeat or its `ts` cannot be read. Pure: the adapter reads the file."""
    if heartbeat is None:
        return WorkerHealth(age_seconds=None, last_tick_ok=None)
    ok = heartbeat.get("last_tick_ok")
    ok = ok if isinstance(ok, bool) else None
    ts = _parse_iso(heartbeat.get("ts"))
    if ts is None:
        return WorkerHealth(age_seconds=None, last_tick_ok=ok)
    age = int((now.astimezone(UTC) - ts).total_seconds() // 1)
    return WorkerHealth(age_seconds=max(age, 0), last_tick_ok=ok)


async def status(
    db: AsyncSession, *, actor: Actor, heartbeat: dict[str, Any] | None, now: datetime
) -> GithubStatusView:
    """The lead's automation status (GitHub page). Lead only, checked first. Configuration is
    reported as booleans only; the worker age comes from the heartbeat the adapter read."""
    require_lead(actor)
    counts = dict(
        (
            await db.execute(
                select(GithubDelivery.status, func.count())
                .where(GithubDelivery.status.in_(("pending", "failed")))
                .group_by(GithubDelivery.status)
            )
        ).all()
    )
    newest = (
        await db.execute(
            select(GithubDelivery.received_at, GithubDelivery.event, GithubDelivery.action)
            .order_by(GithubDelivery.received_at.desc(), GithubDelivery.id.desc())
            .limit(1)
        )
    ).first()
    unmapped = (
        await db.execute(
            select(func.count())
            .select_from(GithubUnmappedAccount)
            .where(GithubUnmappedAccount.dismissed_at.is_(None))
        )
    ).scalar_one()
    return GithubStatusView(
        org=settings.GITHUB_ORG,
        webhook_configured=bool(settings.GITHUB_WEBHOOK_SECRET),
        token_configured=token_configured(),
        sweep_configured=sweep_configured(),
        worker=worker_health(heartbeat, now),
        queue=QueueCounts(pending=counts.get("pending", 0), failed=counts.get("failed", 0)),
        unmapped_count=unmapped,
        last_delivery=(
            None
            if newest is None
            else LastDelivery(received_at=newest[0], event=newest[1], action=newest[2])
        ),
    )


@dataclass(frozen=True)
class JobSpec:
    """A registered worker job as the jobs view needs it. The adapter builds these from the
    scheduler registry, so this module never imports the worker."""

    name: str
    # "token" | "token_and_hook" | "daily_reminder_enabled" | "meeting_notify_enabled" |
    # "db_schema_enabled" (Phase 11: `DB_SCHEMA_REPO` set; no token needed) |
    # "pr_digest_enabled" (Phase 12: `PR_DIGEST_ENABLED`)
    needs: str | None = None


_JOB_ERROR_MAX = 500


def _off_reason(needs: str | None) -> str | None:
    if needs == "token" and not token_configured():
        return "needs_token"
    if needs == "token_and_hook" and not sweep_configured():
        return "needs_token_and_hook"
    if needs == "daily_reminder_enabled" and not settings.DAILY_REMINDER_ENABLED:
        return "turned_off"
    if needs == "meeting_notify_enabled" and not settings.MEETING_NOTIFY_ENABLED:
        return "turned_off"
    if needs == "db_schema_enabled" and not settings.DB_SCHEMA_REPO:
        return "turned_off"
    if needs == "pr_digest_enabled" and not settings.PR_DIGEST_ENABLED:
        return "turned_off"
    return None


async def job_states(db: AsyncSession, *, actor: Actor, jobs: Sequence[JobSpec]) -> list[JobState]:
    """Every registered job in registry order, whether its prerequisite is configured, and its
    newest run by start time (D-07). Lead only, checked first. One query for all last runs."""
    require_lead(actor)
    names = [j.name for j in jobs]
    latest: dict[str, ScheduledRun] = {}
    if names:
        ranked = (
            select(
                ScheduledRun.id,
                func.row_number()
                .over(
                    partition_by=ScheduledRun.job,
                    order_by=(ScheduledRun.started_at.desc(), ScheduledRun.id.desc()),
                )
                .label("rn"),
            )
            .where(ScheduledRun.job.in_(names))
            .subquery()
        )
        rows = await db.execute(
            select(ScheduledRun)
            .join(ranked, ranked.c.id == ScheduledRun.id)
            .where(ranked.c.rn == 1)
        )
        latest = {run.job: run for run in rows.scalars()}
    out: list[JobState] = []
    for spec in jobs:
        reason = _off_reason(spec.needs)
        run = latest.get(spec.name)
        out.append(
            JobState(
                job=spec.name,
                enabled=reason is None,
                off_reason=reason,
                last_run=None
                if run is None
                else JobRun(
                    period_key=run.period_key,
                    status=run.status,
                    started_at=run.started_at,
                    finished_at=run.finished_at,
                    attempts=run.attempts,
                    error=run.error[:_JOB_ERROR_MAX] if run.error is not None else None,
                ),
            )
        )
    return out


async def recent_deliveries(db: AsyncSession, *, actor: Actor, limit: int) -> list[DeliveryRow]:
    """The newest webhook inbox rows, newest first (D-09), without payloads. Lead only."""
    require_lead(actor)
    rows = await db.execute(
        select(
            GithubDelivery.delivery_id,
            GithubDelivery.event,
            GithubDelivery.action,
            GithubDelivery.repo_full_name,
            GithubDelivery.status,
            GithubDelivery.received_at,
            GithubDelivery.processed_at,
            GithubDelivery.error,
        )
        .order_by(GithubDelivery.received_at.desc(), GithubDelivery.id.desc())
        .limit(limit)
    )
    return [
        DeliveryRow(
            delivery_id=r.delivery_id,
            event=r.event,
            action=r.action,
            repo=r.repo_full_name,
            status=r.status,
            received_at=r.received_at,
            processed_at=r.processed_at,
            error=r.error,
        )
        for r in rows
    ]


# ── Unmapped accounts prompt (D-21) ──────────────────────────────────────────────────────────


class UnmappedAccountNotFoundError(NotFoundError):
    code = "unmapped_account_not_found"
    detail = "That account was already mapped or dismissed."


_TOKEN_SPLIT = re.compile(r"[-_.\s]+")
_MIN_TOKEN = 2  # single letters (`max-b`) match nothing
_MIN_PARTIAL = 3  # prefix / substring tier
_MIN_COMMON_PREFIX = 4  # `petrov` and `petra` share `petr`
_MIN_FUZZY = 4  # Levenshtein tier, so `bob` / `rob` is not a match
_MAX_DISTANCE = 2


def levenshtein(a: str, b: str) -> int:
    """Edit distance (insert, delete, substitute; each costs 1). Small DP over two rows."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _tokens(*values: str | None) -> set[str]:
    out: set[str] = set()
    for value in values:
        if not value:
            continue
        low = value.lower().strip()
        out.add(low)
        out.update(t for t in _TOKEN_SPLIT.split(low) if len(t) >= _MIN_TOKEN)
    return {t for t in out if len(t) >= _MIN_TOKEN}


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


def _tier(login_tokens: set[str], user: User) -> int | None:
    """0 exact, 1 prefix / substring, 2 Levenshtein ≤ 2, None no match."""
    user_tokens = _tokens(user.username, user.name)
    if login_tokens & user_tokens:
        return 0
    pairs = [(a, b) for a in login_tokens for b in user_tokens]
    if any(
        (min(len(a), len(b)) >= _MIN_PARTIAL and (a in b or b in a))
        or _common_prefix(a, b) >= _MIN_COMMON_PREFIX
        for a, b in pairs
    ):
        return 1
    if any(
        min(len(a), len(b)) >= _MIN_FUZZY and levenshtein(a, b) <= _MAX_DISTANCE for a, b in pairs
    ):
        return 2
    return None


def suggest_users(login: str, users: Iterable[User], *, limit: int = 3) -> list[User]:
    """Up to `limit` likely teammates behind a GitHub login (D-21). Pure.

    The login, the usernames and the names are lower-cased and split on `-`, `_`, `.` and
    spaces. Tiers: an exact token match (the whole login or username, or a name token), then a
    prefix or substring either way (or a shared prefix of 4+ letters), then a Levenshtein
    distance of at most 2. Inactive and system users are never suggested. Ties by name, then id.
    """
    login_tokens = _tokens(login)
    ranked: list[tuple[int, str, int, User]] = []
    for user in users:
        if user.is_system or not user.is_active:
            continue
        tier = _tier(login_tokens, user)
        if tier is not None:
            ranked.append((tier, (user.name or "").casefold(), user.id, user))
    ranked.sort(key=lambda r: r[:3])
    return [r[3] for r in ranked[:limit]]


@dataclass(frozen=True)
class UnmappedAccountView:
    id: int
    login: str
    last_seen: datetime
    sample_ref: str | None
    suggestions: list[User]


async def list_unmapped(db: AsyncSession, *, actor: Actor) -> list[UnmappedAccountView]:
    """Undismissed unmapped accounts, newest `last_seen` first, each with up to 3 suggested
    active teammates. Lead only, checked first. Two queries."""
    require_lead(actor)
    rows = (
        await db.execute(
            select(GithubUnmappedAccount)
            .where(GithubUnmappedAccount.dismissed_at.is_(None))
            .order_by(GithubUnmappedAccount.last_seen.desc(), GithubUnmappedAccount.id.desc())
        )
    ).scalars()
    rows = list(rows)
    if not rows:
        return []
    users = list(
        (
            await db.execute(
                select(User).where(User.is_active.is_(True), User.is_system.is_(False))
            )
        ).scalars()
    )
    return [
        UnmappedAccountView(
            id=row.id,
            login=row.login,
            last_seen=row.last_seen,
            sample_ref=row.sample_ref,
            suggestions=suggest_users(row.login, users),
        )
        for row in rows
    ]


async def _open_unmapped(db: AsyncSession, account_id: int) -> GithubUnmappedAccount:
    row = await db.get(GithubUnmappedAccount, account_id)
    if row is None or row.dismissed_at is not None:
        raise UnmappedAccountNotFoundError()
    return row


async def map_unmapped(db: AsyncSession, *, actor: Actor, account_id: int, user_id: int) -> User:
    """Map an unmapped account to a teammate (D-21): the teammate's `github_login` becomes the
    account's login (`user_service.set_github_login`'s rules: never the system user, 409
    `github_login_taken` when someone else holds it), the account's numeric id is bound, and the
    row is deleted. Past events are never rewritten: earlier moves stay credited to the GitHub
    account, and the next delivery resolves to the teammate by id. Lead only, checked before
    any lookup; a missing, mapped or dismissed row is 404 `unmapped_account_not_found`, a
    missing user 404 `not_found`. Only flushes."""
    require_lead(actor)
    row = await _open_unmapped(db, account_id)
    target = await db.get(User, user_id)
    if target is None:
        raise NotFoundError()
    gh_id, login = row.github_user_id, row.login
    if not target.is_system:
        holder = (
            await db.execute(
                select(User.id).where(User.github_user_id == gh_id, User.id != target.id).limit(1)
            )
        ).first()
        if holder is not None:
            raise ConflictError(
                "github_login_taken", "Another account already has this GitHub handle."
            )
    # The row goes first, so `set_github_login`'s own unmapped binding cannot pick it up.
    await db.delete(row)
    await db.flush()
    await user_service.set_github_login(db, actor=actor, target=target, raw=login)
    target.github_user_id = gh_id
    await db.flush()
    return target


async def dismiss_unmapped(db: AsyncSession, *, actor: Actor, account_id: int) -> None:
    """Hide an unmapped account from the prompt (D-21). Later deliveries still refresh its
    `last_seen` and keep crediting the GitHub account; it is never listed again. Lead only,
    checked first; a missing, mapped or dismissed row is 404 `unmapped_account_not_found`."""
    require_lead(actor)
    row = await _open_unmapped(db, account_id)
    row.dismissed_at = datetime.now(UTC)
    await db.flush()
