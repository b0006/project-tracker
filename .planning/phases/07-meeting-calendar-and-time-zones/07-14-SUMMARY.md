---
phase: 07-meeting-calendar-and-time-zones
plan: 14
subsystem: api
tags: [ics, calendar-feed, secret-in-url, slowapi, nginx, uvicorn, rate-limit, tdd, tracer]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-05 core/ics (IcsEvent, event_uid, plain_text, render_calendar) and core/recurrence.expand; 07-06 meeting_service.rule_of / exception_rules; 07-07 meeting_changes kinds (create, edit, cancel, skip, move, restore)"
provides:
  - "calendar_feeds table in 0020 (_feeds_up/_feeds_down), model CalendarFeed"
  - "calendar_feed_service: TOKEN_PREFIX, TOKEN_RE, TOUCH_INTERVAL, WINDOW_BACK, WINDOW_AHEAD, FeedStatus, FeedData, create_feed, feed_urls, feed_status, revoke_feed, revoke_for_user, load_feed, render_feed"
  - "POST/GET/DELETE /calendar/feed (tag meetings: useCreateCalendarFeedMutation, useGetCalendarFeedQuery, useDeleteCalendarFeedMutation); public hidden GET/HEAD /calendar/{token}.ics (calendar_feed_ics)"
  - "Settings CALENDAR_FEED_RATE_LIMIT (60/hour per IP), CALENDAR_FEED_TOKEN_RATE_LIMIT (30/hour per token)"
  - "Log hygiene: _DropTokenPaths drops /api/v1/calendar/; nginx location ^~ /api/v1/calendar/ with access_log off; limiter key calfeed:<16 hex of sha256>"
affects: [07-15, 07-19, 07-20, calendar-feed, settings-meetings-card, runbook]

actuals:
  tokens: 16700
  tasks: 3
  commits: 4
plan_head_before: d7d5a27842d412521a8b9c24d0603963b1f5bbac
plan_head_after: 28c21d3d40e013ec9ab4eb10728ac8c6014ead12

tech-stack:
  added: []
  patterns:
    - "A public route with a secret in its path uses slowapi shared_limit with a fixed scope: the default key_style 'url' would put the raw path (the token) into the storage keys and the 'exceeded at endpoint' warning"
    - "Rate-limit tests hold one time_machine travel for their whole body: slowapi's in-memory storage expires counters from a timer thread that sees the real clock between per-request travels"
    - "Load into frozen plain data, commit, then render (Pitfall 9), proven with a session spy (in_transaction() is False inside render)"

key-files:
  created:
    - api/src/services/calendar_feed_service.py
    - api/src/api/v1/calendar_feed.py
    - api/src/tests/test_calendar_feed.py
  modified:
    - api/alembic/versions/0020_calendar.py
    - api/src/models/meeting.py
    - api/src/models/__init__.py
    - api/src/core/config.py
    - api/src/schemas/meeting.py
    - api/src/api/v1/__init__.py
    - api/src/main.py
    - ui/nginx.conf
    - api/src/tests/conftest.py
    - api/src/tests/test_forced_change.py
    - api/src/tests/test_migrations.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "The feed limits are slowapi shared_limits with fixed scopes (calendar-feed, calendar-feed-token), not plain limiter.limit: with the app's default key_style 'url' a plain limit is scoped by the request path, so the raw token would sit in the limiter storage and in slowapi's limit warning, and the per-IP limit would never add up across tokens"
  - "A cancelled series keeps the occurrences that started before the cancel as CONFIRMED; only those starting at or after cancelled_at (and every skip) are STATUS:CANCELLED with 'Cancelled: <title>'. Calls that already took place are not shown as cancelled in subscribers' calendars"
  - "load_feed also refuses an owner with must_change_password (the same empty 404), so a lead reset closes the feed even before 07-15 adds the explicit revocation"
  - "A regenerate updates the user's row in place (new hash, created_at, last_fetched_at NULL) in the same flush: one row, old hash gone atomically"
  - "The token is checked as ulcal_ plus exactly 43 URL-safe characters before any lookup; DELETE /calendar/feed is 204 whether or not a feed existed"
  - "The feed's D-09 sweep case in test_meetings_visibility.py stays with 07-15, as the plan's sizing note says"

