# Stack Research: milestone additions

**Domain:** Lean internal team task tracker. This milestone adds weekly cycles, the Friday report, a team dashboard, GitHub automation, a Telegram bot, CI and security hardening.
**Researched:** 2026-11-06
**Confidence:** HIGH for versions (read from the PyPI, npm and GitHub release APIs today). MEDIUM-HIGH for the recommendations.
**Scope:** only what this milestone **adds or changes**. The existing stack (FastAPI, async SQLAlchemy 2.0, SQLite/FTS5, Alembic, React 19, Vite 7, AntD 6, RTK Query, FSD, `mcp` 2.x) is taken as given and is described in `.planning/codebase/STACK.md`.

## TL;DR: the opinionated answer

| Question | Answer |
|---|---|
| GitHub webhooks | **stdlib `hmac` + narrow Pydantic models of our own.** No SDK for the webhook-only phase. Add **githubkit 0.17.x** only when outbound GitHub API calls or a GitHub App arrive. |
| Telegram bot | **No bot framework.** Write a ~100-line `TelegramClient` on **httpx2** (`sendMessage`, `setWebhook`, `getMe`). Receive updates by **webhook** with `secret_token`; send through a DB outbox drained by the worker. The rejected options are aiogram 3.31 (it caps `pydantic<2.14`) and python-telegram-bot 22.8 (a whole framework for 3 API calls). |
| Scheduled and background jobs | **One `worker` container from the same image** (`python -m src.worker`). It runs a simple asyncio tick loop over two small DB tables: `job_runs`, idempotent by `(job, period_key)`, and `outbox`. **No APScheduler, no host cron, no Redis.** |
| Dates and weeks | **stdlib `datetime` + `zoneinfo`**, plus the **`tzdata` 2026.6** wheel. ISO week via `date.isocalendar()` / `date.fromisocalendar()`. One setting: `TEAM_TZ=Europe/Moscow`. **time-machine 3.6** in tests. |
| Attachment safety | **No library.** Always `Content-Disposition: attachment`, `nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, `Cross-Origin-Resource-Policy: same-origin`. A magic-byte allowlist decides the served `Content-Type`; everything else becomes `application/octet-stream`. A strict CSP on the SPA goes in `ui/nginx.conf`. |
| Refresh-token revocation | **No library.** Add a `users.token_version` integer that is embedded in the refresh JWT and bumped on password change or admin reset. |
| CI | **GitHub Actions, one workflow, three jobs:** `api` (ruff, alembic, pytest), `ui` (lint, vitest, build) and `contract` (OpenAPI drift). Use `actions/checkout@v7`, `actions/setup-python@v7`, `astral-sh/setup-uv@v10`, `actions/setup-node@v7`. Adopt **uv 0.13** with a committed `uv.lock`. |
| OpenAPI → TS | **`@rtk-query/codegen-openapi` 2.2.0**, injecting into the existing `rtkApi`. **Not orval: it has no RTK Query client** (verified in orval's docs; the pattern library's "orval (RTK Query …)" note is wrong). |
| Don't upgrade now | Vite 8, Vitest 5, TypeScript 7, SQLAlchemy 2.1, APScheduler 4 (alpha). |

---

## Recommended Stack

### Core additions (backend)

| Technology | Version | Purpose | Why recommended | Confidence |
|---|---|---|---|---|
| `hmac` / `hashlib` (stdlib) | Python 3.12 | Verify GitHub `X-Hub-Signature-256` (`sha256=` + hex HMAC of the **raw body**) | About 5 lines with `hmac.compare_digest`. A dependency adds no safety. githubkit's `verify()` does exactly this (see its docs). | HIGH |
| Own Pydantic models (`schemas/github_webhook.py`) | Pydantic (existing) | Parse only the fields we use from `push`, `create`, `delete`, `pull_request`, `pull_request_review`, `check_suite` / `check_run` / `workflow_run` | `model_config = ConfigDict(extra="ignore")` means GitHub payload churn never breaks us. Typed and testable with recorded fixture payloads. No 0.x SDK to track. | HIGH |
| **httpx2** | **2.16.0** (2026) | Async outbound HTTP to the Telegram Bot API (and to GitHub later) | It is **already in the dependency tree**: `mcp` 2.3.0 requires `httpx2>=2.10.0`. It is Pydantic's maintained continuation of HTTPX, which has had no release since 0.28.1 (Dec 2024). Import name `httpx2`, `AsyncClient` API. Declare it explicitly in `pyproject.toml`. | MEDIUM (new package; check API parity with httpx at adoption) |
| **`tzdata`** | **2026.6** | IANA tz database for `zoneinfo.ZoneInfo("Europe/Moscow")` inside the container | `python:3.12-slim` images on newer Debian releases don't reliably ship `/usr/share/zoneinfo`. The wheel is the documented `zoneinfo` fallback, costs nothing, and is deterministic in CI. | HIGH |
| `zoneinfo` + `datetime` (stdlib) | Python 3.12 | Cycle week math, "this Friday 16:00 MSK", stale-age calculations | ISO weeks are built in (`isocalendar()`, `fromisocalendar(y, w, 1)`). Moscow has been UTC+3 with no DST since 2014, so the edge cases are small. A date library would add API surface and nothing else. | HIGH |
| Worker entrypoint `src/worker.py` (own code) | — | Scheduled jobs (Friday draft, stale scan, cycle reminders) and the outbox drain (Telegram sends, later GitHub API calls) | Follows the pattern library's §6.1 rules: "one worker from the same image" and "never run the worker inside the FastAPI lifespan". Jobs are idempotent through a `UNIQUE(job, period_key)` row, e.g. `friday_report:2026-W45`. That gives restart and catch-up safety for free, which is what APScheduler's job store would otherwise be needed for. | HIGH |

### Core additions (frontend)

| Technology | Version | Purpose | Why recommended | Confidence |
|---|---|---|---|---|
| **`@rtk-query/codegen-openapi`** | **2.2.0** (Dec 2025; maintained in the redux-toolkit monorepo) | Generate typed RTK Query endpoints and hooks from FastAPI's `openapi.json` into `ui/src/shared/api/generated/` | It is the only mainstream generator that targets **RTK Query** natively. It uses `injectEndpoints` on the existing `rtkApi` (`apiFile` + `apiImport`), so the refresh interceptor and cache stay as they are. `outputFiles` + `filterEndpoints` can split the output per FSD entity, and `tag: true` derives tags from the FastAPI router `tags`. It brings its own `typescript ^5.8` (a regular dependency, not a peer). | HIGH |
| `dayjs` (make it explicit) | 1.11.20 is installed through antd; latest is 1.11.23 | Format the cycle range ("Mon 3 – Fri 7 Nov") and relative "last activity" in the UI | It is already in the bundle (an antd 6 dependency). Use the `isoWeek`, `utc` and `timezone` plugins. **Week math stays on the server**; the UI only formats. | HIGH |

### Supporting libraries

| Library | Version | Purpose | When to use | Confidence |
|---|---|---|---|---|
| **githubkit** | 0.17.1 (released 2026-11-06; still 0.x) | Fully typed GitHub REST/GraphQL client with **GitHub App auth** (JWT → installation token) | **Defer.** Add it when (a) we call the GitHub API (backfill PR/CI state, post a link comment on a PR) or (b) we move to a GitHub App. Its webhook helpers (`verify`, `parse`) work too, but our own narrow models are enough for v1. It depends on `httpx<1` (not httpx2) plus `hishel`. | MEDIUM |
| **time-machine** | 3.6.0 | Freeze or travel time in tests (Friday window, week rollover, "stale for 3 days") | Always, in dev deps. It is faster than freezegun and patches at the C level, so it works with async code. freezegun's last release was 1.5.5 (Aug 2025). | HIGH |
| uv | 0.13.7 | Lockfile (`uv.lock`) + `uv sync --locked` in CI and the Dockerfile | Now. `api/` has no lockfile (floors only), and the pattern library §1/§12.14 calls that an anti-pattern. CI is the moment to fix it. | MEDIUM (a process change, not a code change) |
| puremagic | 2.2.0 | Pure-Python file-type sniffing | **Optional.** A hand-written magic-byte check for PNG, JPEG, GIF, WebP and PDF is about 15 lines and is enough. Use puremagic only if the inline allowlist grows. Don't use `python-magic`: it needs libmagic in the image and its last release was in 2022. | MEDIUM |

### Development tools / CI

| Tool | Version | Purpose | Notes |
|---|---|---|---|
| `actions/checkout` | v7 (v7.0.1) | Checkout | `permissions: contents: read` at the workflow level |
| `astral-sh/setup-uv` | v10 (v10.3.3) | Python + uv + cache | `enable-cache: true`, `cache-dependency-glob: api/uv.lock`. It installs Python 3.12 itself, so `setup-python` is optional. |
| `actions/setup-python` | v7 (v7.1.0) | Fallback if not on uv | `cache: pip`, `cache-dependency-path: api/pyproject.toml` |
| `actions/setup-node` | v7 (v7.1.0) | Node 22 + npm cache | `node-version: 22`, `cache: npm`, `cache-dependency-path: ui/package-lock.json` |
| `dorny/paths-filter` | v4 | Skip jobs by path | **Don't add it yet.** The repo is small and both suites take a few minutes; path filters cause "required check never ran" confusion. |
| ruff | 0.17.4 | Lint + format check | `ruff check` + `ruff format --check` in CI |
| pytest / pytest-asyncio | 9.2.0 / 1.4.1 | Backend tests | Bump the dev floors from 8.3 / 0.24 to these. **Never pipe pytest output** (pattern library §7.1). |
| `gh webhook forward` (gh extension `cli/gh-webhook`) | current | Forward real repo webhooks to `localhost:8100` during dev | Needs the `admin:repo_hook` / `admin:org_hook` scope (`gh auth refresh -s admin:org_hook`). smee.io is the fallback. |
| Dependabot | — | `pip` / `uv`, `npm` and **`github-actions`** ecosystems, grouped monthly | It keeps the v7/v10 action tags and the new floors current with no effort. |

---

## Detailed decisions

### 1. GitHub webhook handling

**Recommendation:** a FastAPI route `POST /api/v1/webhooks/github` that:
1. reads `await request.body()` (raw bytes, **before** any JSON parsing)
2. verifies `X-Hub-Signature-256` with `hmac.compare_digest`
3. inserts a `github_deliveries` row keyed by `X-GitHub-Delivery` (UNIQUE → idempotent on redelivery)
4. returns `202` immediately
5. processes the delivery: either inline in the same request after the insert (cheap at 9 users), or by marking it for the worker.

All ticket mutations go through `ticket_service` / `log_event` with a `github` actor, as the PROJECT.md constraint requires.

- **Why not githubkit now:** the webhook phase needs **zero outbound calls**. Branch, PR, review and CI state all arrive as events (`create`, `push`, `pull_request`, `pull_request_review`, `check_suite`, `workflow_run`). An SDK that releases every few days (0.17.1 came out today) is churn with no payoff yet. It becomes the right tool once the plan grows into GitHub App auth: githubkit handles the App JWT and installation-token dance, which is tedious to hand-roll.
- **Org webhook vs repo webhook:** an org webhook (needs `admin:org_hook`) covers future product repos automatically. Free-plan orgs support it. Use one shared secret, `GITHUB_WEBHOOK_SECRET`, in `/etc/ulbi-tracker/ulbi-tracker.env`.
- **GitHub App later:** only worth it if we need to *write* to GitHub (checks, comments) or want per-repo install UX. Not needed for the "move tickets automatically" core.
- **Key extraction:** a compiled regex `\bUL-(\d+)\b` (case-insensitive) over branch name, PR title/body and commit messages. No library.
- Confidence: HIGH. The GitHub signature scheme is stable, and githubkit's docs confirm the same HMAC-SHA256 raw-body approach.

### 2. Telegram bot

**Recommendation: no framework, webhook in, outbox out.**

| Concern | Decision | Why |
|---|---|---|
| Library | Own `core/telegram.py` on **httpx2**: `send_message(chat_id, html)`, `set_webhook(url, secret_token)`, `get_me()` | We need about 3 Bot API methods plus a `/start <link-code>` handler for account linking. The bot has no conversations and no FSM. |
| Why not aiogram 3.31.0 | Its **released** metadata pins `pydantic>=2.4.1,<2.14` and `aiohttp<3.15`. Pydantic 2.14.0 shipped 2026-10-08 (2.14.3 is current), and the pattern library targets 2.14.x. Adding aiogram silently holds pydantic back to 2.13.x for the whole app (FastAPI and MCP included). It also adds a second HTTP stack (aiohttp). The aiogram dev branch already relaxes the pin to `<2.15`, but this lockstep pinning will recur with every pydantic minor. | Verified against the PyPI metadata and the aiogram `dev-3.x` pyproject |
| Why not python-telegram-bot 22.8 | It is the cleaner dependency choice (httpx `<0.29` only, no pydantic pin) and the fallback **if** the bot ever grows interactive flows (inline keyboards, conversations). Today it is an `Application` framework with its own lifecycle and update queue, wrapped around 3 HTTP calls. | PyPI metadata |
| Inbound updates | **Webhook**: `POST /api/v1/webhooks/telegram`, registered with `setWebhook(url, secret_token=<random 32+ chars>, allowed_updates=["message","my_chat_member"])`. Verify the `X-Telegram-Bot-Api-Secret-Token` header with `compare_digest`. | It needs no long-running poll loop, works through the existing Caddy → nginx → api path (Telegram allows port 443), and the droplet is in the EU, so `api.telegram.org` is reachable. |
| Why not long polling | `getUpdates` needs an always-on loop, which would live in the worker. It is only better if the public host can't receive webhooks (e.g. Cloudflare challenges the bot). Keep it as a documented fallback: same client, `delete_webhook()` + `get_updates(timeout=50)` in the worker. | — |
| Outbound | Notifications and the Friday post are written to an **`outbox` row in the same transaction** as the triggering event (from `log_event` fan-out). The worker drains the outbox with retries and backoff. | Telegram failures (429, blocked bot, network) never fail a ticket mutation. The bell stays the guaranteed channel (PROJECT.md). This is pattern library §6.2. |
| Formatting | `parse_mode=HTML` + `html.escape()` | MarkdownV2 escaping is error-prone. Split messages at **4096 chars**, because the Friday team report will exceed that. |
| Russia | ~95% of members can't reach Telegram without a VPN. The **server** side is unaffected (EU droplet). Never make linking Telegram a required onboarding step. | PROJECT.md constraint |

Confidence: HIGH on the architecture and on the aiogram pin (verified). MEDIUM on httpx2 as the client: it is new, but already a transitive dependency. If its API differs from httpx in practice, use httpx 0.28.1, which is already a dev dependency; promote it to main.

### 3. Background and scheduled jobs on SQLite

**Recommendation:** a `worker` service in `deploy/compose.yml`. It uses the same image, `command: ["python", "-m", "src.worker"]`, the same `/data` bind mount and **no migrations**. It runs one asyncio loop that ticks every 30 s:

```
every tick:
  drain outbox (telegram, later github), N rows, short transactions
  for job in SCHEDULE (defined in code, not config):
      key = job.period_key(now_in_TEAM_TZ)   # e.g. "2026-W45" or "2026-11-06T14"
      if job.is_due(now) and INSERT job_runs(job, key) succeeds (UNIQUE):
          run job; record finished_at / error
