"""The `pr_digest` topic (Phase 12, D-01..D-03, D-05 revised, D-06, D-12, D-13, D-17, ADR 0030):
once a `TEAM_TZ` hour the worker's `pr_digest` job sends each lead a private Telegram digest of
the org's pull requests, only when something is new. Flush-only; the scheduler's claim commits.

Who: every active, non-system user with role `lead` (D-01), never a member. Each run ensures
their `user_dm` destination and `pr_digest` subscription (`publication_service`). A new
subscription is baselined at the store as it is now (`committed.seq` = the highest PR id,
`committed.waiting` = the PRs waiting now, `since` = now), so a deploy sends nothing (D-17).

What: `core.pr_digest.select` over `github_service.digest_prs` (New since the committed state,
and Waiting for review; open PRs only, a merged or closed one is in neither), rendered by `integrations.pr_digest_format` and queued through
`telegram_outbox_service.queue_publication` as one `dm` row per subscription and hour
(`dedupe_key` `p:<subscription id>:<hour key>`, expiring 55 minutes later), so every DM rule
applies. Nothing is queued when nothing is new (D-03).

The subscription's state (`state_json`):

- `since`: an ISO instant; New only counts PRs GitHub opened at or after it;
- `committed`: `{seq, waiting}`, what the last delivered digest covered;
- `inflight`: `{dedupe_key, seq, waiting}`, the digest queued and not yet settled.

The rules of one run, per subscription, in order (D-03, D-05 revised, D-06, D-17):

1. **The destination's hold.** A `user_dm` destination follows the DM quiet hours
   (`TELEGRAM_QUIET_HOURS` in `TEAM_TZ`, `telegram_outbox_service.quiet_end`): inside them the
   run leaves the state untouched and queues nothing, so the first run after the window sends
   one digest covering the night.
2. **One in flight.** The in-flight row is read by its `dedupe_key`: `pending` or `sending` and
   not past its `expires_at` holds the subscription (a held digest never stacks); `sent`, or no
   row (the prune removed it), makes `inflight` the new `committed`; `failed`, `skipped`, or
   `pending` at or past its `expires_at` (the next claim fails it `expired`) drops `inflight`
   and keeps `committed`, so its PRs come back in the next digest: nothing is lost.
3. **Only to someone who can read it.** A lead who cannot get DMs now (Telegram off, unlinked,
   DMs off) gets no row; the committed state moves to the current one (the highest stored id,
   the PRs waiting now), so linking later replays nothing (D-16).
4. **Only when something is new.** Nothing is queued when the selection has no trigger. Such
   a run drops from `committed.waiting` the PRs that no longer wait, so a PR that leaves
   Waiting and comes back between two digests triggers one (review IN-03; checked hourly, so
   a PR that leaves and comes back within the same hour does not).
5. **Counts only in the log.** Each run writes one line, `pr digest: queued N, nothing new N,
   held N, not deliverable N, disabled N, errors N` (INFO when something was queued, turned off
   or raised, else DEBUG), and never a title, login, repo, PR number, chat id or user id (D-08).

Each subscription runs in its own savepoint (review WR-01, the `meeting_notify` pattern): one
that raises is rolled back, logged `pr digest: subscription skipped: <Class>` (the class only,
never the exception's text or an id) and counted under `errors`, and the other leads' digests go
on. (The word "failed" stays out of the run line: other steps' log filters look for it.)
The state is read defensively (`_read_state`): a `state_json` of the wrong shape (a non-object,
a non-integer `seq` or `waiting` entry, an unreadable or naive `since`, an `inflight` without a
`dedupe_key`) is re-baselined like a new subscription, logged `pr digest: subscription state
unreadable, re-baselined`, instead of failing every hour.

Demotion and re-promotion are the sync's (`publication_service.sync_user_subscriptions`): a
lead who is no longer one has the subscription turned off by the next run, and turned on again
with a fresh baseline if promoted again. No bell notice, no event and no network call here.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import pr_digest
from ..core.config import settings
from ..integrations import pr_digest_format
from ..models import OutboundTelegram, User
from . import github_service, publication_service, telegram_outbox_service, telegram_service

log = logging.getLogger("tracker.worker")

TOPIC = "pr_digest"
# A digest never outlives its hour (review IN-07): it expires five minutes before the next
# hour's run could start, so that run always finds it settled (sent, or expired and dropped, its
# PRs then queued again) instead of racing the expiry and holding the subscription for an hour.
DIGEST_EXPIRY = timedelta(minutes=55)
_UNSETTLED = ("pending", "sending")


def hour_key(now: datetime) -> str:
    """The job's period: the `TEAM_TZ` local hour, `h:2026-11-11T12`."""
    return f"h:{now.astimezone(ZoneInfo(settings.TEAM_TZ)):%Y-%m-%dT%H}"


