---
phase: 04-github-automation-and-background-worker
plan: 04
subsystem: api
tags: [github, webhook, hmac, inbox, dedupe, settings-guard, gh-01]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-01: GithubDelivery (uq_github_deliveries_delivery_id, status pending|done|failed|ignored, payload_json Text)"
  - phase: 04-github-automation-and-background-worker
    provides: "04-03: the worker that will drain the inbox (04-05 adds the drain)"
provides:
  - "POST /api/v1/github/webhook (handler github_webhook): public, no limiter, include_in_schema=False, tag github"
  - "github_service.HANDLED_EVENTS ({'pull_request'}), inbox_row (pure), enqueue (ON CONFLICT DO NOTHING RETURNING id), InvalidDeliveryError (400 invalid_delivery)"
  - "core.errors: InvalidSignatureError (401 invalid_signature), PayloadTooLargeError (413 payload_too_large), UnsupportedMediaTypeError (415 unsupported_media_type), ServiceUnavailableError (503; raised as webhook_disabled)"
  - "settings GITHUB_WEBHOOK_SECRET (empty = fail closed) and GITHUB_ORG (ulbi-project-group-12); production guard for a short webhook secret"
  - "tests/github_helpers.py: TEST_SECRET, URL, load_fixture(name, keys), signed(fixture, secret, *, guid), sign(raw), with_owner(fixture, owner), webhook_secret fixture"
  - "tests/fixtures/github/pull_request_opened_draft.json (untrimmed real delivery, e-mails scrubbed)"
affects: [04-05, 04-06, 04-12, 04-24, inbox-drain, docs-public-routes]

actuals:
  tokens: 16300
  tasks: 2
  commits: 3
plan_head_before: 7ecf703b420cdb28b798f7796f832bb6ddada6b0
plan_head_after: c59fc578e46f998aa308d5842de5ddf2bbf0fb50

tech-stack:
  added: []
  patterns:
    - "Public receiver order: secret (503, body unread) -> capped raw read (413 by Content-Length, then while streaming) -> HMAC over the raw bytes with compare_digest on bytes (401) -> content type (415) -> delivery/event header regexes (400) -> pure inbox_row (400 on non-object JSON) -> enqueue -> commit -> 202"
    - "202 body status: queued (pending row), ignored (payload-less row), duplicate (delivery id already stored)"
    - "Concurrency test through the real route: app.dependency_overrides[get_db] cycling the two file_db engines, asyncio.gather of two posts"
    - "Signed fixtures: compact json.dumps(separators=(',', ':'), ensure_ascii=False) + sha256= HMAC; tests post content=raw, never json="

key-files:
  created:
    - api/src/api/v1/github_webhook.py
    - api/src/services/github_service.py
    - api/src/tests/github_helpers.py
    - api/src/tests/fixtures/github/pull_request_opened_draft.json
    - api/src/tests/test_github_webhook.py
  modified:
    - api/src/core/config.py
    - api/src/core/errors.py
    - api/src/api/v1/__init__.py
    - api/src/tests/test_forced_change.py
    - api/src/tests/test_settings_guard.py
    - .env.example

key-decisions:
  - "The 202 body says ignored (not queued) for a stored payload-less row (ping, unhandled event, other org), matching edge row 3's '202 ignored'; queued only for pending rows, duplicate for an existing delivery id"
  - "InvalidDeliveryError lives in github_service (a BadRequestError subclass, code invalid_delivery) so the pure inbox_row raises the same code the route uses for bad headers and a bad Content-Length"
  - ".env.example keeps GITHUB_ORG commented out: an empty GITHUB_ORG= copied into .env would make every delivery ignored"
  - "inbox_row reads the owner from repository.full_name and truncates action/repo to the column sizes (64/200); a delivery without a repository is ignored"
---

# Phase 4 Plan 04: Public GitHub Webhook Receiver Summary

**GitHub's signed deliveries now reach the tracker. `POST /api/v1/github/webhook` refuses everything until a secret is configured. It checks the HMAC-SHA256 over the exact raw bytes it read (capped at 5 MB), stores each `X-GitHub-Delivery` once in `github_deliveries` and answers 202 `queued` / `ignored` / `duplicate`. Forged, malformed, oversized and wrongly typed requests are refused and nothing is stored.**

## Performance

- **Duration:** about 6 min, measured from the first edit (the reading happened before that)
- **Completed:** 2026-11-08
- **Tasks:** 2 (tracer + TDD)
- **Files:** 5 created, 6 modified

## Accomplishments

