"""Runtime configuration. All values come from environment variables.

`ENVIRONMENT=production` (set by deploy/compose.yml, D-26) makes the Settings model itself refuse
unsafe defaults, so every entry point that imports `settings` fails closed: the api, alembic's
env.py, the CLI and the MCP server alike. Development, CI and the OpenAPI export keep the
`development` default and are unaffected (Pitfall 9).
"""

from __future__ import annotations

import re
from datetime import time, timedelta
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator
from pydantic_core import PydanticUseDefault
from pydantic_settings import BaseSettings, SettingsConfigDict

from .wip import BLOCKED_EXTRA_RANGE, PERSON_LIMIT_RANGE, REVIEW_LIMIT_RANGE
from .zone_names import ACCEPTED as ACCEPTED_ZONES

# Development-only signing key. Anyone who reads this repo can forge tokens signed with it.
DEV_JWT_SECRET = "dev-insecure-change-me"
_MIN_PROD_SECRET_LEN = 32
# GitHub's own limits (owner ≤ 39 of [A-Za-z0-9-], repository ≤ 100 of [A-Za-z0-9._-]), as the
# client checks them; ASCII digits only for the hook id.
_HOOK_REPO_SCOPE_RE = re.compile(r"repo:[A-Za-z0-9-]{1,39}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}")
_HOOK_ID_RE = re.compile(r"[0-9]{1,20}")
# `DB_SCHEMA_REPO` (Phase 11, D-15): the same owner/name rule without `repo:`; and one segment of
# `DB_SCHEMA_PATH`.
_DB_SCHEMA_REPO_RE = re.compile(r"[A-Za-z0-9-]{1,39}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}")
_DB_SCHEMA_PATH_SEGMENT_RE = re.compile(r"[A-Za-z0-9._-]+")
# A 24-hour wall-clock time, two digits each: `13:00`, `09:30`, `00:00` to `23:59`.
_HH_MM_RE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
# `H-H` or `HH-HH` start and end hours of the Telegram quiet window in TEAM_TZ (Phase 6, D-11).
_QUIET_HOURS_RE = re.compile(r"([0-9]{1,2})-([0-9]{1,2})")
# The only Bot API root production may use (A27): the token travels in the request path.
_TELEGRAM_API_BASE = "https://api.telegram.org"
# The mail outbox and the Telegram step budgets together at most (outbox WR-07): the mail step
# may overrun its deadline by one 10 s send, and inbox, cycle, the jobs' start and the 5 s tick
# sleep come on top, all under the 60 s heartbeat (`worker/health.py`).
STEP_BUDGETS_MAX_SECONDS = 40.0


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A validation error must never echo the input values: they include JWT_SECRET.
        hide_input_in_errors=True,
    )

    # --- Deployment ---
    ENVIRONMENT: Literal["development", "production"] = "development"

    # --- JWT ---
    JWT_SECRET: str = Field(default=DEV_JWT_SECRET)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_HOURS: int = 12
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- Database ---
    DATABASE_URL: str = "sqlite+aiosqlite:////data/skutickr.db"

    # --- Attachments ---
    ATTACHMENTS_DIR: str = "/data/attachments"
    MAX_UPLOAD_SIZE_BYTES: int = 25 * 1024 * 1024

    # --- CORS ---
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # --- Refresh token cookie ---
    REFRESH_TOKEN_COOKIE_NAME: str = "skutickr_refresh_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_DOMAIN: str = ""

    # --- Rate limiting ---
    LOGIN_RATE_LIMIT: str = "5/minute"
    # Login for all clients together (WR-09): bounds concurrent Argon2 work (64 MiB each) however
    # many addresses an attacker uses. Nine users never come close.
    LOGIN_GLOBAL_RATE_LIMIT: str = "60/minute"
    # Public CSP violation sink (POST /api/v1/csp-report), per client address. Checked before the
    # global limit, and the hourly cap is a fifth of it, so one client cannot drain it (WR-30).
    CSP_REPORT_RATE_LIMIT: str = "20/minute;60/hour"
    # The same sink, all clients together (WR-07): a handful of addresses cannot rotate the real
    # API logs away through it.
    CSP_REPORT_GLOBAL_RATE_LIMIT: str = "300/hour"
    # Email-link sign-in (Phase 5.1, D-12). Every slowapi limit is read per request, so tests can
    # lower it; the per-client one is checked before the global one, so one client cannot drain
    # the global bucket for everyone.
    # POST /auth/email-link per client address.
    EMAIL_LINK_RATE_LIMIT: str = "5/15minutes"
    # The same route for all clients together: a flood guard far above real use.
    EMAIL_LINK_GLOBAL_RATE_LIMIT: str = "300/hour"
    # Links one address may be sent, counted from `auth_links` (restart-safe). Above either cap
    # the request still answers the same 202 and sends nothing.
    EMAIL_LINK_PER_ADDRESS_15M: int = 3
    EMAIL_LINK_PER_ADDRESS_DAY: int = 10
    # Mail of every kind queued in the outbox per hour and per 24 h: keeps Resend's free tier
    # (100 a day) safe. Above it the request answers the same 202, queues nothing, and the api
    # logs a WARNING.
    EMAIL_GLOBAL_HOURLY_CAP: int = 50
    EMAIL_GLOBAL_DAILY_CAP: int = 90
    # The least time POST /auth/email-link takes to answer (WR-03): the DB work for a live
    # account (counts, supersede, insert, outbox) is a few milliseconds more than for an unknown
    # address, so both paths are padded to this floor. Tests set it to 0.
    EMAIL_LINK_MIN_RESPONSE_SECONDS: float = Field(0.3, ge=0, le=5)
    # POST /auth/email-link/consume and /auth/email-link/code, per client address and for all
    # clients together.
    LINK_SPEND_RATE_LIMIT: str = "10/15minutes"
    LINK_SPEND_GLOBAL_RATE_LIMIT: str = "120/hour"
    # Wrong codes after which an emailed link's code is dead (D-09); its token still works.
    LINK_CODE_MAX_ATTEMPTS: int = 5
    # Wrong codes one user's links may take in a rolling 24 h, summed over every `login` link
    # created in that window (WR-05). Above it the code path answers `invalid_link` without
    # checking the code, so the 6-digit space cannot be ground down link after link.
    LINK_CODE_MAX_WRONG_PER_DAY: int = 15
    # POST /auth/verify-email and /auth/verify-email/resend, per client address (D-12).
    VERIFY_EMAIL_RATE_LIMIT: str = "10/15minutes"
    # Confirmation mails one user may get per hour, counted from `auth_links` (D-12): the resend
    # route and a self email change (WR-01) share it.
    VERIFY_RESEND_PER_USER_HOUR: int = 3
    # The same confirmation mails per user per rolling 24 h (WR-01 round 2): without it the
    # hourly cap still allows 72 a day, most of the worker's daily send budget.
    VERIFY_EMAIL_DAILY_CAP: int = Field(6, ge=1, le=1000)
    # PATCH /users/{id} per client address (WR-01): a flood guard on profile edits, far above
    # what a person editing the Users page or Settings ever sends.
    PROFILE_PATCH_RATE_LIMIT: str = "30/minute"
    # POST /auth/register (/group12, D-30): per client address, and for all clients together
    # (a flood guard: 9 teammates register once each).
    REGISTER_RATE_LIMIT: str = "5/hour"
    REGISTER_GLOBAL_RATE_LIMIT: str = "30/hour;100/day"
    # Attempts per GitHub login (case- and `@`-insensitive) for all clients together, so no one
    # can hammer one member's login from many addresses (T-05.1-72). Checked after validation and
    # before Argon2 and GitHub. Counted in slowapi's in-memory storage (one uvicorn worker), so an
    # api restart resets it (T-05.1-73, accepted).
    REGISTER_PER_LOGIN_RATE_LIMIT: str = "5/hour"
    # GET/HEAD /calendar/{token}.ics (Phase 7, D-27) per client address: Google fetches every
    # subscriber's feed from shared addresses every few hours, so this is far above real use and
    # still stops a scan of guessed tokens from one address.
    CALENDAR_FEED_RATE_LIMIT: str = "60/hour"
    # The same route per token (keyed by a prefix of the token's sha256, never the token): a
    # leaked URL cannot be polled faster than a calendar app would.
    CALENDAR_FEED_TOKEN_RATE_LIMIT: str = "30/hour"

    # --- MCP (Model Context Protocol) endpoint at /mcp ---
    # Public URL of the API (issuer / resource URL the MCP auth metadata advertises).
    PUBLIC_API_URL: str = "http://localhost:8100"
    # Public URL of the web UI, used for ticket links returned by MCP tools.
    PUBLIC_UI_URL: str = "http://localhost:5173"
    # Comma-separated origins the UI was served from before (2026-11-30: https://ulbi.soadap.com,
    # which now redirects to the new host). Ticket text written then links docs as absolute URLs
    # on that origin; the doc-link scan (`docs_service._doc_link_re`) still accepts them, so the
    # Docs card and "Linked from" keep those links. Empty = only PUBLIC_UI_URL.
    PUBLIC_UI_FORMER_URLS: str = ""
    # DNS-rebinding protection: comma-separated Host values and Origin values the
    # MCP endpoint accepts. Add your domain in prod (e.g. "tracker.example.com").
    MCP_ALLOWED_HOSTS: str = "localhost:8100,127.0.0.1:8100,test"
    MCP_ALLOWED_ORIGINS: str = "http://localhost:8100,http://localhost:5173,https://claude.ai"

    # --- Weekly cycles (D-09) ---
    # IANA zone whose Monday 00:00 starts each cycle. A deploy setting, never UI surface.
    TEAM_TZ: str = "Europe/Moscow"
    # Team days without a status change after which an open ticket counts as stuck (D-15).
    # A deploy setting, never UI surface.
    STUCK_AFTER_DAYS: int = Field(3, ge=1, le=60)

    # --- Soft WIP limits (Phase 5.4, D-01): they only warn, never block ---
    # The env defaults; from 05.4-03 on the lead can change them at runtime (D-01a). The ranges
    # live in `core/wip.py`, so startup refuses exactly what the runtime control refuses.
    # Tickets one person may hold in IN_PROGRESS plus BLOCKED.
    WIP_PERSON_LIMIT: int = Field(1, ge=PERSON_LIMIT_RANGE[0], le=PERSON_LIMIT_RANGE[1])
    # One more slot while at least one of the person's tickets is BLOCKED.
    WIP_BLOCKED_EXTRA: int = Field(1, ge=BLOCKED_EXTRA_RANGE[0], le=BLOCKED_EXTRA_RANGE[1])
    # IN_REVIEW tickets team-wide before the queue is full ("review first").
    WIP_REVIEW_LIMIT: int = Field(5, ge=REVIEW_LIMIT_RANGE[0], le=REVIEW_LIMIT_RANGE[1])

    # --- Async daily (Phase 5.4, D-11) ---
    # The `TEAM_TZ` wall-clock time a day's daily is due by (HH:MM). A post saved later is
    # accepted and never labelled late; `on_time` is derived from the first save. A deploy
    # setting, never UI surface.
    DAILY_DUE_TIME: str = "13:00"
    # Team days a ticket named in a daily's Blocker field stays flagged on the team views
    # (D-14): today plus the previous team days, so 2 = today and yesterday. Computed on read.
    DAILY_BLOCKER_WINDOW_DAYS: int = Field(2, ge=1, le=14)
    # The worker's weekday `daily_reminder` bell notice at `DAILY_DUE_TIME` for members with no
    # post that day (D-16): the lead switches the 13:00 bell off without a UI.
    DAILY_REMINDER_ENABLED: bool = True
    # --- Meeting notices (Phase 7, D-20) ---
    # The worker's minute `meeting_notify` job: meeting notices (created, moved, cancelled) and
    # reminders in the bell. Off = the job is skipped (the jobs view says `turned_off`).
    MEETING_NOTIFY_ENABLED: bool = True
    # --- PR digest (Phase 12, D-07) ---
    # The worker's hourly `pr_digest` job: each lead's private Telegram digest of the org's new
    # PRs and the PRs waiting for review. Off = the job is skipped (the jobs view says
    # `turned_off`). No interval key: D-07 made it optional and the anti-Jira rule keeps it out.
    PR_DIGEST_ENABLED: bool = True

    # --- Background worker (`python -m src.worker`, D-02) ---
    # Seconds between ticks: short enough that the week closes and the inbox drains promptly,
    # long enough to stay idle on a 9-person team. The load test uses 0.2.
    WORKER_TICK_SECONDS: float = Field(5.0, gt=0, le=60)
    # Written after every tick; the compose healthcheck calls the worker unhealthy past 60 s.
    WORKER_HEARTBEAT_PATH: str = "/data/worker.heartbeat"

    # --- GitHub (Phase 4) ---
    # Shared secret of the org webhook (D-08). Empty means the receiver refuses every delivery
    # with 503 `webhook_disabled`: an unconfigured box fails closed instead of trusting anyone.
    # Production refuses a non-empty secret shorter than 32 characters (see the guard below).
    GITHUB_WEBHOOK_SECRET: str = ""
    # The one GitHub org whose repositories may move tickets (D-13). Deliveries for any other
    # owner (compared case-insensitively) are stored `ignored`, without their payload.
    GITHUB_ORG: str = "ulbi-project-group-12"
    # Optional server token for the outbound REST client (D-24): reconcile, the delivery sweep and
    # org invites use it; the webhook path needs only the secret above. A fine-grained PAT owned
    # by the lead with the org as resource owner, never the lead's personal `gh` token. Empty
    # turns those off (reconcile recomputes from stored snapshots only); the tracker then still
    # reads one public file anonymously, the database schema below (Phase 11, D-14).
    GITHUB_TOKEN: str = ""
    # The hook whose missed deliveries the worker re-requests every 30 minutes (D-23): its numeric
    # id (digits only) and where it lives, `org` (the GITHUB_ORG org hook) or
    # `repo:<owner>/<name>`. The sweep runs only when the token, the id and the scope are all set.
    GITHUB_HOOK_ID: str = ""
    GITHUB_HOOK_SCOPE: str = ""

    # --- DB schema page (Phase 11, D-15) ---
    # The product repository whose Prisma schema the worker turns into the read-only Docs page
    # `generated/db-schema` (nightly and after a push that touches the file), as `owner/name`.
    # Empty turns the page's refresh off. Read anonymously without GITHUB_TOKEN, with it when set.
    DB_SCHEMA_REPO: str = "ulbi-project-group-12/planktonic"
    # The branch to read. Empty = the repository's default branch.
    DB_SCHEMA_BRANCH: str = ""
    # The schema's path in the repository (relative, `/`-separated): a `.prisma` file, or a folder
    # of them (Prisma's multi-file schema; planktonic moved to `apps/api/prisma/schema/` in UL-125).
    DB_SCHEMA_PATH: str = "apps/api/prisma/schema"

    # --- Team docs (Phase 5, D-02) ---
    # Root of the repo docs bundle (`docs/ARCHITECTURE.md`, `docs/pattern-library/`, `docs/adr/`,
    # `_docs/MCP-SETUP.md`, repo-relative under it). Empty = the repo root, resolved from this
    # file (dev, tests, CI); the api image sets it to `/app/repo-docs` (see `docs_source_dir`).
    DOCS_SOURCE_DIR: str = ""

    # --- Email (Phase 5.1, D-14) ---
    # The Resend API key. Optional: without it production resolves the backend to `disabled`
    # and queued mail waits in the outbox. It travels only in the Authorization header of the
    # worker's Resend client and is never logged, stored or echoed.
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "Ulbi Tracker <noreply@tracker.planktonic.app>"
    # `resend`, `console` (the worker logs each message, links included: development only) or
    # `disabled` (rows stay pending). Unset means "follow the environment", see `email_backend`.
    EMAIL_BACKEND: Literal["resend", "console", "disabled"] | None = None
    # Messages the worker sends per rolling 24 h at most (A6): under Resend's free 100 per day.
    EMAIL_SEND_DAILY_BUDGET: int = Field(95, ge=1, le=10000)
    # The part of that budget kept for sign-in links (WR-01 round 2): once the day's sends reach
    # EMAIL_SEND_DAILY_BUDGET minus this, the worker sends only `login_link` rows and every other
    # kind waits (confirmation links live 48 h). Must stay below the budget.
    EMAIL_LOGIN_LINK_RESERVE: int = Field(20, ge=0, le=10000)
    # Wall time one outbox drain may take in all (WR-02): no new row is claimed past it, so a
    # slow provider cannot push the tick past the 60 s heartbeat. Each send is also cut off at
    # the Resend client's 10 s timeout as a whole, not per connect/read phase. At most 28: with
    # the Telegram step's 12 s minimum it must stay within STEP_BUDGETS_MAX_SECONDS (the sum rule
    # below, which holds with Telegram off too; R2-IN-02).
    OUTBOX_STEP_DEADLINE_SECONDS: float = Field(20.0, gt=0, le=28)

    # --- Telegram (Phase 6, D-26) ---
    # The bot token from @BotFather. Optional: without it the worker skips every Telegram step
    # (the fan-out still advances its watermark, so turning it on later replays nothing) and
    # production starts anyway. It travels only in the request path of the worker's Bot API
    # client and is never logged, stored or echoed (no validator message includes it).
    TELEGRAM_BOT_TOKEN: str = ""
    # Bot API root: the test seam (the fake Bot API in tests). Production refuses any other root
    # (A27, `_production_guard`): the token is part of every request path.
    TELEGRAM_API_BASE: str = _TELEGRAM_API_BASE
    # Quiet window for DMs in TEAM_TZ as start-end hours (`22-09`, across midnight); a DM due
    # inside it waits for the window's end (D-11). Empty turns quiet hours off.
    TELEGRAM_QUIET_HOURS: str = "22-09"
    # A chat gets at most one DM (a digest) per this many seconds (D-10).
    TELEGRAM_DM_MIN_INTERVAL_SECONDS: int = Field(60, ge=1, le=3600)
    # Bell notices older than this at fan-out never become DMs, so an outage floods nobody (A28:
    # seconds or ISO 8601 in the env).
    TELEGRAM_DM_MAX_AGE: timedelta = timedelta(hours=6)
    # Messages the Telegram outbox sends per worker tick at most (D-09).
    TELEGRAM_SENDS_PER_TICK: int = Field(10, ge=1, le=50)
    # Wall time the Telegram steps (poll and sends together, A22) may take per tick. The sender
    # claims a message only while a whole 10 s send still fits, hence at least 12. Together with
    # OUTBOX_STEP_DEADLINE_SECONDS it must stay within STEP_BUDGETS_MAX_SECONDS (outbox WR-07).
    TELEGRAM_STEP_DEADLINE_SECONDS: float = Field(15.0, ge=12, le=28)
    # Visible-text budget of one message in UTF-16 units, under Telegram's 4096 (A11).
    TELEGRAM_TEXT_BUDGET: int = Field(4000, ge=500, le=4096)

    @field_validator("EMAIL_BACKEND", mode="before")
    @classmethod
    def _blank_backend_is_unset(cls, value: object) -> object:
        # A compose `EMAIL_BACKEND: ${EMAIL_BACKEND:-}` passes an empty string: that is "unset".
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("DAILY_DUE_TIME")
    @classmethod
    def _daily_due_time_is_hh_mm(cls, value: str) -> str:
        if not _HH_MM_RE.fullmatch(value):
            raise ValueError("DAILY_DUE_TIME must be HH:MM")
        return value

    @field_validator("GITHUB_HOOK_ID")
    @classmethod
    def _hook_id_is_digits(cls, value: str) -> str:
        value = value.strip()
        if value and not _HOOK_ID_RE.fullmatch(value):
            raise ValueError("GITHUB_HOOK_ID must be empty or the hook's numeric id (digits only)")
        return value

    @field_validator("GITHUB_HOOK_SCOPE")
    @classmethod
    def _hook_scope_is_known(cls, value: str) -> str:
        value = value.strip()
        if value and value != "org" and not _HOOK_REPO_SCOPE_RE.fullmatch(value):
            raise ValueError("GITHUB_HOOK_SCOPE must be empty, 'org' or 'repo:<owner>/<name>'")
        return value

    @field_validator("DB_SCHEMA_REPO")
    @classmethod
    def _db_schema_repo_is_owner_name(cls, value: str) -> str:
        value = value.strip()
        if value and not _DB_SCHEMA_REPO_RE.fullmatch(value):
            raise ValueError("DB_SCHEMA_REPO must be empty or '<owner>/<name>'")
        return value

    @field_validator("DB_SCHEMA_BRANCH")
    @classmethod
    def _db_schema_branch_is_plain(cls, value: str) -> str:
        value = value.strip()
        if value and (
            len(value) > 255
            or ".." in value
            or value.startswith("/")
            or value.endswith("/")
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
        ):
            raise ValueError(
                "DB_SCHEMA_BRANCH must be empty or a branch name (at most 255 characters, "
                "no control characters, no '..', no leading or trailing '/')"
            )
        return value

    @field_validator("DB_SCHEMA_PATH")
    @classmethod
    def _db_schema_path_is_relative(cls, value: str) -> str:
        value = value.strip()
        if value and (
            len(value) > 255
            or any(
                seg in {"", ".", ".."} or not _DB_SCHEMA_PATH_SEGMENT_RE.fullmatch(seg)
                for seg in value.split("/")
            )
        ):
            raise ValueError(
                "DB_SCHEMA_PATH must be a relative path of [A-Za-z0-9._-] segments joined by '/' "
                "(no '.' or '..' segment, no leading or trailing '/', at most 255 characters)"
            )
        return value

    @model_validator(mode="after")
    def _db_schema_path_when_on(self) -> Self:
        if self.DB_SCHEMA_REPO and not self.DB_SCHEMA_PATH:
            raise ValueError("DB_SCHEMA_PATH must be set when DB_SCHEMA_REPO is set")
        return self

    @field_validator(
        "TELEGRAM_API_BASE",
        "TELEGRAM_DM_MIN_INTERVAL_SECONDS",
        "TELEGRAM_DM_MAX_AGE",
        "TELEGRAM_SENDS_PER_TICK",
        "TELEGRAM_STEP_DEADLINE_SECONDS",
        "TELEGRAM_TEXT_BUDGET",
        mode="before",
    )
    @classmethod
    def _blank_telegram_key_is_default(cls, value: object) -> object:
        # deploy WR-05: `KEY=` (uncommented from .env.example as written) means "the default", so
        # a blank line in the env file never stops the stack. `TELEGRAM_QUIET_HOURS=` keeps its
        # documented meaning (quiet hours off), and `TELEGRAM_BOT_TOKEN=` means Telegram off.
        if isinstance(value, str) and not value.strip():
            raise PydanticUseDefault()
        return value

    @field_validator("TELEGRAM_DM_MAX_AGE", mode="before")
    @classmethod
    def _max_age_seconds(cls, value: object) -> object:
        # pydantic parses a timedelta string only as ISO 8601 (`PT6H`); the env also takes plain
        # seconds (`21600`, A28).
        if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
            return int(value.strip())
        return value

    @field_validator("TELEGRAM_DM_MAX_AGE")
    @classmethod
    def _max_age_positive(cls, value: timedelta) -> timedelta:
        # Zero or less would silently turn every DM away at fan-out.
        if value <= timedelta(0):
            raise ValueError("TELEGRAM_DM_MAX_AGE must be a positive duration")
        return value

    @field_validator("TELEGRAM_QUIET_HOURS")
    @classmethod
    def _quiet_hours_shape(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return value
        match = _QUIET_HOURS_RE.fullmatch(value)
        if match:
            start, end = int(match.group(1)), int(match.group(2))
            if start <= 23 and end <= 23 and start != end:
                return value
        raise ValueError(
            "TELEGRAM_QUIET_HOURS must look like 22-09 (start and end hours 0-23, different), "
            "or be empty to turn quiet hours off"
        )

    @model_validator(mode="after")
    def _production_guard(self) -> Self:
        # Never include the secret (or its length) in the message.
        if self.ENVIRONMENT == "production" and (
            self.JWT_SECRET == DEV_JWT_SECRET or len(self.JWT_SECRET) < _MIN_PROD_SECRET_LEN
        ):
            raise ValueError(
                "JWT_SECRET must be a random value of at least 32 characters "
                "when ENVIRONMENT=production"
            )
        # Empty is allowed (the receiver then refuses every delivery); a short one is not.
        if (
            self.ENVIRONMENT == "production"
            and self.GITHUB_WEBHOOK_SECRET
            and len(self.GITHUB_WEBHOOK_SECRET) < _MIN_PROD_SECRET_LEN
        ):
            raise ValueError(
                "GITHUB_WEBHOOK_SECRET must be empty or a random value of at least 32 characters "
                "when ENVIRONMENT=production"
            )
        # The console backend logs live sign-in links (A10). A missing RESEND_API_KEY is fine:
        # the backend is then `disabled` and production still starts (D-14).
        if self.ENVIRONMENT == "production" and self.EMAIL_BACKEND == "console":
            raise ValueError(
                "EMAIL_BACKEND=console is refused when ENVIRONMENT=production: "
                "it would log sign-in links"
            )
        # The bot token sits in every Bot API request path, so production may only ever talk to
        # Telegram itself (A27): the base is a test seam, never a box setting. The message names
        # the setting only, never the token or the refused base. A missing TELEGRAM_BOT_TOKEN
        # stays allowed: Telegram is optional and never a dependency (TG-04, D-26).
        if (
            self.ENVIRONMENT == "production"
            and self.TELEGRAM_API_BASE.rstrip("/") != _TELEGRAM_API_BASE
        ):
            raise ValueError(
                "TELEGRAM_API_BASE must be https://api.telegram.org when ENVIRONMENT=production"
            )
        return self

    @model_validator(mode="after")
    def _step_budgets_fit_the_heartbeat(self) -> Self:
        # outbox WR-07: the mail outbox can overrun its deadline by one 10 s send and the
        # Telegram step finishes inside its own; with inbox, cycle, the jobs' start and the 5 s
        # sleep on top, the two budgets must leave room under the 60 s heartbeat.
        if (
            self.OUTBOX_STEP_DEADLINE_SECONDS + self.TELEGRAM_STEP_DEADLINE_SECONDS
            > STEP_BUDGETS_MAX_SECONDS
        ):
            raise ValueError(
                "OUTBOX_STEP_DEADLINE_SECONDS plus TELEGRAM_STEP_DEADLINE_SECONDS must be at most "
                f"{STEP_BUDGETS_MAX_SECONDS:g} (the worker heartbeat goes stale after 60 s)"
            )
        return self

    @model_validator(mode="after")
    def _login_reserve_below_budget(self) -> Self:
        if self.EMAIL_LOGIN_LINK_RESERVE >= self.EMAIL_SEND_DAILY_BUDGET:
            # At or above the budget no confirmation mail would ever go out.
            raise ValueError("EMAIL_LOGIN_LINK_RESERVE must be below EMAIL_SEND_DAILY_BUDGET")
        return self

    @model_validator(mode="after")
    def _team_tz_is_a_zone(self) -> Self:
        # A name the zone rule accepts (R1 IN-03): `Etc/UTC`, `GMT`, `EST` or a host-only file
        # would load but be a zone the picker never lists and `normalise_zone` refuses.
        if self.TEAM_TZ not in ACCEPTED_ZONES:
            raise ValueError(
                "TEAM_TZ must be an IANA zone name the tracker accepts, like Europe/Moscow"
            )
        try:
            ZoneInfo(self.TEAM_TZ)
        except (KeyError, ValueError, OSError):  # ZoneInfoNotFoundError is a KeyError
            raise ValueError("TEAM_TZ must be an IANA time zone name") from None
        return self

    @property
    def daily_due_time(self) -> time:
        """`DAILY_DUE_TIME` as a wall-clock time (in `TEAM_TZ`)."""
        hours, minutes = self.DAILY_DUE_TIME.split(":")
        return time(int(hours), int(minutes))

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL

    @property
    def telegram_enabled(self) -> bool:
        """Telegram is on when a bot token is set (D-26); a missing token is never refused."""
        return bool(self.TELEGRAM_BOT_TOKEN.strip())

    @property
    def email_backend(self) -> Literal["resend", "console", "disabled"]:
        """The mail backend the worker uses (D-14): `EMAIL_BACKEND` when set, else `resend` in
        production with a key, `disabled` in production without one, `console` in development.
        `resend` without a key is `disabled` either way: there is nothing to send with."""
        has_key = bool(self.RESEND_API_KEY.strip())
        backend = self.EMAIL_BACKEND
        if backend is None:
            if self.ENVIRONMENT == "production":
                backend = "resend" if has_key else "disabled"
            else:
                backend = "console"
        if backend == "resend" and not has_key:
            return "disabled"
        return backend


settings = Settings()


def docs_source_dir(value: str | None = None) -> Path:
    """The docs bundle root: `value` (None reads `settings.DOCS_SOURCE_DIR`), or the repo root
    seen from `api/src/core/config.py` when it is empty. Inside the image that fallback would be
    `/`, which is why the Dockerfile sets `DOCS_SOURCE_DIR=/app/repo-docs`."""
    raw = settings.DOCS_SOURCE_DIR if value is None else value
    if not raw:
        return Path(__file__).resolve().parents[3]
    return Path(raw)
