"""/api/v1 GitHub read and lead routes (D-07, D-09, D-21, D-22, D-25): a ticket's Development
data, and the lead-only status, scheduled jobs, recent deliveries, resync and unmapped accounts.
The status handler reads the worker heartbeat file and the jobs handler passes the scheduler
registry in, so `github_service` never imports `src/worker/`.

Thin adapters: `github_service` owns every rule and every authorization check (MCP calls the
same functions), and these handlers own the transaction. The read routes use the stored
`ticket_git_links` snapshots only. `POST /github/resync` (lead) is the one route that may reach
GitHub, and only through `worker/runners.reconcile`: the handler first commits its own (auth)
transaction, so no session of this request is open while the runner waits on the network
(RESEARCH Pitfall 8). `POST /github/schema/resync` (lead, Phase 11, D-16) only asks the worker
to check the database schema page (`db_schema_service.request_refresh`); it never calls GitHub.
`GET /github/status` carries that page's `db_schema` block.

Handler names drive the generated hook names (`useGetTicketDevelopmentQuery`, …); keep them
distinct from the hand-written ticket endpoints.
"""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import SessionLocal, get_db
from ...core.deps import get_current_user
from ...integrations.github_client import GitHubClient, GitHubError
from ...models import User
from ...schemas import (
    DbSchemaStatus,
    DeliveryRow,
    DevelopmentResponse,
    EmailOutboxStatus,
    GithubStatusResponse,
    JobState,
    MapUnmappedRequest,
    ResyncHeld,
    ResyncMove,
    ResyncRequest,
    ResyncResponse,
    TelegramOutboxStatus,
    UnmappedAccountRow,
    UnmappedSuggestion,
    UserResponse,
)
from ...services import (
    db_schema_service,
    email_service,
    github_service,
    telegram_service,
    ticket_service,
)
from ...worker import health, runners, scheduler

router = APIRouter()

# `UL-42`, `ul-42`, `42` or `#42`: malformed is 422 `invalid_ticket_key`, missing 404 `not_found`.
_TICKET_REF = Path(description="Ticket key like UL-42, or the bare number")


