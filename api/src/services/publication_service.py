"""The bot's publications: topics, destinations and subscriptions (Phase 12, D-12, D-13, D-17,
ADR 0030). Flush-only; the worker's job commits.

A **topic** is one kind of thing the bot publishes (`pr_digest` today; later e.g. `releases`). It
is code, never a migration: `TOPICS` names each topic and the destination kinds it may reach,
and `telegram_subscriptions.topic` has no CHECK on purpose. A **destination** is where a
publication goes (`telegram_destinations`): `user_dm` (one per user), `team_chat` or `channel`.
A **subscription** is one destination x one topic, with the topic's own state in `state_json`
(for `pr_digest`: `since`, `committed` and `inflight`, see `pr_digest_service`).

This module is the one writer of `telegram_destinations` and `telegram_subscriptions`. It makes
no Telegram call and stores no chat id for a `user_dm` destination (the chat is read from the
user at claim time, like every DM). A publication enters the outbox only through
`telegram_outbox_service.queue_publication`. A future channel adds a bind flow, rows and code,
never a schema change.

Telegram code never writes subscriptions (D-16): unlinking, `/stop`, a 403 or DMs off keep the
row as it is, and the topic's job moves its state on while the user cannot receive (so linking
later replays nothing). The outbox's claim only reads them (`_stale_publications`), together
with the topic's recipient rule (`TOPIC_RECIPIENTS`), so a waiting publication is skipped the
moment its user stops being eligible, not an hour later when the job's sync turns the
subscription off.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import TelegramDestination, TelegramSubscription, User

# Topic -> the destination kinds it may reach. Only `user_dm` has a sender in this phase.
TOPICS: dict[str, frozenset[str]] = {"pr_digest": frozenset({"user_dm"})}


def _active_leads() -> ColumnElement[bool]:
    return and_(User.is_active.is_(True), User.is_system.is_(False), User.role == "lead")


# Topic -> who may receive it through a `user_dm`, as a condition on `User` (review WR-04). The
# topic's job subscribes exactly these users, and the outbox's claim checks the same condition
# again (`telegram_outbox_service._stale_publications`), so a digest queued for a lead who is
# demoted or deactivated before it goes out is never sent to them. `pr_digest`: an active,
# non-system lead (D-01), never a member.
TOPIC_RECIPIENTS: dict[str, Callable[[], ColumnElement[bool]]] = {"pr_digest": _active_leads}


def recipients_clause(topic: str) -> ColumnElement[bool]:
    """The users who may receive `topic` now (`TOPIC_RECIPIENTS`). KeyError for an unknown
    topic."""
    return TOPIC_RECIPIENTS[topic]()


# `state_json.off`: why the sync turned a subscription off. Only a subscription with this marker
# is turned on again by the sync; one disabled any other way stays off (D-13).
NOT_ELIGIBLE = "not_eligible"


@dataclass(frozen=True)
class Subscribed:
    """One enabled subscription with its destination and the user it belongs to."""

    subscription: TelegramSubscription
    destination: TelegramDestination
    user: User


@dataclass(frozen=True)
class Synced:
    """The sync's answer: the enabled subscriptions of the eligible users, and how many
    subscriptions it turned off in this run."""

    subscribed: list[Subscribed]
    disabled: int


async def ensure_user_dm(db: AsyncSession, *, user_id: int, now: datetime) -> TelegramDestination:
    """The user's `user_dm` destination, created when missing (insert-or-ignore on the partial
    unique index, then read). Only flushes."""
    await db.execute(
        sqlite_insert(TelegramDestination)
        .values(kind="user_dm", user_id=user_id, binding_gen=0, created_at=now)
        .on_conflict_do_nothing(index_elements=["user_id"], index_where=text("kind = 'user_dm'"))
    )
    destination = (
        await db.execute(
            select(TelegramDestination).where(
                TelegramDestination.kind == "user_dm", TelegramDestination.user_id == user_id
            )
        )
    ).scalar_one()
    return destination


async def sync_user_subscriptions(
    db: AsyncSession,
    *,
    topic: str,
    user_ids: Sequence[int],
    baseline: Callable[[User], Awaitable[dict[str, Any]]],
    now: datetime,
) -> Synced:
    """Make the `topic` subscriptions of user DMs match `user_ids`, the users eligible now
    (D-01, D-13, D-16). Only flushes.

    - For each eligible user, a missing destination or subscription is created; a new
      subscription starts from `await baseline(user)` (the current state: nothing old is ever
      sent, D-17).
    - An enabled subscription of a user no longer in `user_ids` (demoted, deactivated) is turned
      off: `enabled` false, `state_json.off` `NOT_ELIGIBLE`, no in-flight digest. Its waiting
      outbox row is skipped at claim (`telegram_outbox_service._stale_publications`).
    - A subscription turned off that way is turned on again when its user is eligible again,
      with a fresh baseline, so nothing from the time in between is sent. One disabled without
      the marker (a later control) is never turned on here.

    Returns the enabled subscriptions of `user_ids` in user id order and the number turned off.
    """
    if topic not in TOPICS or "user_dm" not in TOPICS[topic]:
        raise ValueError(f"unknown topic for user DMs: {topic!r}")
    eligible = sorted({int(i) for i in user_ids})
    disabled = await _disable_others(db, topic=topic, user_ids=eligible, now=now)
    if not eligible:
        return Synced(subscribed=[], disabled=disabled)
    users = (
        (await db.execute(select(User).where(User.id.in_(eligible)).order_by(User.id)))
        .scalars()
        .all()
    )
    out: list[Subscribed] = []
    for user in users:
        destination = await ensure_user_dm(db, user_id=user.id, now=now)
        sub = (
            await db.execute(
                select(TelegramSubscription).where(
                    TelegramSubscription.destination_id == destination.id,
                    TelegramSubscription.topic == topic,
                )
            )
        ).scalar_one_or_none()
        if sub is None:
            sub = TelegramSubscription(
                destination_id=destination.id,
                topic=topic,
                enabled=True,
                state_json=await baseline(user),
                created_at=now,
                updated_at=now,
            )
            db.add(sub)
            await db.flush()
        elif not sub.enabled and (sub.state_json or {}).get("off") == NOT_ELIGIBLE:
            sub.enabled = True
            sub.state_json = await baseline(user)
            sub.updated_at = now
            await db.flush()
        if sub.enabled:
            out.append(Subscribed(subscription=sub, destination=destination, user=user))
    return Synced(subscribed=out, disabled=disabled)


async def _disable_others(
    db: AsyncSession, *, topic: str, user_ids: list[int], now: datetime
) -> int:
    """Turn off the enabled `topic` subscriptions of DMs whose user is not in `user_ids`."""
    stale = (
        (
            await db.execute(
                select(TelegramSubscription)
                .join(
                    TelegramDestination,
                    TelegramDestination.id == TelegramSubscription.destination_id,
                )
                .where(
                    TelegramDestination.kind == "user_dm",
                    TelegramDestination.user_id.not_in(user_ids),
                    TelegramSubscription.topic == topic,
                    TelegramSubscription.enabled.is_(True),
                )
                .order_by(TelegramSubscription.id)
            )
        )
        .scalars()
        .all()
    )
    for sub in stale:
        sub.enabled = False
        sub.state_json = {**(sub.state_json or {}), "off": NOT_ELIGIBLE, "inflight": None}
        sub.updated_at = now
    if stale:
        await db.flush()
    return len(stale)


async def record_state(
    db: AsyncSession,
    subscription: TelegramSubscription,
    state: dict[str, Any],
    *,
    now: datetime,
    queued: bool,
) -> None:
    """Store the topic's new state for `subscription` (and `last_queued_at` when a publication
    was queued). Only flushes."""
    subscription.state_json = dict(state)
    subscription.updated_at = now
    if queued:
        subscription.last_queued_at = now
    await db.flush()