- **Tracer (Task 1):** the real "draft PR opened" sandbox delivery, signed the way GitHub signs it, is stored `pending` with its exact raw text and answered 202 `queued` in milliseconds. A redelivery answers `duplicate`. Two concurrent posts of one guid, each on its own engine over a file DB, store one row and get one `queued` and one `duplicate`. A body with one byte changed is 401. With no secret every request is 503.
- **Hardening (Task 2):**
  - A body of exactly 5 MB is accepted.
  - One byte more is 413, whether streamed without Content-Length or declared over the cap. A declared length over the cap is refused before the body is read.
  - These are all 401: a `sha1=`-only header, a re-serialized body (in both directions) and a wrong secret.
  - A signed form-encoded request is 415; an unsigned one sees only 401.
  - These are all 400 `invalid_delivery` with nothing stored: `{}`, an empty body, `[]`, `null`, a string, broken JSON, non-UTF-8 bytes, and missing or malformed delivery/event headers.
  - `ping`, `label`, `check_run` and `workflow_run` deliveries, and repos outside the org, are stored `ignored` with `payload_json` NULL. The owner `Ulbi-Project-Group-12` (different case) is still `pending`.
  - Refusals never log the signature, the payload or the secret.
- **Settings guard:** in production, a non-empty `GITHUB_WEBHOOK_SECRET` under 32 characters stops startup. The message names only the key, and the test checks that neither the value nor `31` appears. 32 characters or empty is accepted.

## Task Commits

1. **Task 1: signed draft-PR delivery verified, stored once, 202** - `1a02721` (feat)
2. **Task 2 RED: hardening, ignored events, secret guard tests** - `388613b` (test)
3. **Task 2 GREEN: production guard + .env.example keys** - `c59fc57` (feat)

## Verification

- `cd api && .venv/bin/python -m pytest -q`: **1186 passed** (up from 1151 after Task 1; 1151 includes the 5 tracer tests). `test_github_webhook.py` has 36 tests and `test_settings_guard.py` gained 4.
- `uvx ruff@0.17.2 check .` and `format --check .`: clean (155 files).
- OpenAPI re-exported: `git diff --exit-code -- api/openapi.json` is clean. The route is hidden, so codegen is not needed.
- UI is untouched: `npm --prefix ui test` gives 70 files and **636 passed**.
- Acceptance greps:
  - `compare_digest`, `include_in_schema=False` and `MAX_WEBHOOK_BYTES = 5 * 1024 * 1024` are present.
  - There is no `request.json`, `await request.body` or `limiter` in the route.
  - `def inbox_row`, `async def enqueue` and `on_conflict_do_nothing` are present, and `github/webhook` is in `ALLOWED_FOR_PENDING`.
  - The fixture has 0 occurrences of `soadap@gmail.com`, and `GITHUB_WEBHOOK_SECRET=` has no value in `.env.example`.

## TDD Gate Compliance

Task 2 (`tdd="true"`): RED commit `388613b` added every Task 2 behaviour test. The run failed on `test_production_refuses_a_short_webhook_secret` (exit code 0 where a refusal was expected). The receiver-hardening tests passed at RED because Task 1 had already built the check order the plan specifies, and Task 2 step 1 is "confirm the order". GREEN commit `c59fc57` added the guard, and all 47 tests in the two files then passed. No refactor commit was needed.

## Deviations from Plan

### Auto-fixed / adjusted

**1. [Rule 2 - Correctness] `.env.example` has `# GITHUB_ORG=` commented out instead of `GITHUB_ORG=`**
- **Issue:** an uncommented empty `GITHUB_ORG=` copied into `.env` sets the org to `""`, so every delivery would be stored `ignored`.
- **Fix:** the key is named in a comment that gives the default, following the file's convention for optional settings (`# TEAM_TZ=`, `# WORKER_TICK_SECONDS=`).
- **Commit:** `c59fc57`

**2. [Decision] The 202 body reports `ignored` for payload-less rows**
- The plan's sketch had `queued if stored else duplicate`. Edge row 3 and the truths describe ping and unhandled events as "202 ignored", so the answer is `queued` / `ignored` / `duplicate`. GitHub treats all three as success.
- **Commit:** `1a02721`

**3. [Additive] Extra test helpers `sign(raw)` and `with_owner(fixture, owner)`**
- These are in `github_helpers.py` beside the planned `TEST_SECRET` / `load_fixture` / `signed` / `webhook_secret`, for the raw-body and org-filter cases.

**4. [Note] CLAUDE.md "Public routes" is not updated yet**
- Plan 04-24 owns that docs update, so it was left alone here. `test_forced_change.py` already lists the route.

## Threat Flags

None beyond the plan's threat model:
- T-04-08: HMAC over the raw bytes, `compare_digest`, fail-closed 503, 32-character guard.
- T-04-10: 5 MB cap; ignored rows carry no payload.
- T-04-13: only the regex-validated delivery id and event are logged, or a cleaned header value on a 401.
- T-04-15: the guard message names only the key, and `hide_input_in_errors` is kept.

No package was added.

## Known Stubs

None. `HANDLED_EVENTS = {"pull_request"}` is deliberately narrow; 04-06 widens it. Nothing reads `pending` rows yet; the 04-05 worker drain will.

## Self-Check: PASSED

- FOUND: api/src/api/v1/github_webhook.py, api/src/services/github_service.py, api/src/tests/github_helpers.py, api/src/tests/fixtures/github/pull_request_opened_draft.json, api/src/tests/test_github_webhook.py
- FOUND commits: 1a02721, 388613b, c59fc57
