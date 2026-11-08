"""The mail outbox (AUTH-PL-03, D-08, D-13, D-14 with A4-A6).

Services queue a message inside the caller's own transaction with `queue` and only flush: the
adapter's commit publishes the row together with whatever caused it (a new sign-in link, a new
account), and a rollback drops both. Only the worker sends (`worker/outbox.py`), with no session
open during the HTTP call: it claims a due row with a lease (`attempts + 1`,
`next_attempt_at = now + CLAIM_LEASE`) and commits, sends, then records the result here in a new
session with `record_result`.

A lease instead of a `sending` status: a worker that dies between the claim and the record
leaves the row `pending`; once the lease runs out it is sent again with the same stored
`idempotency_key`, so Resend answers with the first send instead of sending twice.

The bodies hold a live link and code, so they are set to NULL after a send and after every final
failure (`failed`). For a failed row `next_attempt_at` holds the time it failed. Nothing here
logs an address, a body or a key.
"""

from __future__ import annotations

import html
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..integrations.resend_client import OutboundMessage, SendResult
from ..models import OutboundEmail
from ..models.outbound_email import OUTBOUND_EMAIL_KINDS

# How long a claimed row is left alone before another tick may send it again (a crash).
CLAIM_LEASE = timedelta(minutes=2)
# Wait after the 1st, 2nd, 3rd and 4th retryable failure; the 5th attempt's failure is final.
BACKOFF = (
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=5),
    timedelta(minutes=15),
)
MAX_ATTEMPTS = 5
LAST_ERROR_MAX = 200
# A `hold` (the key or the sender domain was refused, HI-01) waits this long before the row is
# tried again; the attempt is returned, so a hold never fails a message.
HOLD_WAIT = timedelta(minutes=5)
# A `throttled` answer (Resend's per-second rate limit, WR-03): our own pacing, so the attempt is
# returned and the row is due again a few seconds later.
THROTTLE_WAIT = timedelta(seconds=10)
# A row with no `expires_at` never expires, but the answers that return the attempt (quota, hold,
# throttled) would otherwise cycle it forever: past this age such an answer fails it (IN-07).
UNEXPIRING_MAX_AGE = timedelta(days=7)
_RETURNS_ATTEMPT = ("quota", "hold", "throttled")

LOGIN_LINK_SUBJECT = "Your sign-in link for Ulbi Tracker"
VERIFY_EMAIL_SUBJECT = "Confirm your email for Ulbi Tracker"
_IGNORE_LINE = "If you did not ask for this, ignore this email."


async def queue(
    db: AsyncSession,
    *,
    kind: str,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None,
    expires_at: datetime | None = None,
    now: datetime,
) -> OutboundEmail:
    """Add one pending message to the outbox and flush. The caller commits."""
    if kind not in OUTBOUND_EMAIL_KINDS:
        raise ValueError("unknown outbound email kind")
    row = OutboundEmail(
        kind=kind,
        to_email=to_email.strip(),
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        status="pending",
        attempts=0,
        # Random, never derived from the row id: SQLite can reuse ids after a restore (A4).
        idempotency_key="outbound-" + uuid.uuid4().hex,
        created_at=now,
        next_attempt_at=now,
        expires_at=expires_at,
    )
    db.add(row)
    await db.flush()
    return row


# ── message builders (pure, D-08) ──────────────────────────────────────────────


def login_link_message(url: str, code: str) -> tuple[str, str, str]:
    """`(subject, text, html)` of the sign-in mail. The code is never in the subject, which
    lock screens show."""
    text = (
        f"Sign in to Ulbi Tracker:\n{url}\n\n"
        f"Or enter this code: {code}\n\n"
        "The link and the code work once, for 15 minutes.\n"
        f"{_IGNORE_LINE}\n"
    )
    body_html = (
        f'<p><a href="{html.escape(url)}">Sign in to Ulbi Tracker</a></p>'
        f"<p>{html.escape(url)}</p>"
        f"<p>Or enter this code: <strong>{html.escape(code)}</strong></p>"
        "<p>The link and the code work once, for 15 minutes.</p>"
        f"<p>{_IGNORE_LINE}</p>"
    )
    return LOGIN_LINK_SUBJECT, text, body_html


def verify_email_message(url: str) -> tuple[str, str, str]:
    """`(subject, text, html)` of the address confirmation mail."""
    intro = "Confirm this address for your Ulbi Tracker account:"
    text = f"{intro}\n{url}\n\nThe link works once, for 48 hours.\n{_IGNORE_LINE}\n"
    body_html = (
        f"<p>{intro}</p>"
        f'<p><a href="{html.escape(url)}">{html.escape(url)}</a></p>'
        "<p>The link works once, for 48 hours.</p>"
        f"<p>{_IGNORE_LINE}</p>"
    )
    return VERIFY_EMAIL_SUBJECT, text, body_html


# ── worker helpers ─────────────────────────────────────────────────────────────