```

Jobs for this milestone:
- `friday_report_draft`: Friday 15:00 MSK, once per ISO week. It generates drafts and pings people to review.
- `friday_report_post`: posts to the team chat once the lead submits, or at a fixed time. This is a product decision.
- `stale_scan`: hourly, "no movement for N days" and "PR waiting for review".
- `cycle_reminder`: Monday morning, if no active cycle exists.

| Option | Verdict | Reason |
|---|---|---|
| **DB tables + tick loop (recommended)** | ✅ | About 80 lines. Runs are idempotent and survive restarts: a missed Friday run catches up on the next tick because `is_due` is "at or after the time and not yet run this period". It is backed up with the DB, and tests call `run_tick(now=...)` with time-machine. |
| APScheduler 3.11.3 | ❌ | Works, but its persistent `SQLAlchemyJobStore` is **sync**, and the misfire/coalesce semantics duplicate the 10 lines above. In-process schedulers also run once per process if they ever end up in the API. |
| APScheduler 4.0 | ❌ | Still **4.0.0a6 (alpha, Apr 2025)**, with no stable release after 18 months. |
| Host cron + `docker compose exec api python -m src.cli friday-report` | ⚠️ fallback only | It breaks the box contract ("no host-wide changes"), runs in host TZ, and is invisible to the app and its tests. The existing backup cron is infrastructure, which is a different concern. |
| Procrastinate / `SKIP LOCKED` queue | ❌ | PostgreSQL-only. The project stays on SQLite (PROJECT.md constraint). |
| Redis + arq / Celery / RQ | ❌ | A new service for 9 users. The pattern library §6.1 ladder says no. |
| FastAPI `BackgroundTasks` | ✅ for fire-and-forget only | Fine for "process this GitHub delivery after responding". Not for schedules. |

**SQLite with two processes (API + worker):** WAL is already on (`core/db.py`). Add `PRAGMA busy_timeout=5000` explicitly in the same connect hook. Keep worker transactions short: claim, commit, work, commit. A read-then-write deferred transaction can hit `SQLITE_BUSY_SNAPSHOT`, which busy_timeout does **not** retry. For claim steps, write first (`INSERT … ON CONFLICT DO NOTHING` / `UPDATE … RETURNING`) or retry once on `OperationalError: database is locked`. Confidence: HIGH (SQLite WAL semantics).

### 4. Dates, ISO weeks, Europe/Moscow

- **Server owns all calendar logic.** The setting `TEAM_TZ: str = "Europe/Moscow"` is validated at boot by constructing `ZoneInfo`.
- Cycle = `start_date` (Monday, `DATE`) + `end_date` (Friday, `DATE`) + `iso_year`/`iso_week`, with a `UNIQUE` constraint, so "2026-W45" is the human key. Compute it with `date.fromisocalendar(y, w, 1)` and `+ timedelta(days=4)`.
- "This week's activity" for the report is `[Mon 00:00 MSK, Fri 23:59:59 MSK]` converted to **UTC** for the query. Decide explicitly whether weekend activity rolls into the previous week or the next; the recommendation is the previous week.
- **SQLite caveat:** `DateTime(timezone=True)` does **not** preserve tz in SQLite. Values come back naive. Store UTC everywhere and attach `UTC` on read (a `TypeDecorator`, or a normalizer in the model mixin). Otherwise you get "naive vs aware" comparisons in stale detection.
- **Don't add** pendulum 3.3, whenever 0.11 or python-dateutil 4.0 (released 2026-11-01, a fresh major). stdlib covers ISO weeks, IANA zones and arithmetic for a fixed Mon–Fri cadence.
- Confidence: HIGH.

### 5. Safe attachment serving and CSP

The current code is `FileResponse(path, media_type=a.mime_type, filename=a.filename)`, and `mime_type` is **client-supplied** (`upload.content_type`). A `text/html` or `image/svg+xml` upload is therefore served with that type. No library is needed. Change the serving code to:

```python
SAFE_INLINE = {"image/png", "image/jpeg", "image/gif", "image/webp"}   # decided by magic bytes at upload
media_type = a.mime_type if a.mime_type in SAFE_INLINE else "application/octet-stream"
return FileResponse(
    path, media_type=media_type, filename=a.filename,           # Starlette emits RFC 6266 filename*=UTF-8''…
    content_disposition_type="attachment",                       # explicit; never "inline" for user uploads
    headers={
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Cache-Control": "private, no-store",
    },
)
```

- Set `mime_type` **at upload** from magic bytes, not from the client header.
- **UI pitfall:** the UI renders attachments from `blob:` object URLs, and **blob URLs inherit the app's origin.** If the UI builds a Blob with the server type and opens it in a new tab, an HTML or SVG file would run script on `ulbi.soadap.com`. Construct the Blob with the served (sanitised) type, and only open images inline. Everything else downloads.
- **SPA CSP** in `ui/nginx.conf`, repeated in every `location`, as the file's existing comment warns:
  `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; font-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'`.
  `'unsafe-inline'` for styles is needed because **AntD 6 CSS-in-JS injects `<style>` tags**. A nonce (`ConfigProvider csp={{ nonce }}`) would require nginx `sub_filter` per response, which is not worth it for a static SPA. Ship it first as `Content-Security-Policy-Report-Only`, click through every page, then enforce.
