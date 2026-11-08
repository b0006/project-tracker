"""GitHub automation, flush-only (adapters commit).

Today: the webhook inbox (D-09). The public receiver (`api/v1/github_webhook.py`) verifies the
HMAC over the raw bytes, then asks `inbox_row` (pure) what to store and `enqueue` to store it
once, keyed by `X-GitHub-Delivery` (a redelivery is a no-op). From 04-05: the snapshot +
recompute engine the worker runs over stored deliveries.

No network code here, ever: anything that talks to api.github.com lives in the worker runners,
which fetch first and then call this module in short transactions.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.errors import BadRequestError
from ..models import GithubDelivery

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