patterns-established:
  - "Secret-in-path routes: shared_limit with a fixed scope plus a hashed key_func, _DropTokenPaths entry, nginx access_log off location"

requirements-completed: [CAL-06]

coverage:
  - id: D1
    description: "A signed-in user creates a feed URL once and an anonymous GET of it answers the user's meetings as text/calendar, private, no-store, one VEVENT per occurrence in the window; only sha256 is stored"
    requirement: CAL-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_calendar_feed.py#test_tracer_user_creates_link_and_calendar_app_fetches_meetings"
        status: pass
    human_judgment: false
  - id: D2
    description: "Every failing token is the same bare 404; HEAD answers headers without a body; 30/hour per token, 60/hour per address, 429 rate_limited; the token is in no limiter key or log record; uvicorn and nginx do not log the path"
    requirement: CAL-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_calendar_feed.py (Task 2 block, 10 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "The calendar holds only the owner's meetings, window edges, cancellations, stable UIDs with SEQUENCE/DTSTAMP, plain description plus link, no account data, hourly touch, regenerate and revoke, render after commit"
    requirement: CAL-06
    verification:
      - kind: integration
        ref: "api/src/tests/test_calendar_feed.py (Task 3 block, 9 tests)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Subscribing from real Google, Apple and Outlook accounts shows the meetings and their cancellations"
    verification: []
    human_judgment: true
    rationale: "Needs the deployed feed and real calendar accounts (D-28, A11, A16); a post-deploy UAT item in 07-20"

duration: 25min
completed: 2026-11-10
---

# Phase 7 Plan 14: Tokenized ICS calendar feed Summary

**Each teammate gets one secret `ulcal_` URL that Google, Apple or Outlook can subscribe to. The tracker stores only the token's sha256, and the calendar holds exactly the meetings that person attends (30 days back to 180 days ahead, UTC `Z` times, stable UIDs, cancellations marked). Every bad token gets the same empty 404, the feed is rate-limited per address and per hashed token, and the token appears in no uvicorn, nginx or slowapi log.**

## Performance

- **Duration:** about 25 min
- **Started:** 2026-11-10T02:14:39Z
- **Completed:** 2026-11-10T02:40Z
- **Tasks:** 3
- **Files:** 3 created, 13 modified

## Accomplishments

- **Schema:** `calendar_feeds(user_id PK FK users CASCADE, token_sha256 VARCHAR(64) UNIQUE uq_calendar_feeds_token_sha256, created_at, last_fetched_at NULL)`. It is created in `0020` before the notifications rebuild and dropped right after the rebuild is undone. The migration test checks both UNIQUE constraints and that the table appears and disappears.
- **Service:** `create_feed` makes `ulcal_` + `token_urlsafe(32)` and stores `hash_secret(raw)`. A regenerate replaces the hash in place. `feed_urls` builds `PUBLIC_API_URL/api/v1/calendar/<token>.ics` plus its `webcal://` twin. `feed_status`, `revoke_feed` and `revoke_for_user` are there for 07-15. `load_feed` returns frozen data only: it checks the token shape, looks it up by hash, refuses an inactive, system or forced-change owner, touches `last_fetched_at` at most once an hour, and batch-loads the attended meetings with their exceptions and changes. `render_feed` is pure: it calls `recurrence.expand(include_skipped=True)` over the 210-day window and builds one `IcsEvent` per occurrence. The renderer adds the `Cancelled: ` prefix itself.
- **SEQUENCE / DTSTAMP:** SEQUENCE counts the occurrence's `edit` and `cancel` rows plus that date's `skip`, `move` and `restore` rows. DTSTAMP is the latest of those rows, or the `create` row when none exist. A move keeps its UID (the original date), and two fetches with no change in between are byte-identical.
- **Routes:** `POST /calendar/feed` (201 `{url, webcal_url, created_at}`, the only answer that ever holds the token), `GET /calendar/feed` (`{active, created_at, last_fetched_at}`) and `DELETE /calendar/feed` (204), all behind `get_current_user`, tag `meetings`. The public `GET`/`HEAD /calendar/{token}.ics` is hidden from OpenAPI and listed in `ALLOWED_FOR_PENDING`. It loads, commits, then renders.
- **Log hygiene (A12, in-repo part):** `_DropTokenPaths` now drops `/api/v1/calendar/` as well as `/mcp/t/`. `ui/nginx.conf` has `location ^~ /api/v1/calendar/` with `access_log off`, the same proxy lines as `/api/` and no `add_header`. `nginx -t` passes in the project's `nginx:alpine` image (local, `--pull=never`). The limiter key is `calfeed:` + 16 hex of the sha256. `deploy/edge/` is untouched.
- **Contract:** `openapi.json` and the generated client are regenerated. They contain `/calendar/feed` and no `{token}` path.

## Task Commits

1. **Task 1 (tracer): create the link, a calendar app fetches the meetings:** `972b1a88` (feat)
2. **Task 2 (TDD): the URL behaves like a secret:** RED `8ee80f71` (test), GREEN `223c7237` (feat)
3. **Task 3 (TDD): the calendar carries exactly the owner's meetings:** `28c21d3d` (test; the behaviour already existed from Task 1, proven by mutation, see below)

## TDD Gate Compliance

- **Task 1:** tracer, not TDD. I re-ran the tracer gate after the commit: the targeted tests, the contract export and codegen with `git diff --exit-code`, the no-`{token}` check and `npm --prefix ui run build` all passed.
- **Task 2:** RED `8ee80f71` comes before GREEN `223c7237`.
  - Record: `api/.pytest_cache/red/07-14-t2.json` (JUnit `07-14-t2.xml`, gitignored, kept locally). `gsd_run check tdd-red-evidence` gave `RED_EVIDENCE_OK` / `target_test_failed` (9 tests: 2 failed, 7 passed).
  - semanticAssessment: the target `test_uvicorn_access_lines_with_a_token_path_are_dropped` ran and failed on `assert f.filter(<calendar access line>) is False` (it was True), because `_DropTokenPaths` still covered only `/mcp/t/`. That is the intended reason. The other failure was the nginx test (no `^~ /api/v1/calendar/` location yet), also intended.
  - The 7 passes cover behaviour Task 1 had already built (404 with no oracle, HEAD, limits, hashed key, no token in api logs). They are proven by the mutations below.
  - Note: the Homebrew `gsd-tools` binary is an older build that reports `zero_tests_discovered` for this JUnit record. `~/.claude/gsd-core/bin/gsd_run` gives the verdict above.
- **Task 3:** all 9 behaviour tests passed on their first run, because Task 1 had already built the behaviour. I did not fake a RED. Each test is proven to bite by a temporary mutation; no production fix was needed, so there is no feat commit.
- **REFACTOR:** none.

### Mutation checks (each file copied to the scratchpad and restored from it; each mutant killed)

| Mutant | Tests that failed |
|--------|-------------------|
| per-IP limit as a plain `limiter.limit` (path-scoped) | 3: per-address 60/hour, limiter keys, token-over-limit budget |
| raw token as the per-token key | 2: limiter keys, no token in log records |
| `methods=["GET"]` only | HEAD test |
| 404 with a body | same-empty-404 test |
| no `is_active` check / no `is_system` check | same-empty-404 test |
| regenerate keeps the old hash | same-empty-404 test (regenerated case) |
| limit order swapped (per-IP first) | token-over-limit-does-not-spend-address-budget |
| `visible_clause` instead of attendance | lead feed holds only attended meetings |
| window back 32 days / ahead 178 days | window-edge test (and the tracer for 178) |
| every occurrence of a cancelled series cancelled | cancellation test |
| skip not cancelled | cancellation test |
| series edits not counted in SEQUENCE | move/sequence test |
| DTSTAMP = first change instead of latest | move/sequence test (the assertion was added after this mutant first survived) |
| no tracker link / raw Markdown agenda | description test |
| an `ORGANIZER` line in `core/ics` | no-account-data test |
| touch on every fetch | last_fetched_at test |
| render before the commit | rendered-after-commit spy |

## Decisions Made

See `key-decisions` in the frontmatter. The one that is hardest to change later is the URL shape `/api/v1/calendar/ulcal_<43>.ics` together with UIDs keyed by the original date, because subscribers' calendar apps hold both (D-26/D-27, one-way).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug / Rule 2 - Security] Plain `@limiter.limit` would have leaked the token and broken the per-IP limit**
- **Found during:** Task 1, while reading slowapi 0.1.10's `__evaluate_limits`.
- **Issue:** `Limiter(key_func=get_remote_address)` uses the default `key_style="url"`, so a limit's scope is `request["path"]`. The raw token would have been stored as part of every counter key and logged in `ratelimit … exceeded at endpoint: <path>`. Each token path would also have had its own per-IP bucket, so 61 fetches of different tokens would never reach 429.
- **Fix:** `limiter.shared_limit(..., scope="calendar-feed")` per IP and `shared_limit(..., scope="calendar-feed-token", key_func=_feed_token_key)` per token, with the per-token limit closest to the function (WR-30). Tests assert the keys and every log record.
- **Files modified:** `api/src/api/v1/calendar_feed.py`
- **Commit:** `972b1a88`

**2. [Rule 3 - Blocking] `calendar_feeds` added to the conftest truncation list**
- `tests/conftest.py` deletes every table between tests, children before `users`. The new table had to be in that list. The file was not in the plan's list.
- **Commit:** `972b1a88`

**3. [Rule 1 - Correctness] A cancelled series does not mark calls that already happened as cancelled**
- **Issue:** read literally, "every occurrence of a cancelled series in the window" would turn up to 30 days of calls that took place into `Cancelled: …` in subscribers' calendars.
- **Fix:** an occurrence is `CANCELLED` when it was skipped or starts at or after `cancelled_at`. The cancel row still bumps every occurrence's SEQUENCE. The test pins both sides.
- **Commit:** `972b1a88` (implementation), `28c21d3d` (test)

**4. [Rule 2 - Hardening] A forced-change owner is refused**
- `load_feed` answers None (the same 404) for an owner with `must_change_password`, as API tokens are refused. Until 07-15 wires `revoke_for_user` into reset and deactivation, this already closes the feed on a lead reset.
- **Commit:** `972b1a88`

**5. [Test infrastructure] One time travel per rate-limit test**
- **Issue:** the limit tests first flaked (2 in 5 runs). slowapi's `MemoryStorage` expires keys from a timer thread. Between two per-request `time_machine` travels that thread saw the real clock (hours after `NOV_9`) and dropped the counters.
- **Fix:** each limit test runs inside one outer travel. After the fix, 8 of 8 runs were green.
- **Commit:** `223c7237`

**Total deviations:** 5 (1 security bug avoided, 1 blocking fix, 1 correctness refinement, 1 hardening, 1 test-infrastructure fix). Scope is unchanged, and no dependency was added.

## Issues Encountered

- The acceptance command `grep -n "location ^~ /api/v1/calendar/" ui/nginx.conf` finds nothing with macOS BSD grep, which reads `^` as an anchor inside the pattern. `grep -nF` finds line 81, and `grep -F -A3 … | grep -c "access_log *off"` prints 1. GNU grep (CI) reads the plan's form as written.
- In tests, the test client's own httpx INFO request log names the URL. That is the harness, not the api. `test_calendar_feed.py` keeps the `httpx` logger at WARNING so no token appears in captured output.

## Verification

- `pytest src/tests/test_calendar_feed.py src/tests/test_forced_change.py src/tests/test_migrations.py`: 323 passed after Task 1. `test_calendar_feed.py` + `test_csp_report.py` + `test_nginx_csp.py`: 32 passed. `test_calendar_feed.py` + `test_ics.py`: 61 passed. `grep -c "def test_" test_calendar_feed.py` is 19.
- **Full api suite (once, at the end):** 5253 passed, 3 deselected (load), 0 failed, in 8 min 15 s.
- **Full UI suite:** 137 files, 2670 tests passed. `npm --prefix ui run lint` and `npm --prefix ui run build` are clean.
- `ruff check` and `ruff format --check` (0.17.2): clean. `test_check_and_single_head` (alembic check, one head) passes.
- Contract: re-export and codegen leave no diff. `/calendar/feed` is present, no path contains `{token}`, and the three hooks are in `trackerApi.ts`.
- `grep -n "ATTENDEE\|ORGANIZER" calendar_feed_service.py core/ics.py` finds nothing. `grep icalendar api/pyproject.toml` finds nothing (no new dependency).

## Hand-offs for Later Plans

- **07-15:**
  - Call `calendar_feed_service.revoke_for_user(db, user_id=)` in `user_service.reset_password` and `deactivate_user`, next to the API-token revocation.
  - Add the feed's D-09 sweep case to `test_meetings_visibility.py`: a 1:1 is absent from an outsider's feed and from a lead's feed when the lead is not listed (`test_each_feed_holds_only_the_meetings_its_owner_attends` is the model).
  - If MCP ever touches the feed: never over MCP (the token is shown once, UI/REST only).
- **07-19 (Settings Meetings card):**
  - `useCreateCalendarFeedMutation()` answers `{url, webcal_url, created_at}` once; show it in a reveal modal and destroy it on close.
  - `useGetCalendarFeedQuery()` → `{active, created_at, last_fetched_at}` (`last_fetched_at` is precise to the hour, null before the first fetch).
  - `useDeleteCalendarFeedMutation()` revokes (204). Regenerate is the same POST again; the old URL is 404 at once.
  - The Google one-click link is `https://calendar.google.com/calendar/render?cid=<url-encoded webcal_url>` (RESEARCH Q7).
- **07-20 (docs / runbook):**
  - CLAUDE.md public routes: add `GET`/`HEAD /api/v1/calendar/{token}.ics` (`CALENDAR_FEED_RATE_LIMIT` 60/hour per IP, `CALENDAR_FEED_TOKEN_RATE_LIMIT` 30/hour per hashed token, the same empty 404 for every failure, hidden from OpenAPI).
  - Migrations bullet: `calendar_feeds`.
  - The runbook's deploy-needs list: ask the edge owner to add `/api/v1/calendar/` to the shared Caddy edge's log redaction (A12; until then this is an accepted risk).
  - UAT: subscribe from real Google, Apple and Outlook accounts and check cancellations (D-28, A11).
  - The `_DropTokenPaths` / nginx note in `docs/ARCHITECTURE.md`.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model: T-07-45..49 are mitigated and tested here, and the edge part of T-07-45 is the accepted request in 07-20.

## User Setup Required

None. After the deploy, the shared edge's log redaction needs `/api/v1/calendar/` added; the edge owner does that, and the request goes into the 07-20 runbook.

## Next Phase Readiness

07-15 can wire the revocations and the sweep case, and 07-19 can build the Settings card on the generated hooks. Nothing blocks either.

## Self-Check: PASSED

- All three created files exist: `api/src/services/calendar_feed_service.py`, `api/src/api/v1/calendar_feed.py`, `api/src/tests/test_calendar_feed.py`.
- All four task commits are ancestors of HEAD: `972b1a88`, `8ee80f71`, `223c7237`, `28c21d3d`.