- Confidence: HIGH for the headers and Starlette behaviour. MEDIUM for the exact CSP source list until it has been tested against the built bundle.

### 6. Refresh-token revocation and invites (no new deps)

- Add `users.token_version INT NOT NULL DEFAULT 0` and put it in the refresh JWT as a `tv` claim. `/auth/refresh` rejects the token if `tv != user.token_version`. Bump the version on password change, admin reset and deactivation. This is the minimal stateless fix. The full `refresh_tokens` table with rotation and reuse detection (pattern library §5.1) is the upgrade path if "log out one device" is ever needed.
- Invites and temporary passwords: `secrets.token_urlsafe(32)` stored as a sha256 hash, with `expires_at` and `used_at`, plus `users.must_change_password`. Argon2 already exists.
- Confidence: HIGH.

### 7. GitHub Actions for the Python + Node monorepo

One workflow, `.github/workflows/ci.yml`, triggered on `pull_request` and `push: main`, with `concurrency: { group: ci-${{ github.ref }}, cancel-in-progress: true }` and `permissions: contents: read`.

| Job | Steps |
|---|---|
| `api` (`working-directory: api`) | setup-uv@v10 (Python 3.12) → `uv sync --locked --extra dev` → `ruff check` → `ruff format --check` → **`alembic upgrade head` on an empty SQLite file** → `alembic check` (models == migrations) → assert a single head → `pytest` |
| `ui` (`working-directory: ui`) | setup-node@v7 (22, npm cache) → `npm ci` → `npm run lint` (**there is no ESLint config yet**: add a flat `eslint.config.js` or remove the script, or this step fails) → `npm test` → `npm run build` (includes `tsc -b`) |
| `contract` (needs `api` setup) | Export the spec with `uv run python -c "import json; from src.main import app; print(json.dumps(app.openapi(), indent=2, sort_keys=True))" > ui/openapi.json` → `npx @rtk-query/codegen-openapi openapi-config.ts` → `git diff --exit-code ui/openapi.json ui/src/shared/api/generated/` |