@router.get("/tickets/{ticket_ref}/development", response_model=DevelopmentResponse)
async def get_ticket_development(
    ticket_ref: str = _TICKET_REF,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DevelopmentResponse:
    """The ticket's pull requests and branches from stored GitHub snapshots, in a stable
    server-defined order (driving PRs first). Any signed-in teammate may read it."""
    ticket = await ticket_service.get_ticket_by_ref(db, ticket_ref)
    view = await github_service.development(db, ticket)
    await db.commit()
    return DevelopmentResponse(
        ticket_key=view.ticket_key, pull_requests=view.pull_requests, branches=view.branches
    )


def github_client() -> AbstractAsyncContextManager[GitHubClient | None]:
    """The server's GitHub client, or None without `GITHUB_TOKEN` (D-24). Tests replace this
    with a client on `httpx.MockTransport`."""
    return GitHubClient.maybe(settings)


@router.post("/github/resync", response_model=ResyncResponse)
async def resync_github(
    data: ResyncRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResyncResponse:
    """Lead only (D-22). Bring one ticket (`ticket`), or every open ticket with GitHub links,
    in line with GitHub. With the server token it refetches PRs, reviews, CI and branches;
    without one it recomputes from the stored snapshots (`mode: recompute_only`). Protected
    tickets (BLOCKED, WONTFIX, IDEA, DONE) are reported in `held`, never moved. A GitHub failure
    is a 502 with a stable code; a one-ticket resync that fails changes nothing."""
    await db.commit()  # end the auth transaction before any network wait (Pitfall 8)
    try:
        async with github_client() as client:
            result = await runners.reconcile(
                SessionLocal, actor=me, ticket_ref=data.ticket, client=client
            )
    except GitHubError as exc:
        # 502 `github_token_rejected` (401, or a token without access), `github_rate_limited`
        # (429, 403 rate limit) or `github_unavailable` (5xx, timeout, transport, odd answer).
        # The detail is static: never GitHub's body, a header or the token.
        raise exc.as_app_error() from None
    return ResyncResponse(
        mode=result.mode,
        tickets_checked=result.tickets_checked,
        tickets_moved=result.tickets_moved,
        tickets_failed=result.tickets_failed,
        incomplete=result.incomplete,
        moved=[
            ResyncMove(key=o.key, from_status=o.moved[0], to_status=o.moved[1])
            for o in result.moved
            if o.moved is not None
        ],
        held=[ResyncHeld(key=o.key, status=o.held) for o in result.held if o.held is not None],
    )


@router.get("/github/status", response_model=GithubStatusResponse)
async def get_github_status(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GithubStatusResponse:
    """Lead only (D-07). Whether the worker is alive (heartbeat age in whole seconds, null when
    it never ran), whether the webhook secret, the token and the delivery sweep are configured
    (booleans only, never the values), the inbox counts, the newest delivery, the number of
    unmapped GitHub accounts, and the mail outbox (`email`, D-13): the backend the worker sends
    with, the messages waiting, and those sent and failed in the last 24 hours; and Telegram
    (`telegram`, D-24): whether it is on, whether a working team chat is bound, the same three
    outbox counts and how many people are linked; and the database schema page (`db_schema`,
    Phase 11 D-07): its configured public names and its last check, codes only. Counts only:
    never the Resend key, the bot token, an address, a chat id, a username or a body."""
    # The heartbeat is a small local file; the adapter reads it so the service never touches
    # the worker package.
    beat = health.read_heartbeat(settings.WORKER_HEARTBEAT_PATH)
    now = datetime.now(UTC)
    # `github_service.status` runs `require_lead` first, so a member never reaches the counts.
    view = await github_service.status(db, actor=me, heartbeat=beat, now=now)
    counts = await email_service.outbox_counts(db, now=now)
    # Also after the lead check above: `status_counts` does not check the actor itself.
    tg = await telegram_service.status_counts(db, now=now)
    schema = await db_schema_service.status_view(db, actor=me)
    await db.commit()
    return GithubStatusResponse(
        org=view.org,
        webhook_configured=view.webhook_configured,
        token_configured=view.token_configured,
        sweep_configured=view.sweep_configured,
        worker=view.worker,
        queue=view.queue,
        unmapped_count=view.unmapped_count,
        last_delivery=view.last_delivery,
        email=EmailOutboxStatus(
            backend=counts.backend,
            pending=counts.pending,
            sent_24h=counts.sent_24h,
            failed_24h=counts.failed_24h,
        ),
        telegram=TelegramOutboxStatus(
            enabled=tg.enabled,
            team_chat_bound=tg.team_chat_bound,
            pending=tg.pending,
            sent_24h=tg.sent_24h,
            failed_24h=tg.failed_24h,
            linked_users=tg.linked_users,
        ),
        db_schema=_db_schema_status(schema),
    )


def _db_schema_status(view: db_schema_service.DbSchemaStatusView) -> DbSchemaStatus:
    return DbSchemaStatus(
        enabled=view.enabled,
        repo=view.repo,
        path=view.path,
        branch=view.branch,
        page_path=view.page_path,
        pending=view.pending,
        requested_at=view.requested_at,
        checked_at=view.checked_at,
        outcome=view.outcome,
        error=view.error,
        commit_sha=view.commit_sha,
        commit_at=view.commit_at,
        ok_at=view.ok_at,
    )


@router.post("/github/schema/resync", response_model=DbSchemaStatus, status_code=202)
async def resync_db_schema(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DbSchemaStatus:
    """Lead only (Phase 11, D-16). Ask the worker to check the database schema page now; the
    worker's next tick runs the check, and `GET /github/status` shows the outcome. This route
    never calls GitHub. A check already waiting is answered as it is (nothing new is asked). 409
    `db_schema_off` while `DB_SCHEMA_REPO` is empty; 429 `rate_limited` when nothing is waiting
    and the last request (a Resync or a push) is under 30 seconds old."""
    view = await db_schema_service.request_refresh(db, actor=me, now=datetime.now(UTC))
    await db.commit()
    return _db_schema_status(view)


@router.get("/system/jobs", response_model=list[JobState])
async def list_system_jobs(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[JobState]:
    """Lead only (D-07). Every scheduled worker job, whether it is on (or why not: a missing
    prerequisite, `needs_token` or `needs_token_and_hook`, or `turned_off` by its own setting)
    and its last run."""
    specs = [github_service.JobSpec(name=j.name, needs=j.needs) for j in scheduler.JOBS.values()]
    rows = await github_service.job_states(db, actor=me, jobs=specs)
    await db.commit()
    return rows


@router.get("/github/deliveries", response_model=list[DeliveryRow])
async def list_github_deliveries(
    limit: int = Query(20, ge=1, le=20),
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DeliveryRow]:
    """Lead only (D-09). The newest webhook deliveries (default and at most 20), newest first,
    with their processing status and error; never the payload."""
    rows = await github_service.recent_deliveries(db, actor=me, limit=limit)
    await db.commit()
    return rows


@router.get("/github/unmapped", response_model=list[UnmappedAccountRow])
async def list_unmapped_accounts(
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UnmappedAccountRow]:
    """Lead only (D-21). GitHub accounts that moved tickets but map to no teammate (their work
    is credited to the built-in GitHub account), newest activity first, each with up to 3
    likely teammates. Dismissed accounts are not listed."""
    views = await github_service.list_unmapped(db, actor=me)
    await db.commit()
    return [
        UnmappedAccountRow(
            id=v.id,
            login=v.login,
            last_seen=v.last_seen,
            sample_ref=v.sample_ref,
            suggestions=[
                UnmappedSuggestion(
                    user_id=u.id, name=u.name, username=u.username, github_login=u.github_login
                )
                for u in v.suggestions
            ],
        )
        for v in views
    ]


@router.post("/github/unmapped/{account_id}/map", response_model=UserResponse)
async def map_unmapped_account(
    account_id: int,
    data: MapUnmappedRequest,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Lead only (D-21). Give the teammate this GitHub handle (replacing any other) and bind the
    account's id, so its next activity is credited to them; the row leaves the list. Past
    activity stays credited to GitHub. 404 `unmapped_account_not_found` (missing, mapped or
    dismissed), 409 `github_login_taken`, 409 `system_user`."""
    user = await github_service.map_unmapped(
        db, actor=me, account_id=account_id, user_id=data.user_id
    )
    await db.commit()
    await db.refresh(user)
    out = UserResponse.model_validate(user)
    await db.commit()  # the refresh opened a BEGIN IMMEDIATE transaction
    return out


@router.post("/github/unmapped/{account_id}/dismiss", status_code=204)
async def dismiss_unmapped_account(
    account_id: int,
    me: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Lead only (D-21). Hide the account from the prompt. Its activity keeps moving tickets,
    credited to GitHub. 404 `unmapped_account_not_found` (missing, mapped or dismissed)."""
    await github_service.dismiss_unmapped(db, actor=me, account_id=account_id)
    await db.commit()
    return Response(status_code=204)