async def _eligible_user_ids(db: AsyncSession) -> list[int]:
    rows = await db.execute(
        select(User.id).where(publication_service.recipients_clause(TOPIC)).order_by(User.id)
    )
    return list(rows.scalars())


def _state(seq: int, waiting: tuple[int, ...] | list[int]) -> dict[str, Any]:
    return {"seq": int(seq), "waiting": sorted(int(i) for i in waiting)}


@dataclass(frozen=True)
class _Read:
    """A subscription's state as `_read_state` read it."""

    since: datetime | None
    committed: dict[str, Any]
    inflight: dict[str, Any] | None


def _strict_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("not an integer")
    return value


def _seq_waiting(raw: Any) -> dict[str, Any]:
    """`{seq, waiting}` from a stored object; ValueError on any other shape."""
    if not isinstance(raw, dict):
        raise ValueError("not an object")
    waiting = raw.get("waiting") or []
    if not isinstance(waiting, list):
        raise ValueError("waiting is not a list")
    return _state(_strict_int(raw.get("seq", 0)), [_strict_int(i) for i in waiting])


def _read_state(raw: Any) -> _Read | None:
    """The stored `state_json`, or None when it cannot be read (review WR-01: the run then
    re-baselines instead of raising). A missing `committed` is the empty state, a missing
    `since` is the subscription's creation (as before); a wrong type anywhere is unreadable."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        return None
    try:
        committed_raw = raw.get("committed")
        committed = _state(0, []) if committed_raw is None else _seq_waiting(committed_raw)
        inflight_raw = raw.get("inflight")
        inflight: dict[str, Any] | None = None
        if inflight_raw:
            key = inflight_raw.get("dedupe_key") if isinstance(inflight_raw, dict) else None
            if not isinstance(key, str) or not key:
                raise ValueError("inflight without a dedupe key")
            inflight = {"dedupe_key": key, **_seq_waiting(inflight_raw)}
        since_raw = raw.get("since")
        since: datetime | None = None
        if since_raw is not None:
            if not isinstance(since_raw, str):
                raise ValueError("since is not text")
            since = datetime.fromisoformat(since_raw)
            if since.tzinfo is None:
                raise ValueError("since is naive")
    except (TypeError, ValueError, AttributeError):
        return None
    return _Read(since=since, committed=committed, inflight=inflight)


async def _current(db: AsyncSession, *, now: datetime) -> dict[str, Any]:
    prs = await github_service.digest_prs(db, since_id=0, now=now)
    return _state(
        max((p.id for p in prs), default=0),
        [p.id for p in prs if pr_digest.is_waiting(p)],
    )


def _held(destination_kind: str, now: datetime) -> bool:
    """The destination kind's own hold (rule 1): a `user_dm` waits out the DM quiet hours."""
    if destination_kind != "user_dm":
        return False
    tz = ZoneInfo(settings.TEAM_TZ)
    return telegram_outbox_service.quiet_end(now, settings.TELEGRAM_QUIET_HOURS, tz) is not None


async def _inflight_outcome(db: AsyncSession, dedupe_key: str, *, now: datetime) -> str:
    """Rule 2 for the in-flight row: `held`, `sent` (or pruned) or `dropped`."""
    row = (
        await db.execute(
            select(OutboundTelegram.status, OutboundTelegram.expires_at).where(
                OutboundTelegram.dedupe_key == dedupe_key
            )
        )
    ).one_or_none()
    # No row: the outbox prune removed it, which happens only when the job did not run for
    # `OUTBOX_RETENTION` (7 days, `PR_DIGEST_ENABLED=false`). A row queued just before the pause
    # was most likely sent within its hour, so it counts as sent: the rarer failed one loses its
    # New PRs (its waiting PRs still show while they wait) rather than every sent one coming
    # twice (review IN-04, accepted).
    if row is None or row.status == "sent":
        return "sent"
    # `queue_publication` always sets `expires_at`; a row without one (a hand edit) is treated
    # as past it rather than holding the subscription forever.
    if row.status in _UNSETTLED and row.expires_at is not None and row.expires_at > now:
        return "held"
    return "dropped"  # failed, skipped, or a pending row past its expiry


async def run(db: AsyncSession, *, now: datetime) -> None:
    """One hourly run (see the module docstring). Only flushes."""
    current: dict[str, Any] | None = None

    async def baseline(_user: User | None = None) -> dict[str, Any]:
        nonlocal current
        if current is None:
            current = await _current(db, now=now)
        return {"since": now.isoformat(), "committed": dict(current), "inflight": None}

    synced = await publication_service.sync_user_subscriptions(
        db, topic=TOPIC, user_ids=await _eligible_user_ids(db), baseline=baseline, now=now
    )
    counts = dict.fromkeys(("queued", "nothing_new", "held", "not_deliverable", "errors"), 0)
    key = hour_key(now)
    for item in synced.subscribed:
        try:
            async with db.begin_nested():  # review WR-01: one savepoint per subscription
                outcome = await _run_one(db, item, key=key, now=now, baseline=baseline)
        except Exception as exc:
            # The class only: never the exception's text, an id, a title or a login (D-08).
            log.warning("pr digest: subscription skipped: %s", type(exc).__name__)
            outcome = "errors"
        counts[outcome] += 1
    _log_counts(counts, disabled=synced.disabled)