- **Free-plan reality:** private repos on GitHub Free get no branch protection or required checks (PROJECT.md). CI is **advisory**, so the deploy script should refuse to deploy a commit whose CI run isn't green (`gh run list --commit <sha> --json conclusion`). Free orgs get 2,000 Actions minutes/month on private repos; this workflow takes about 3–5 min per run.
- Don't build or push images to GHCR in this milestone. Deploys stay `deploy/scripts/deploy.sh` (a PROJECT.md constraint). The pattern library's GHCR pipeline is a later step.
- Confidence: HIGH (action versions verified today).

### 8. OpenAPI → TypeScript for RTK Query

| Option | Verdict |
|---|---|
| **`@rtk-query/codegen-openapi` 2.2.0** | ✅ It generates `rtkApi.injectEndpoints({...})` with typed args, results and hooks, which matches the existing `entities/*/api/*Api.ts` pattern. Config: `schemaFile: './openapi.json'`, `apiFile: './src/shared/api/rtkApi.ts'`, `apiImport: 'rtkApi'`, `outputFiles` per area (`generated/cycleApi.ts`, `generated/reportApi.ts`, …), `hooks: true`, `tag: true`. Entities then wrap with `enhanceEndpoints({ endpoints: { … providesTags … } })` and re-export through their `index.ts`, so FSD public APIs stay intact. |
| orval 8.46 | ❌ for this repo. Its client list is axios, fetch, react-query, swr, vue/svelte/solid/angular-query, zod, hono, mcp and effect. **There is no RTK Query client.** Choosing it means abandoning RTK Query or hand-wrapping fetchers. |
| openapi-typescript 7.13 (types only) | ⚠️ The acceptable minimum if codegen'd endpoints feel too invasive. It generates `components['schemas']['TicketOut']` and you keep hand-writing endpoints. It removes type drift but not boilerplate. |
| @hey-api/openapi-ts 0.99 | ❌ Still 0.x with frequent breaking changes, and no RTK Query output. |

