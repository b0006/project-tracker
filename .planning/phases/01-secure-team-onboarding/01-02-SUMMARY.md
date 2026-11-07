---
phase: 01-secure-team-onboarding
plan: 02
subsystem: security
tags: [attachments, xss, csp, nginx, settings, docker, uv, sec-03, sec-04, sec-05]

requires:
  - phase: 01-01
    provides: "make_engine + BEGIN IMMEDIATE (the reason the download must end its transaction), uv.lock, ruff 0.17.2, conftest fixtures"
provides:
  - "attachment_service: INLINE_ALLOWLIST, sniff_mime, safe_mime, content_disposition, attachment_to_response, OCTET_STREAM"
  - "GET /api/v1/attachments/{id}: sniffed type, inline only for allowlisted images, nosniff + sandbox CSP + private no-store, db.rollback() before FileResponse"
  - "AttachmentsPanel: INLINE_IMAGE_TYPES gate, effect-based AuthedImage with AbortController and object-URL revocation"
  - "ui/nginx.conf: Content-Security-Policy-Report-Only (research-final policy + report-uri) in location / and /assets/ only"
  - "POST /api/v1/csp-report (public, hidden from OpenAPI, 8 KB cap, CSP_REPORT_RATE_LIMIT, tracker.csp logger)"
  - "Settings: ENVIRONMENT, DEV_JWT_SECRET, CSP_REPORT_RATE_LIMIT, _production_guard (hide_input_in_errors)"
  - "cli seed refuses in production; deploy/compose.yml ENVIRONMENT: production; api/Dockerfile installs the hash-pinned uv.lock export"
affects: [01-03, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, deploy, attachments, csp]

actuals:
  tokens: 11900    # chars/4 over the added/removed diff lines (47,704 chars)
  tasks: 3
  commits: 3       # git rev-list --count plan_head_before..plan_head_after
plan_head_before: b3139519ec1b49d6f0c6de003306a922a1be9c2f
plan_head_after: 17f9d1c6a134e17e97e868a6803a8a295d30cdb0

tech-stack:
  added: [ghcr.io/astral-sh/uv:0.13.5 (Docker build stage only, same version as CI)]
  patterns:
    - "Attachment type = magic bytes, re-sniffed at every read; the mime_type column is never trusted"
    - "Read-only routes that stream a response end their transaction (db.rollback()) before returning it"
    - "Production guards live in the Settings model, so every importer fails closed"
    - "Concurrency tests use a file-backed make_engine DB via app.dependency_overrides[get_db] and drive the ASGI app directly to hold a response open"

key-files:
  created:
    - api/src/api/v1/csp_report.py
    - api/src/tests/test_attachments_security.py
    - api/src/tests/test_csp_report.py
    - api/src/tests/test_nginx_csp.py
    - api/src/tests/test_settings_guard.py
    - ui/src/widgets/AttachmentsPanel/AttachmentsPanel.test.tsx
  modified:
    - api/src/services/attachment_service.py
    - api/src/api/v1/attachments.py
    - api/src/api/v1/tickets.py
    - api/src/api/v1/__init__.py
    - api/src/core/config.py
    - api/src/cli.py
    - api/Dockerfile
    - deploy/compose.yml
    - ui/nginx.conf
    - ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx

key-decisions:
  - "Settings sets hide_input_in_errors=True: a model_validator ValueError otherwise prints the full input dict, JWT_SECRET included (verified)"
  - "The concurrency test drives the ASGI app directly with a gated send(), because httpx ASGITransport buffers the whole response and client.stream() cannot hold a download open"
  - "The concurrency test runs on its own file DB (get_db override): the suite's shared in-memory DB uses one StaticPool connection and cannot show lock contention"
  - "content_disposition's ASCII fallback keeps printable ASCII only (also drops CR/LF), not just quotes and backslashes"
  - "csp-report replaces control characters in logged fields and logs at most 10 Reporting-API entries per request"
  - "Docker image does not install the project itself (--no-emit-project); the app runs from /app as before"

patterns-established:
  - "Mutation-check concurrency tests: removing the rollback makes test_ticket_write_completes_while_download_streams fail"
  - "Static nginx config test: tokenise ui/nginx.conf and assert add_header placement by block path"

requirements-completed: [SEC-03, SEC-04, SEC-05]

