"""The `pr_digest` topic (Phase 12, D-01..D-03, D-05 revised, D-06, D-12, D-13, D-17, ADR 0030):
once a `TEAM_TZ` hour the worker's `pr_digest` job sends each lead a private Telegram digest of
the org's pull requests, only when something is new. Flush-only; the scheduler's claim commits.

Who: every active, non-system user with role `lead` (D-01), never a member. Each run ensures
their `user_dm` destination and `pr_digest` subscription (`publication_service`). A new
subscription is baselined at the store as it is now (`committed.seq` = the highest PR id,
`committed.waiting` = the PRs waiting now, `since` = now), so a deploy sends nothing (D-17).

What: `core.pr_digest.select` over `github_service.digest_prs` (New since the committed state,
and Waiting for review), rendered by `integrations.pr_digest_format` and queued through
`telegram_outbox_service.queue_publication` as one `dm` row per subscription and hour
(`dedupe_key` `p:<subscription id>:<hour key>`, expiring an hour later), so every DM rule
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
3. **Only when something is new.** Nothing is queued when the selection has no trigger.

A lead who cannot get DMs now (Telegram off, unlinked, DMs off) is skipped. The rules for
undeliverable leads, demotion and the counts log line (12-05) live in this module too. No bell
notice, no event and no network call here.
"""

from __future__ import annotations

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

TOPIC = "pr_digest"
DIGEST_EXPIRY = timedelta(hours=1)
_UNSETTLED = ("pending", "sending")


def hour_key(now: datetime) -> str:
    """The job's period: the `TEAM_TZ` local hour, `h:2026-11-11T12`."""
    return f"h:{now.astimezone(ZoneInfo(settings.TEAM_TZ)):%Y-%m-%dT%H}"


async def _eligible_user_ids(db: AsyncSession) -> list[int]:
    rows = await db.execute(
        select(User.id)
        .where(User.is_active.is_(True), User.is_system.is_(False), User.role == "lead")
        .order_by(User.id)
    )
    return list(rows.scalars())


def _state(seq: int, waiting: tuple[int, ...] | list[int]) -> dict[str, Any]:
    return {"seq": int(seq), "waiting": sorted(int(i) for i in waiting)}


async def _current(db: AsyncSession) -> dict[str, Any]:
    prs = await github_service.digest_prs(db, since_id=0)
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
    if row is None or row.status == "sent":
        return "sent"
    if row.status in _UNSETTLED and (row.expires_at is None or row.expires_at > now):
        return "held"
    return "dropped"  # failed, skipped, or a pending row past its expiry


async def run(db: AsyncSession, *, now: datetime) -> None:
    """One hourly run (see the module docstring). Only flushes."""
    current: dict[str, Any] | None = None

    async def baseline(_user: User) -> dict[str, Any]:
        nonlocal current
        if current is None:
            current = await _current(db)
        return {"since": now.isoformat(), "committed": dict(current), "inflight": None}

    subscribed = await publication_service.sync_user_subscriptions(
        db, topic=TOPIC, user_ids=await _eligible_user_ids(db), baseline=baseline, now=now
    )
    key = hour_key(now)
    for item in subscribed:
        sub, user = item.subscription, item.user
        if _held(item.destination.kind, now):
            continue  # rule 1: the state is left as it is
        state = dict(sub.state_json or {})
        committed = dict(state.get("committed") or _state(0, []))
        inflight = state.get("inflight")
        if inflight:
            outcome = await _inflight_outcome(db, str(inflight.get("dedupe_key")), now=now)
            if outcome == "held":
                continue  # one digest in flight per subscription
            if outcome == "sent":
                committed = _state(inflight.get("seq", 0), inflight.get("waiting") or [])
            state = {**state, "committed": committed, "inflight": None}
            await publication_service.record_state(db, sub, state, now=now, queued=False)
        if not (telegram_service.telegram_enabled() and telegram_outbox_service.may_get_dms(user)):
            continue
        since_raw = state.get("since")
        since = datetime.fromisoformat(since_raw) if since_raw else sub.created_at
        selection = pr_digest.select(
            await github_service.digest_prs(db, since_id=int(committed.get("seq", 0))),
            recipient=pr_digest.Recipient(
                github_user_id=user.github_user_id, github_login=user.github_login
            ),
            committed_seq=int(committed.get("seq", 0)),
            committed_waiting=[int(i) for i in committed.get("waiting") or []],
            since=since,
        )
        if not selection.trigger:
            continue
        body = pr_digest_format.render(
            selection, org=settings.GITHUB_ORG, now=now, budget=settings.TELEGRAM_TEXT_BUDGET
        )
        dedupe_key = f"p:{sub.id}:{key}"
        await telegram_outbox_service.queue_publication(
            db,
            subscription=sub,
            destination=item.destination,
            body_html=body,
            dedupe_key=dedupe_key,
            now=now,
            expires_at=now + DIGEST_EXPIRY,
        )
        state = {
            **state,
            "committed": committed,
            "inflight": {"dedupe_key": dedupe_key, **_state(selection.seq, selection.waiting_ids)},
        }
        await publication_service.record_state(db, sub, state, now=now, queued=True)