**Backend prerequisites:**
- `FastAPI(generate_unique_id_function=lambda r: r.name)` so the hooks read `useListCyclesQuery`, not `useListCyclesApiV1CyclesGet...`
- `response_model` on every route
- separate `XIn` / `XOut` / `XPatch` schemas
- router `tags`

Migrate the old hand-written endpoints opportunistically. Use codegen for **all new** milestone endpoints: cycles, reports, team dashboard, spec progress, GitHub links. Confidence: HIGH (verified in RTK and orval docs via Context7).

---

## Installation

```bash
# api/ — runtime
uv add "httpx2>=2.16,<3" "tzdata>=2026.6"
# api/ — dev
uv add --dev "time-machine>=3.6" "pytest>=9.2" "pytest-asyncio>=1.4" "ruff>=0.17"
uv lock          # commit api/uv.lock; Dockerfile: uv sync --locked --no-dev

# later, only when outbound GitHub API / GitHub App lands:
# uv add "githubkit>=0.17,<0.18"     # pin the minor: 0.x

# ui/
npm install dayjs@^1.11.20
npm install -D @rtk-query/codegen-openapi@2.2.0
# package.json script:  "codegen": "rtk-query-codegen-openapi openapi-config.ts"
```

## Alternatives Considered

| Recommended | Alternative | When to use the alternative |
|---|---|---|
| Raw Bot API client on httpx2 | python-telegram-bot 22.8 | The bot grows real interactive flows (inline-keyboard ticket actions, multi-step conversations, callback routing). |
| Raw Bot API client | aiogram 3.32+ | Only once a release relaxes the pydantic pin **and** you want routers/FSM. Recheck the pin on every pydantic bump. |
| Telegram webhook | Long polling in the worker | Cloudflare WAF or Bot Fight Mode blocks Telegram's POSTs, or the host changes to something not publicly reachable. |
| stdlib HMAC + own models | githubkit 0.17 | Outbound GitHub API calls, GitHub App installation tokens, or many event types. |
| Org webhook | GitHub App | You need per-repo install, fine-grained permissions, or to *write* checks or comments to GitHub. |
| DB tick-loop worker | APScheduler 3.11 | Never needed for this cadence. If one day dozens of cron-like schedules accumulate, APScheduler 3 in the worker (not the API) with a memory job store + the `job_runs` idempotency table. |
| `@rtk-query/codegen-openapi` | openapi-typescript (types only) | The team rejects generated endpoints. Types-only still kills drift. |
| uv + `uv.lock` | pip-tools `--generate-hashes` | You want `--require-hashes` installs exactly like Affini. |