coverage:
  - id: D1
    description: "SVG/HTML (even claimed image/svg+xml) and non-image bytes are stored and served as application/octet-stream with Content-Disposition attachment, nosniff and the sandbox CSP"
    requirement: SEC-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_non_image_bytes_download_as_octet_stream"
        status: pass
      - kind: unit
        ref: "api/src/tests/test_attachments_security.py#test_sniff_mime"
        status: pass
    human_judgment: false
  - id: D2
    description: "PNG/JPEG/GIF/WebP detected from magic bytes are served inline whatever the name or claim; empty upload 400; 3-byte file octet-stream; unicode filename gets filename*=UTF-8''"
    requirement: SEC-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_png_bytes_render_inline_whatever_the_name"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_empty_upload_is_rejected"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_unicode_filename_uses_rfc5987"
        status: pass
    human_judgment: false
  - id: D3
    description: "Old rows with a lying mime_type are re-sniffed in download headers and in GET /tickets/{id}/attachments; list order unchanged"
    requirement: SEC-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_old_rows_with_lying_mime_are_resniffed"
        status: pass
    human_judgment: false
  - id: D4
    description: "A ticket PATCH completes while an attachment download is mid-stream (no 'database is locked')"
    requirement: SEC-03
    verification:
      - kind: integration
        ref: "api/src/tests/test_attachments_security.py#test_ticket_write_completes_while_download_streams (fails with the rollback removed)"
        status: pass
    human_judgment: false
  - id: D5
    description: "UI previews only allowlisted server types and revokes every object URL"
    requirement: SEC-03
    verification:
      - kind: unit
        ref: "ui/src/widgets/AttachmentsPanel/AttachmentsPanel.test.tsx (4 tests)"
        status: pass
    human_judgment: false
  - id: D6
    description: "nginx sends Content-Security-Policy-Report-Only with the research-final policy + report-uri in location / and /assets/ only"
    requirement: SEC-04
    verification:
      - kind: other
        ref: "api/src/tests/test_nginx_csp.py (4 tests)"
        status: pass
      - kind: other
        ref: "docker run nginx:alpine nginx -t (syntax is ok); live curl: CSP on /, /tickets/42, /assets/x.js; absent on /api/v1/health, /mcp, /healthz"
        status: pass
    human_judgment: true
    rationale: "Report-Only only. The enforced header in production (D-24 phase verification) needs the post-bake flip, done by the orchestrator after production shows no violations from the app's own flows"
  - id: D7
    description: "POST /api/v1/csp-report: 204 for csp-report/reports+json/json, 413 over 8192 bytes (header or stream), 415 other types, 429 on the 61st per minute, logs only truncated fields, absent from OpenAPI"
    requirement: SEC-04
    verification:
      - kind: integration
        ref: "api/src/tests/test_csp_report.py (11 tests)"
        status: pass
    human_judgment: false
  - id: D8
    description: "ENVIRONMENT=production refuses the default or a <32-char JWT_SECRET at import (api, alembic, CLI, MCP); seed exits 1 without creating the DB"
    requirement: SEC-05
    verification:
      - kind: integration
        ref: "api/src/tests/test_settings_guard.py (7 subprocess tests)"
        status: pass
      - kind: other
        ref: "docker run ENVIRONMENT=production: alembic upgrade fails with the JWT_SECRET message; seed prints 'refuses', exit 1, no DB file"
        status: pass
    human_judgment: false
  - id: D9
    description: "compose sets ENVIRONMENT: production; the api image installs exactly the uv.lock set"
    requirement: SEC-05
    verification:
      - kind: other
        ref: "docker build api + run: alembic upgrade head -> 0006 (head), import fastapi/mcp/src.main, src.cli --help; pip show fastapi 0.161.1 and mcp 2.3.0 match uv.lock"
        status: pass
    human_judgment: true
    rationale: "Before the first deploy, confirm on the box (by length only, never printing it) that the production JWT_SECRET is at least 32 characters, or the api will refuse to start"

duration: 10min
completed: 2026-11-07
status: complete
---

# Phase 1 Plan 02: Unsafe Inputs and Defaults Summary

**Attachments are now served by their magic-byte type: only PNG/JPEG/GIF/WebP render inline, and everything else downloads as `application/octet-stream` with nosniff and a sandbox CSP. The download route releases the SQLite write lock before streaming. The SPA ships a Report-Only CSP backed by a capped, rate-limited `/api/v1/csp-report` sink. In production, Settings refuses the dev JWT secret and `seed` refuses to run, and the api image installs the hash-pinned `uv.lock` set.**

## Performance

- **Duration:** about 10 min
- **Started:** 2026-11-07T02:26:01Z
- **Completed:** 2026-11-07T02:35:52Z
- **Tasks:** 3 (3 commits)
- **Files:** 16 changed (6 created, 10 modified)

## Accomplishments