async def _run_one(
    db: AsyncSession,
    item: publication_service.Subscribed,
    *,
    key: str,
    now: datetime,
    baseline: Callable[[], Awaitable[dict[str, Any]]],
) -> str:
    """The rules for one subscription; returns the count it falls under."""
    sub, user = item.subscription, item.user
    if _held(item.destination.kind, now):
        return "held"  # rule 1: the state is left as it is
    read = _read_state(sub.state_json)
    if read is None:
        # Unreadable (an old or hand-edited shape): start again from the store as it is now,
        # like a new subscription, rather than failing every hour (review WR-01).
        log.warning("pr digest: subscription state unreadable, re-baselined")
        await publication_service.record_state(db, sub, await baseline(), now=now, queued=False)
        return "nothing_new"
    state = dict(sub.state_json or {})
    committed = read.committed
    inflight = read.inflight
    if inflight:
        outcome = await _inflight_outcome(db, inflight["dedupe_key"], now=now)
        if outcome == "held":
            return "held"  # one digest in flight per subscription
        if outcome == "sent":
            committed = _state(inflight["seq"], inflight["waiting"])
        state = {**state, "committed": committed, "inflight": None}
        await publication_service.record_state(db, sub, state, now=now, queued=False)
    committed_seq = int(committed["seq"])
    prs = await github_service.digest_prs(db, since_id=committed_seq, now=now)
    if not (telegram_service.telegram_enabled() and telegram_outbox_service.may_get_dms(user)):
        # Rule 3: nobody can read it now, so the state moves on without a row (D-16).
        moved = _state(
            max([committed_seq, *(p.id for p in prs)]),
            [p.id for p in prs if pr_digest.is_waiting(p)],
        )
        if moved != committed:
            state = {**state, "committed": moved, "inflight": None}
            await publication_service.record_state(db, sub, state, now=now, queued=False)
        return "not_deliverable"
    since = read.since or sub.created_at
    selection = pr_digest.select(
        prs,
        recipient=pr_digest.Recipient(
            github_user_id=user.github_user_id, github_login=user.github_login
        ),
        committed_seq=committed_seq,
        committed_waiting=committed["waiting"],
        since=since,
    )
    if not selection.trigger:
        # A PR that left Waiting since the last digest (approved, back to draft, closed) leaves
        # `committed.waiting` too, so if it comes back (a dismissal, ready again) the next run
        # sees it as having entered Waiting and sends a digest (review IN-03, D-03). The set
        # only shrinks here: nothing that waits now is ever marked as seen without a digest.
        still = sorted(set(committed["waiting"]) & set(selection.waiting_ids))
        if still != committed["waiting"]:
            committed = {**committed, "waiting": still}
            state = {**state, "committed": committed, "inflight": None}
            await publication_service.record_state(db, sub, state, now=now, queued=False)
        return "nothing_new"
    body = pr_digest_format.render(
        selection, org=settings.GITHUB_ORG, now=now, budget=settings.TELEGRAM_TEXT_BUDGET
    )
    dedupe_key = f"p:{sub.id}:{key}"
    queued = await telegram_outbox_service.queue_publication(
        db,
        subscription=sub,
        destination=item.destination,
        body_html=body,
        dedupe_key=dedupe_key,
        now=now,
        expires_at=now + DIGEST_EXPIRY,
    )
    if not queued:
        # This hour's key is already taken (review IN-04; not reachable while each period runs
        # once): nothing was written, so the state is left as it is and the next hour tries.
        return "held"
    state = {
        **state,
        "committed": committed,
        "inflight": {"dedupe_key": dedupe_key, **_state(selection.seq, selection.waiting_ids)},
    }
    await publication_service.record_state(db, sub, state, now=now, queued=True)
    return "queued"


def _log_counts(counts: dict[str, int], *, disabled: int) -> None:
    """The run's one log line (rule 5, D-08): counts only, never a title, login, repo, number,
    chat id or user id. INFO when something was queued, turned off or raised, else DEBUG."""
    log.log(
        logging.INFO if counts["queued"] or disabled or counts["errors"] else logging.DEBUG,
        "pr digest: queued %d, nothing new %d, held %d, not deliverable %d, disabled %d, errors %d",
        counts["queued"],
        counts["nothing_new"],
        counts["held"],
        counts["not_deliverable"],
        disabled,
        counts["errors"],
    )