async def next_due(db: AsyncSession, *, now: datetime) -> OutboundEmail | None:
    """The next due pending row (`next_attempt_at <= now`), or None. Sign-in links (`login_link`)
    come before every other kind, then the oldest due first (WR-01 round 2): a 15-minute link
    must never wait behind a flood of 48-hour confirmation mails until it expires unsent."""
    return (
        await db.execute(
            select(OutboundEmail)
            .where(OutboundEmail.status == "pending", OutboundEmail.next_attempt_at <= now)
            .order_by(
                case((OutboundEmail.kind == "login_link", 0), else_=1),
                OutboundEmail.next_attempt_at,
                OutboundEmail.id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()


def snapshot(row: OutboundEmail) -> OutboundMessage:
    return OutboundMessage(
        id=row.id,
        to_email=row.to_email,
        subject=row.subject,
        body_text=row.body_text or "",
        body_html=row.body_html,
        idempotency_key=row.idempotency_key,
    )


async def sent_in_last_24h(db: AsyncSession, *, now: datetime) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(OutboundEmail)
            .where(
                OutboundEmail.status == "sent", OutboundEmail.sent_at > now - timedelta(hours=24)
            )
        )
    ).scalar_one()


def fail(row: OutboundEmail, *, error: str, now: datetime) -> None:
    """Final failure: `failed`, the error code, both bodies NULL."""
    row.status = "failed"
    row.last_error = error[:LAST_ERROR_MAX]
    row.body_text = None
    row.body_html = None
    row.next_attempt_at = now


def fail_expired(row: OutboundEmail, *, now: datetime) -> None:
    """The link inside has expired: never send it."""
    fail(row, error="expired", now=now)


async def expire_pending(db: AsyncSession, *, now: datetime) -> int:
    """Fail every pending row whose link has expired, whatever the backend (WR-01): `failed`,
    `expired`, both bodies NULL, so `prune` can drop it a week later. Under the `disabled`
    backend nothing else ever moves these rows. A NULL `expires_at` never expires here. One
    set-based statement; returns how many rows it failed. The worker commits."""
    result = await db.execute(
        update(OutboundEmail)
        .where(
            OutboundEmail.status == "pending",
            OutboundEmail.expires_at.is_not(None),
            OutboundEmail.expires_at <= now,
        )
        .values(
            status="failed",
            last_error="expired",
            body_text=None,
            body_html=None,
            next_attempt_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount or 0


def _next_utc_midnight(now: datetime) -> datetime:
    day = now.astimezone(UTC).date() + timedelta(days=1)
    return datetime.combine(day, time(0, 0), tzinfo=UTC)


def _return_attempt(row: OutboundEmail, result: SendResult, *, until: datetime) -> None:
    """An answer about the provider, not the message: give the claim's attempt back and wait."""
    row.attempts = max(row.attempts - 1, 0)
    row.last_error = result.error[:LAST_ERROR_MAX]
    row.next_attempt_at = until


async def record_result(
    db: AsyncSession, *, row_id: int, result: SendResult, now: datetime
) -> None:
    """Store the outcome of one send of a claimed row and flush. The worker commits."""
    row = await db.get(OutboundEmail, row_id)
    if row is None or row.status != "pending":
        return
    if (
        result.outcome in _RETURNS_ATTEMPT
        and row.expires_at is None
        and row.created_at <= now - UNEXPIRING_MAX_AGE
    ):
        fail(row, error=result.error, now=now)
    elif result.outcome == "sent":
        row.status = "sent"
        row.sent_at = now
        row.provider_id = result.provider_id
        row.last_error = None
        row.body_text = None
        row.body_html = None
    elif result.outcome == "retry":
        if row.attempts >= MAX_ATTEMPTS:
            fail(row, error=result.error, now=now)
        else:
            row.last_error = result.error[:LAST_ERROR_MAX]
            row.next_attempt_at = now + BACKOFF[max(row.attempts, 1) - 1]
    elif result.outcome == "quota":
        # The provider's daily (or monthly) quota: retrying before its reset is useless, and the
        # wait is not this message's fault, so it does not count against MAX_ATTEMPTS.
        _return_attempt(row, result, until=_next_utc_midnight(now))
    elif result.outcome == "hold":
        # The key or the sender domain was refused (HI-01): a setup fault, not the message's.
        # The body stays; the row waits for the fix or its own expiry.
        _return_attempt(row, result, until=now + HOLD_WAIT)
    elif result.outcome == "throttled":
        _return_attempt(row, result, until=now + THROTTLE_WAIT)
    else:
        fail(row, error=result.error, now=now)
    await db.flush()


# ── counts for the lead's status card (05.1-20) ─────────────────────────────────


@dataclass(frozen=True)
class OutboxCounts:
    backend: str
    pending: int
    sent_24h: int
    failed_24h: int


async def outbox_counts(db: AsyncSession, *, now: datetime) -> OutboxCounts:
    since = now - timedelta(hours=24)

    async def _count(*where) -> int:
        return (
            await db.execute(select(func.count()).select_from(OutboundEmail).where(*where))
        ).scalar_one()

    return OutboxCounts(
        backend=settings.email_backend,
        pending=await _count(OutboundEmail.status == "pending"),
        sent_24h=await _count(OutboundEmail.status == "sent", OutboundEmail.sent_at > since),
        failed_24h=await _count(
            OutboundEmail.status == "failed", OutboundEmail.next_attempt_at > since
        ),
    )