- **SEC-03, attachments:**
  - `save_upload` stores `sniff_mime(data[:16])`.
  - The download and both list responses use `safe_mime(a)`, which re-sniffs the stored file. So an old row that says `image/svg+xml` or `image/png` over text bytes is served as an opaque download.
  - The download sets `Content-Disposition` itself: inline only when the type is allowlisted, RFC 6266/5987 with a printable-ASCII fallback. It also sends `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'; img-src 'self'` and `Cache-Control: private, no-store`.
  - It calls `await db.rollback()` before `FileResponse`.
- **UI:**
  - `INLINE_IMAGE_TYPES` gates the preview.
  - `AuthedImage` now fetches inside `useEffect` with an `AbortController` and builds the blob from the server type.
  - It revokes its object URL on unmount and whenever the attachment changes.
  - Its state is keyed by the attachment URL, so the effect never sets state synchronously.
- **SEC-04, CSP:**
  - The research-final policy plus `report-uri /api/v1/csp-report` is sent as `Content-Security-Policy-Report-Only`, in `location /` and `location /assets/` only. `grep -c` returns 2 for both the header name and the report-uri.
  - The existing nosniff / DENY / no-referrer headers are unchanged.
  - The sink:
    - accepts the legacy and Reporting-API shapes;
    - rejects bodies over 8192 bytes, by Content-Length and again while streaming;
    - is limited to 60/min per address;
    - logs `csp violation directive=… blocked=… document=<path>`, with each field capped at 200 chars and control characters replaced;
    - returns 204 and is hidden from OpenAPI.
- **SEC-05 / D-37:**
  - `Settings._production_guard` raises in production when `JWT_SECRET` is the dev value or shorter than 32 chars. The error message does not include the value.
  - Alembic (`env.py` imports settings) and the CLI therefore fail closed too, and `seed` exits 1 before it touches the DB.
  - compose carries `ENVIRONMENT: production`.
  - The Dockerfile copies uv 0.13.5 and runs `uv export --locked --extra dev --no-emit-project`. pip then installs that hash-pinned list. The image has FastAPI 0.161.1 and mcp 2.3.0, the same versions as the lock.

## Task Commits

1. **Task 1: Serve attachments by sniffed type; UI preview gating + URL revocation** - `786eefc` (feat)
2. **Task 2: SPA CSP Report-Only + /api/v1/csp-report sink** - `8dfce75` (feat)
3. **Task 3: Production guard, seed refusal, compose marker, Dockerfile on uv.lock** - `17f9d1c` (feat)

## Files Created/Modified

- `api/src/services/attachment_service.py`: the serving policy (allowlist, sniffing, disposition, response builder)
- `api/src/api/v1/attachments.py`: download headers, rollback before streaming, shared response builder
- `api/src/api/v1/tickets.py`: `GET /tickets/{id}/attachments` builds responses with `attachment_to_response`
- `api/src/api/v1/csp_report.py`: the CSP violation sink
- `api/src/api/v1/__init__.py`: registers the sink (tag `csp`)
- `api/src/core/config.py`: `ENVIRONMENT`, `DEV_JWT_SECRET`, `CSP_REPORT_RATE_LIMIT`, `_production_guard`, `hide_input_in_errors`
- `api/src/cli.py`: seed production refusal
- `api/Dockerfile`: locked install
- `deploy/compose.yml`: `ENVIRONMENT: production`
- `ui/nginx.conf`: Report-Only CSP on two locations, plus a comment documenting the flip
- `ui/src/widgets/AttachmentsPanel/AttachmentsPanel.tsx`: preview gate, effect fetch, revocation
- Tests:
  - `test_attachments_security.py`: 23 tests
  - `test_csp_report.py`: 11
  - `test_nginx_csp.py`: 4
  - `test_settings_guard.py`: 7
  - `AttachmentsPanel.test.tsx`: 4

## Decisions Made

See `key-decisions` in the frontmatter. The two with security weight:
1. `hide_input_in_errors=True` on Settings. A test confirmed that pydantic's default `ValidationError` for a model validator includes `input_value={...}`, which here would contain the JWT secret.
2. The `Content-Disposition` fallback drops all non-printable-ASCII characters, which closes the header-injection path for legacy filenames.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Security] The production guard error would have echoed JWT_SECRET**
- **Found during:** Task 3
- **Issue:** pydantic's ValidationError for a `model_validator(mode="after")` prints the whole input dict. The plan requires that the guard "never prints the secret".
- **Fix:** `hide_input_in_errors=True` in `SettingsConfigDict`. `test_settings_guard.py` asserts that neither the dev secret nor the short secret appears in stderr.
- **Files modified:** `api/src/core/config.py`, `api/src/tests/test_settings_guard.py`
- **Commit:** 17f9d1c

