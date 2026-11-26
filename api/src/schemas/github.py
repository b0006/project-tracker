"""GitHub read schemas (D-25): a ticket's Development data and the compact PR summary on ticket
rows.

Everything here comes from stored `ticket_git_links` snapshots; no request reaches GitHub. Text
fields (titles, refs, logins) are untrusted org-member input: the API returns them as plain text,
the UI renders them as text and guards links with `safeGithubUrl` (T-04-18).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

PrState = Literal["open", "closed", "merged", "unknown"]
ReviewState = Literal["none", "review_required", "approved", "changes_requested"]
CiState = Literal["none", "pending", "success", "failure"]
LinkSource = Literal["webhook", "reconcile", "manual"]


class GitAuthor(BaseModel):
    """The GitHub account behind a PR or a push. `user_id` and `name` are the mapped teammate
    (bound numeric id first, else a case-insensitive login match), or null when unmapped."""

    login: str | None
    user_id: int | None
    name: str | None


class DevPullRequest(BaseModel):
    id: int  # the link row id (stable per ticket and PR)
    repo: str  # `owner/name`
    repo_name: str  # the repo without the owner, for `project-tracker#12`
    number: int
    title: str | None
    url: str | None  # GitHub's html_url from the snapshot
    state: PrState
    draft: bool
    head_ref: str
    base_ref: str | None
    default_branch: str | None
    # Merged into the repo's default branch: only this counts as DONE (D-15). A merge into
    # another branch (e.g. develop) is false, with `base_ref` saying where it went.
    merged_into_default: bool
    review_state: ReviewState
    ci_state: CiState
    is_revert: bool
    drives: bool  # false = "Linked only": the key is only in the body or commits (D-11)
    source: LinkSource
    author: GitAuthor
    updated_at: datetime  # GitHub's updated_at when known, else when the tracker stored it


class DevBranch(BaseModel):
    id: int
    repo: str
    repo_name: str
    ref: str
    url: str  # `https://github.com/{repo}/tree/{ref}`, built server-side
    exists: bool  # false once the branch was deleted on GitHub
    drives: bool
    author: GitAuthor  # who pushed last
    updated_at: datetime


class DevelopmentResponse(BaseModel):
    """`GET /tickets/{ticket_ref}/development`. The order is server-defined and stable (Edge 13):
    driving PRs (ready open, draft, merged, closed; newest update first; ties by PR number), then
    linked-only PRs in the same order; branches driving before linked, existing before deleted,
    then by name. A branch that is the head of a listed PR is not repeated."""

    ticket_key: str
    pull_requests: list[DevPullRequest]
    branches: list[DevBranch]


class PrSummary(BaseModel):
    """The most advanced driving PR of a ticket (merged > open ready > draft > closed), on every
    REST ticket row. `count` is the number of driving PRs; revert and linked-only PRs are not
    counted, so a ticket with only those has `pr: null`."""

    count: int
    state: Literal["open", "draft", "merged", "closed"]
    review: ReviewState
    ci: CiState


class TeamPr(BaseModel):
    """One open PR on the team read model (D-26): a person's open PRs, the team's PRs waiting
    for a review, and My work's review requests. A PR appears once per list with every ticket it
    is linked to (`ticket_keys`, driving tickets first, then by key). `state` is `open` (ready)
    or `draft`. `waiting_days` (whole TEAM_TZ days since the PR became ready) is set only on
    `prs_waiting_review`; `requested_on` (the TEAM_TZ day the review was requested) only on
    `reviews`. A PR is a row on work, never a number on a person."""

    repo: str
    repo_name: str
    number: int
    title: str | None
    url: str | None
    state: Literal["open", "draft"]
    review_state: ReviewState
    ci_state: CiState
    head_ref: str
    ticket_keys: list[str]
    author: GitAuthor
    waiting_days: int | None = None
    requested_on: date | None = None
    updated_at: datetime


class ResyncRequest(BaseModel):
    """`POST /github/resync`: one ticket (`UL-42`, `42`, `#42`), or omitted / null for every
    open ticket that has GitHub links (D-22)."""

    ticket: str | None = Field(default=None, max_length=32)


class ResyncMove(BaseModel):
    key: str
    from_status: str
    to_status: str


class ResyncHeld(BaseModel):
    """A ticket whose links point at another status, left alone because a person parked or
    finished it (BLOCKED, WONTFIX, IDEA, DONE)."""

    key: str
    status: str


class ResyncResponse(BaseModel):
    """What the resync did. `mode` is `fetched` when the server token refetched from GitHub,
    `recompute_only` without a token (stored snapshots only, D-24). `incomplete` is true when the
    time budget ran out before every ticket was checked. Moves are credited to the PR author."""

    mode: Literal["fetched", "recompute_only"]
    tickets_checked: int
    tickets_moved: int
    tickets_failed: int
    incomplete: bool
    moved: list[ResyncMove]
    held: list[ResyncHeld]


# ── Lead status (D-07, D-23, D-24) ───────────────────────────────────────────────────────────


class WorkerHealth(BaseModel):
    """The worker heartbeat as of the response: whole seconds since the last tick (never
    negative), or null when no heartbeat file exists or it cannot be read. `last_tick_ok` is
    false when the last tick raised."""

    age_seconds: int | None
    last_tick_ok: bool | None


class QueueCounts(BaseModel):
    pending: int
    failed: int


class LastDelivery(BaseModel):
    received_at: datetime
    event: str
    action: str | None


class EmailOutboxStatus(BaseModel):
    """The mail outbox as of the response (D-13, D-14): the backend the worker sends with and
    counts only, never the Resend key, an address, a subject or a body. `pending` is every row
    still waiting; `sent_24h` and `failed_24h` cover the last 24 hours."""

    backend: Literal["resend", "console", "disabled"]
    pending: int
    sent_24h: int
    failed_24h: int


class TelegramOutboxStatus(BaseModel):
    """Telegram as of the response (D-24, D-31): counts and booleans only, never the bot token,
    a chat id, a username or a message body (D-25). `enabled` is whether the server has a bot
    token; `team_chat_bound` is a bound team chat that is not broken; `pending` is every row
    still waiting; `sent_24h` and `failed_24h` cover the last 24 hours; `linked_users` counts
    the active people (never the system account) whose Telegram is connected."""

    enabled: bool
    team_chat_bound: bool
    pending: int
    sent_24h: int
    failed_24h: int
    linked_users: int


class DbSchemaStatus(BaseModel):
    """The database schema page (Phase 11, D-07, D-16), also the answer of
    `POST /github/schema/resync`. `enabled` is whether `DB_SCHEMA_REPO` is set; `repo`, `path`
    and `branch` are the configured public names (null while off; `branch` null = the
    repository's default branch); `page_path` is the Docs page it writes. `pending` is a check
    asked for (by a push or a Resync) that the worker has not run yet; `requested_at` is the last
    request. The last check: `checked_at`, `outcome` and, for `error`, one of nine codes; the
    commit of the last good check (`commit_sha`, `commit_at`) and its time (`ok_at`). Never a
    token, a URL or GitHub's text."""

    enabled: bool
    repo: str | None
    path: str | None
    branch: str | None
    page_path: str
    pending: bool
    requested_at: datetime | None
    checked_at: datetime | None
    outcome: Literal["updated", "unchanged", "error"] | None
    error: (
        Literal[
            "schema_not_found",
            "schema_too_large",
            "schema_not_text",
            "github_rate_limited",
            "github_token_rejected",
            "github_unavailable",
            "page_path_taken",
            "schema_page_too_long",
            "internal_error",
        ]
        | None
    )
    commit_sha: str | None
    commit_at: datetime | None
    ok_at: datetime | None


class GithubStatusResponse(BaseModel):
    """`GET /github/status` (lead only). Configuration is booleans only, except `db_schema`'s
    public repository, branch and file path names: never the webhook secret, the token or the
    hook id. `sweep_configured` needs the token, the hook id and the hook scope (D-23).
    `last_delivery` is the newest inbox row, a ping included.
    `email` is the mail outbox (05.1, D-13): the backend name and counts only. `telegram` is the
    Telegram outbox and linking (D-24): counts and booleans only. `db_schema` is the database
    schema page (Phase 11, D-07): its public configuration and its last check, codes only."""

    org: str
    webhook_configured: bool
    token_configured: bool
    sweep_configured: bool
    worker: WorkerHealth
    queue: QueueCounts
    unmapped_count: int
    last_delivery: LastDelivery | None
    email: EmailOutboxStatus
    telegram: TelegramOutboxStatus
    db_schema: DbSchemaStatus


# ── Scheduled jobs and recent deliveries (D-07, D-09) ────────────────────────────────────────


class JobRun(BaseModel):
    """One `scheduled_runs` row: `status` is `running`, `done` or `failed`; `error` is at most
    500 characters (the worker stores no more)."""

    period_key: str
    status: Literal["running", "done", "failed"]
    started_at: datetime
    finished_at: datetime | None
    attempts: int
    error: str | None


class JobState(BaseModel):
    """A registered worker job. `enabled` is false when its prerequisite is missing:
    `needs_token` (GITHUB_TOKEN) or `needs_token_and_hook` (the token plus GITHUB_HOOK_ID and
    GITHUB_HOOK_SCOPE), or when its own setting switches it off: `turned_off`
    (`daily_reminder` with DAILY_REMINDER_ENABLED=false). `last_run` is the newest run by start
    time, or null."""

    job: str
    enabled: bool
    off_reason: Literal["needs_token", "needs_token_and_hook", "turned_off"] | None
    last_run: JobRun | None


class DeliveryRow(BaseModel):
    """One webhook inbox row, never its payload. `status` is `pending`, `done`, `failed` or
    `ignored`."""

    delivery_id: str
    event: str
    action: str | None
    repo: str | None
    status: Literal["pending", "done", "failed", "ignored"]
    received_at: datetime
    processed_at: datetime | None
    error: str | None


# ── Unmapped GitHub accounts (D-21) ──────────────────────────────────────────────────────────


class UnmappedSuggestion(BaseModel):
    """A likely teammate behind an unmapped login (active, never the built-in account).
    `github_login` is their current handle, if any: mapping replaces it."""

    user_id: int
    name: str
    username: str
    github_login: str | None


class UnmappedAccountRow(BaseModel):
    """An undismissed GitHub account that moved tickets credited to the built-in GitHub
    account. `login` and `sample_ref` are GitHub input, rendered as text. `suggestions` (at most
    3) are in server order: exact match, then prefix or substring, then a near spelling."""

    id: int
    login: str
    last_seen: datetime
    sample_ref: str | None
    suggestions: list[UnmappedSuggestion]


class MapUnmappedRequest(BaseModel):
    """`POST /github/unmapped/{account_id}/map`: the teammate the account belongs to."""

    user_id: int