## What NOT to Use

| Avoid | Why | Use instead |
|---|---|---|
| **aiogram 3.31** (current release) | It pins `pydantic<2.14`, which holds back pydantic for the whole app, and adds aiohttp. A framework for 3 API calls. | A ~100-line httpx2 client |
| **APScheduler 4.0.0a6** | Alpha for 18+ months, APIs still moving | DB tick loop in the worker |
| APScheduler (any version) **inside the FastAPI lifespan** | Pattern library §6.1 / Affini ADR 0009: it duplicates per process, dies with the request server, and can't be tested in isolation | The `worker` container |
| Redis, Celery, arq, RQ, RabbitMQ | A new always-on service for 9 users. SQLite is the queue. | `outbox` + `job_runs` tables |
| Host cron for app schedules | Violates the box contract, runs in host TZ, is invisible to the app | The worker schedule defined in code |
| **orval** for this UI | No RTK Query client; it would fork the data layer | `@rtk-query/codegen-openapi` |
| pendulum / whenever / python-dateutil 4.0 | Unneeded for ISO weeks + one IANA zone. dateutil 4.0 is a 5-day-old major. | stdlib `zoneinfo` + `tzdata` |
| freezegun | Slower, last released Aug 2025, weaker with C-level time | time-machine 3.6 |
| python-magic | Needs libmagic in the slim image, last released 2022 | Magic-byte allowlist (puremagic only if needed) |
| `secure` / helmet-style header middleware | Headers belong in two places we already own: nginx (SPA) and the attachment response | Explicit headers |
| An LLM SDK on the server to "write" the Friday report | Adds a provider dependency (most are closed to RU users), cost and nondeterminism. The team's AI clients already do the summarising via MCP. | The server returns **structured facts + a deterministic Russian template draft**; MCP clients rewrite it if they want |
| Email/SMTP for invites | Out of scope (PROJECT.md) | Invite link / temporary password shown once to the lead |
| `respx` for mocking HTTP | It patches `httpx`, not `httpx2`, which ties tests to transport internals | A `FakeTelegramClient` behind a Protocol (the same idea as the pattern library's `FakeEmailService`) |
| `dorny/paths-filter`, matrix builds, GHCR image pipeline | Process weight beyond the single-maintainer budget for now | One simple 3-job workflow |

## Stack Patterns by Variant

**If Cloudflare challenges webhook POSTs** (GitHub or Telegram get 403/HTML responses in delivery logs):
- Add a Cloudflare WAF **skip** rule for `/api/v1/webhooks/*`, or switch Telegram to long polling in the worker.
- Either way, the signature and secret-token checks remain the real authentication.

**If a GitHub App is adopted later:**
- Add `githubkit` (minor-pinned), use `AppAuthStrategy` → installation tokens, and keep our own webhook verification and models. That swap is invisible to `ticket_service`.

**If the team needs "log out one device":**
- Replace `token_version` with a `refresh_tokens` table (sha256 hash, `revoked_at`, rotation + reuse detection), per pattern library §5.1.

## Version Compatibility

| Package | Compatible with | Notes |
|---|---|---|
| `mcp` 2.3.0 | `pydantic>=2.12`, **`httpx2>=2.10`**, starlette, uvicorn>=0.31.1 | httpx2 is already installed; declaring it costs nothing |
| aiogram 3.31.0 | **`pydantic<2.14`**, `aiohttp<3.15` | Conflicts with the pattern library's pydantic 2.14 target. Avoid. |
| python-telegram-bot 22.8 | `httpx>=0.27,<0.29` | Clean, if ever needed |
| githubkit 0.17.1 | `httpx<1`, `pydantic>=1.9.1,<3`, `hishel>=1.4`, `githubkit-schemas` | Pin `<0.18` when added |
| `@rtk-query/codegen-openapi` 2.2.0 | Bundles `typescript ^5.8`, `oazapfts ^6.3`, `prettier ^3` | Works with the repo's TS ~5.9.3 and RTK 2.11 (2.14 is latest) |
| SQLAlchemy `<2.1` cap | — | Keep it. 2.1.8 is out, but the cap and the explicit `greenlet` are deliberate (see the pyproject comment). Upgrading is not in this milestone's scope. |
| Vite 7 / Vitest 4 / TS 5.9 | — | **Don't upgrade** to Vite 8.3 / Vitest 5.1 / TS 7.0 during this milestone: each is a major with toolchain changes (TS 7 is the native compiler), and CI is being introduced at the same time. Do it in its own phase later. |
| Python 3.12 (Docker) | All of the above | The pattern library prefers 3.13. Optional, not needed for any library here. |
| Node 22 | setup-node@v7, codegen | orval would need Node ≥22.18 (moot) |

## Sources

- PyPI JSON API, queried 2026-11-06: githubkit 0.17.1, aiogram 3.31.0 (requires_dist: `pydantic<2.14`), python-telegram-bot 22.8, APScheduler 3.11.3 / 4.0.0a6 (2025-04-27), mcp 2.3.0 (requires `httpx2`), httpx 0.28.1 (2024-12-06), httpx2 2.16.0, pydantic 2.14.3 (2.14.0 on 2026-10-08), tzdata 2026.6, time-machine 3.6.0, freezegun 1.5.5, uv 0.13.7, ruff 0.17.4, pytest 9.2.0, pytest-asyncio 1.4.1, SQLAlchemy 2.1.8, puremagic 2.2.0, python-magic 0.4.27. Confidence HIGH (authoritative registry).
- npm registry, queried 2026-11-06: @rtk-query/codegen-openapi 2.2.0 (deps incl. `typescript ^5.8.2`), orval 8.46.0, openapi-typescript 7.13.0, @hey-api/openapi-ts 0.99.0, vite 8.3.6, vitest 5.1.0, typescript 7.0.2, @reduxjs/toolkit 2.14.0, antd 6.7.0 (dep `dayjs ^1.11.11`), dayjs 1.11.23. Confidence HIGH.
- GitHub Releases API: actions/checkout v7.0.1, actions/setup-python v7.1.0, actions/setup-node v7.1.0, astral-sh/setup-uv v10.3.3, dorny/paths-filter v4.0.3, aiogram v3.31.0. The aiogram `dev-3.x` pyproject shows `pydantic>=2.7.0,<2.15`. Confidence HIGH.
- Context7 `/yanyongyu/githubkit`: webhook `verify(secret, raw_body, X-Hub-Signature-256)`, constant-time; `parse(event_name, body)`. MEDIUM (classifier), consistent with GitHub's own docs.
- Context7 `/websites/aiogram_dev_en`: `setWebhook` `secret_token` → `X-Telegram-Bot-Api-Secret-Token`; `Dispatcher.feed_update` for custom frameworks. MEDIUM.
- Context7 `/reduxjs/redux-toolkit`: codegen `apiFile` / `apiImport` / `outputFiles` / `filterEndpoints` / `hooks`. MEDIUM, verified against the npm metadata.
- Context7 `/orval-labs/orval`: output `client` options list (no RTK Query). MEDIUM, verified in two orval doc pages.
- github.com/pydantic/httpx2 README (WebFetch): Pydantic stewardship, `import httpx2`, `AsyncClient`. LOW-MEDIUM; corroborated by mcp 2.3.0 depending on it.
- Repo inspection: `api/src/api/v1/attachments.py` (client-supplied `mime_type` served as-is), `api/src/core/db.py` (WAL on, no explicit busy_timeout), `ui/nginx.conf` (nosniff/XFO present, no CSP), `ui/package.json` (`lint` script, no ESLint config), `deploy/compose.yml` (no worker service yet).

---
*Stack research for: lean internal team tracker, milestone (cycles, Friday report, GitHub, Telegram, CI, hardening)*
*Researched: 2026-11-06*