**2. [Rule 3 - Blocking] `client.stream(...)` cannot hold a download open under ASGITransport**
- **Found during:** Task 1
- **Issue:** httpx's `ASGITransport` runs the app to completion and buffers the body before returning. The suite's shared in-memory DB is also a single `StaticPool` connection, so it cannot show lock contention at all.
- **Fix:** The concurrency test overrides `get_db` with a file-backed `make_engine` DB. It drives the ASGI app directly and parks it inside the first `http.response.body` send while the PATCH runs through the normal client. Mutation check: with `db.rollback()` removed, the test fails because the PATCH blocks on the write lock.
- **Files modified:** `api/src/tests/test_attachments_security.py`
- **Commit:** 786eefc

**3. [Rule 2 - Security] Log-line and header injection hardening**
- **Found during:** Tasks 1 and 2
- **Issue:** The plan strips only quotes and backslashes from the disposition fallback. It also does not address control characters in CSP report fields.
- **Fix:**
  - The fallback keeps printable ASCII only.
  - The CSP sink replaces non-printable characters in the logged fields and caps Reporting-API batches at 10 entries.
  - A bad `Content-Length` returns 400.
  - Both behaviours have tests.
- **Files modified:** `api/src/services/attachment_service.py`, `api/src/api/v1/csp_report.py`, both test files
- **Commits:** 786eefc, 8dfce75

**4. [Test hygiene] slowapi counters are process-global**
- `test_csp_report.py` calls `limiter.reset()` before and after each test. Without it, the 61-request test would spend quota that other tests share in the same minute, including the login limit.

**5. [Scope note] "Ticket detail attachments[]" is `GET /tickets/{id}/attachments`**
- `TicketResponse` has no embedded attachments. The UI gets them from `GET /tickets/{id}/attachments`, so the re-sniff test asserts there, and also covers the upload response.

**6. [Wording] The nginx comment avoids the literal header name**
- That keeps `grep -c Content-Security-Policy-Report-Only` at exactly 2, and the documented `sed` flip touches only the two directive lines.

---

**Total deviations:** 6 (2 security hardenings, 1 blocking test-mechanics fix, 3 notes)
**Impact on plan:** None on scope. Every planned name, header, setting and verify command is delivered.

## Issues Encountered

- On the first UI test run, the "revoke on unmount" case also counted a revoke from the previous test, because RTL's auto-cleanup runs after the file's `afterEach`. Mock resets moved to `beforeEach`. Each fetch now returns a fresh `Response`, since a body can only be read once.

## User Setup Required

None for this plan. Deploy preconditions for the orchestrator:
- On the box, before deploying, confirm that the production `JWT_SECRET` is at least 32 characters. Check the length only, never print the value. If it is shorter, the api now refuses to start.
- CSP enforcement flip (post-bake, orchestrator): make one `sed` rename of `Content-Security-Policy-Report-Only` to `Content-Security-Policy` in `ui/nginx.conf`. `test_nginx_csp.py` stays green after it. Then confirm with `curl -sI https://ulbi.soadap.com/ | grep -i '^content-security-policy:'`.

## Next Phase Readiness

- Later plans that add auth gates (forced password change, roles) must keep `POST /api/v1/csp-report` public. Browsers send reports without credentials.
- CLAUDE.md (rewritten in 01-09) should record:
  - the attachment serving policy (only the allowlist renders inline; the `mime_type` column is not trusted);
  - the rule to end the transaction before streaming;
  - `ENVIRONMENT`.

## Verification

- `cd api && .venv/bin/python -m pytest -q` passes: 98 tests (53 from before this plan + 45 new).
- `uvx ruff@0.17.2 check .` and `format --check .` are clean, and `uv lock --check` passes.
- `npm --prefix ui test` passes 17 tests; `npm --prefix ui run build` succeeds.
- `nginx -t` reports syntax ok. The api image builds, runs `alembic upgrade head` to 0006, imports `src.main` and runs the CLI.

## Self-Check: PASSED

- All 6 created files exist on disk.
- Commits 786eefc, 8dfce75 and 17f9d1c are ancestors of HEAD. The commit count measured from the ledger is 3.
- Acceptance greps:
  - `Content-Security-Policy-Report-Only`: 2.
  - `report-uri /api/v1/csp-report`: 2.
  - `csp_report.py` contains `include_in_schema=False`, `8192` and `CSP_REPORT_RATE_LIMIT`.
  - `config.py` contains `ENVIRONMENT`, `DEV_JWT_SECRET` and `_production_guard`.
  - `compose.yml:22` has `ENVIRONMENT: production`.
  - The Dockerfile contains `uv export --locked` and `ghcr.io/astral-sh/uv:0.13.5`.

---
*Phase: 01-secure-team-onboarding*
*Completed: 2026-11-07*
