---
phase: 04-github-automation-and-background-worker
lane: surface
fixed_at: 2026-11-08T08:45:21Z
review_path: .planning/phases/04-github-automation-and-background-worker/04-REVIEW-surface.md
iteration: 1
findings_in_scope: 6
fixed: 6
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report (lane: surface)

**Fixed at:** 2026-11-08T08:45:21Z
**Source review:** `.planning/phases/04-github-automation-and-background-worker/04-REVIEW-surface.md`
**Iteration:** 1

**Summary:**
- Findings in scope: 6 (WR-01..WR-06, no Criticals), plus the orchestrator's additions (deploy ordering, IN-02, IN-03, IN-04, IN-07)
- Fixed: 6 of 6 warnings, plus 4 Info items
- Skipped: 0

**Where verification ran:** everything ran in the main checkout on `main`, with no worktree, as the orchestrator asked. A plain `git commit` was used for each fix. The gates before the last commit:
- `api/.venv/bin/python -m pytest -q`: 1982 passed, 3 deselected.
- ruff 0.17.2 check and format: clean.
- `bash -n deploy/scripts/*.sh`: passes.
- OpenAPI export and `npm --prefix ui run codegen`: no drift (no route or schema changed).
- `npm --prefix ui test`: 926 passed. `npm --prefix ui run build` and `npm --prefix ui run lint`: clean.

The local Docker experiments used throwaway projects `rfexp` and `rfexpng` and are removed: no containers, networks or images left. Nothing ran on the box, and nothing touched GitHub.

## Fixed Issues

### Orchestrator 1 + WR-01 + WR-02 (+ IN-03, IN-04): run migrate before replacing the stack

**Files modified:** `deploy/scripts/remote-install.sh`, `api/src/tests/test_deploy_worker.py`, `docs/adr/0016-worker-container-and-migrate-one-shot.md`, `docs/ARCHITECTURE.md`, `_docs/MIGRATIONS.md`, `CLAUDE.md`, `deploy/README.md`
**Commit:** b5f326e
**Status:** fixed: requires human verification. The order and the checks are tested against the script. The real Compose run on the box happens at the next deploy.

**Applied fix:**
- **Migrate as its own step.** After `compose build` and the pre-deploy snapshot, the script runs `RELEASE="$REL" $DC run --rm -T --no-deps migrate`, captures the output and checks the exit code. On failure it prints the last 60 lines of the captured output and dies. Nothing has been replaced, so the old release keeps serving. Only after exit 0 does it run `up -d --remove-orphans`.
  - **Checked locally on Compose v5.6.1** with a throwaway project. `run --rm` returns the migration's exit code. A failing run leaves the old api, worker and ui untouched. No `migrate-run` container is left behind for a later check to misread.
  - **What `up` then does.** It still stops the old containers before starting the new ones, and its own `migrate` re-runs as a no-op. The remaining gap is a few seconds without the api, no longer the migration plus startup.
  - **Why `run --rm` over `up --no-deps migrate`.** It gives a direct exit code and leaves no stopped container behind.
- **WR-01.** A new block, `# --- github secret check`, runs right after the env-keys block, before the 0600 recheck, the build, the snapshot or any container change.
  - It refuses an empty `GITHUB_WEBHOOK_SECRET`. The deploy's 503 smoke check already made "off" impossible to deploy; it now fails up front, with "set it, or delete the line to have one generated".
  - It refuses a value shorter than 32 characters, the production guard's limit.
  - It mirrors compose: the last line wins, CRLF is stripped, and one pair of surrounding quotes is not counted. The value sits in one variable, is measured and unset, and is never printed (not even its length).
  - The env-keys block still keeps an existing key byte for byte. Its comment now points to the check.
- **WR-02: I chose to record the release as soon as the migration succeeds.** `ln -sfn "$RDIR" current`, `release.env` and `chmod +x` of the scripts now run right after `migrate` exited 0 and before `up`.
  - This is the safer of the two options: from that point the DB has release N's schema. With `current` and `release.env` pointing at N, the day-to-day `$DC` recipes can never start N-1's image on N's schema.
  - Every failure after that point uses `die_current`, which says "release N is current and has the new schema; see Rollback".
  - The edge site, the backup cron and the release pruning still run only after every check passed.
- **IN-03.** A failed `up` prints `$DC logs --tail 60 migrate api worker` before it dies.
- **IN-04.** The post-`up` check now requires `{{.Config.Image}} {{.State.Status}} {{.State.ExitCode}}` to be exactly `ulbi-tracker-api:$REL exited 0`. A stale container from the previous release is no longer trusted.
- **Existing checks kept unchanged:** the worker health wait (120 s), the api health wait, the origin smoke checks and the webhook 401 smoke check.
- **Docs.** Five places described every deploy as an outage; each now describes the new order and its rule: every migration must work with the previous release's code, because the old release keeps serving during the migration and until the swap.
  - ADR 0016: Consequences rewritten, and the follow-up is ticked.
  - `docs/ARCHITECTURE.md`: the Deploy topology diagram and bullets, and Known gaps (now "a few seconds of api restart").
  - `_docs/MIGRATIONS.md`: the new rules, covering expand before contract, keeping migrations short under `BEGIN IMMEDIATE`, and a multi-revision release that stops halfway.
  - `CLAUDE.md` Deploy section.
  - `deploy/README.md`: the worker and migrations section, the deploy checks, the GitHub section ("off" is not deployable; disable the hook on GitHub instead) and the Rollback notes.

**Tests (in `api/src/tests/test_deploy_worker.py`):**
- The secret check runs for real against temp env files: empty, 31 characters, quoted short, CRLF and last-line-wins all die with nothing printed; values of 32 or more characters (plain or quoted) pass; a freshly generated secret passes.
- Grep-level order: build < snapshot < `run --rm -T --no-deps migrate` < `current` < `release.env` < `up -d` < this release's migrate check < api health < worker health < webhook smoke < edge install. The script has exactly one `up` and exactly one `current` write.
- A failed migration dies before any `up` or `current` write and prints the captured output, not `$DC logs migrate`.
- No bare `die` remains after `up`.
- The existing `test_predeploy_snapshot.py` contract still holds: the snapshot-to-up block names no edge, no prune and no systemctl.

### WR-03: README recipes that recreate only `api` break `/api` and `/mcp`

**Files modified:** `deploy/README.md`, `api/src/tests/test_deploy_worker.py`
**Commit:** 062e0d5
**Applied fix:**
- **Reproduced first.** On a local nginx:alpine plus api compose with the same static `proxy_pass http://api:8100`, `up -d --force-recreate api` gave the api a new IP. nginx answered 502 until `restart ui`, then 200.
- **The fix is a runbook rule.** The README now says "Recreated the api? Restart the ui." Both recipes, secret rotation and adding `GITHUB_TOKEN`, end with `&& $DC restart ui`, and the recipe block shows the pattern.
- **`remote-install.sh` needs no change.** The ui image is tagged with the release, so every deploy's `up` recreates the ui after the api is healthy. A test locks this.
- **`ui/nginx.conf` was left unchanged.** Moving to a resolver with a variable `proxy_pass` is possible, but it was not needed, so the CSP, headers and `/mcp` SSE flushing stay untouched.

**Test:** every `$DC up -d --force-recreate api…` recipe in the README must contain `&& $DC restart ui`. The compose ui image must carry `${RELEASE}` and depend on `api: service_healthy`.

### WR-04: The rollback command does not remove the Phase 4 containers

**Files modified:** `deploy/README.md`, `api/src/tests/test_deploy_worker.py`
**Commit:** da47471
**Applied fix:** "Previous release" is now a short recipe:
1. `$DC stop worker` first, so the newer worker never runs its code on the old release.
2. `up -d --build --remove-orphans` from the older release directory, which removes `worker-1` and `migrate-1` when the older compose file has neither.
3. Point `current` and `release.env` back at the older release. This is needed because the deploy now switches them once a migration succeeds.

The README also says that the older release's `migrate` failing with "Can't locate revision" means the snapshot path is needed. The snapshot-restore item reuses the same recipe.

**Test:** in the Rollback section, the stop comes before the `up … --remove-orphans`, which comes before the `current` and `release.env` flip. The old `up -d --build` command without `--remove-orphans` is gone.

### WR-05: `link_pr` reports a missing or invisible PR as 502 `github_unavailable`

**Files modified:** `api/src/mcp_server/tools/github.py`, `api/src/core/errors.py`, `api/src/tests/test_mcp_github.py`, `ui/src/shared/api/getErrorCode.ts`, `ui/src/shared/api/getErrorCode.test.ts`, `CLAUDE.md`
**Commit:** 0e2557d
**Applied fix:**
- **The new code.** `link_pr` catches `GitHubNotFound` (404 or 410 from `GET /pulls/{n}`) and raises `NotFoundError("pr_not_found", …)`. The detail says GitHub has no such PR, or the server token cannot see that repository, and tells the caller to check the number. The tool docstring says not to retry.
- **Where the code is recorded.** `pr_not_found` is added to the 404 list in `errors.py`, to the UI copy map (and its test mirror) and to the CLAUDE.md GitHub codes.
- **No-token path unchanged.** Nothing is fetched and the minimal link is stored, as before.
- **REST paths.** None surfaces `GitHubNotFound`. The single-ticket and all-ticket resync skip PRs that answer 404. `branch_exists` and `repo_visible` return bool on 404. `list_open_pulls` errors are logged per repo. So no REST mapping was needed.
- **IN-07 is in the same commit.** The second session now takes `actor = await _actor(db)` instead of `db.get` plus `assert`.

**Tests:**
- 404 and 410 give `(code: pr_not_found)`, never `github_unavailable`, with exactly one request to GitHub and no link or event written.
- The existing GitHub-error matrix now expects `pr_not_found` for 404.
- The existing no-token tests still pass unchanged.

### WR-06: Any unexpected exception in the org invite loses the one-time temporary password

**Files modified:** `api/src/api/v1/users.py`, `api/src/tests/test_github_invite.py`
**Commit:** f1a5fd7
**Applied fix:**
- **`_invite` now never raises.** Any `Exception` from the optional invite gives `InviteResult(status="failed", reason="other")`, so `create_user` still returns 201 with the temporary password. `CancelledError` is a `BaseException`, so it still propagates.
- **Logging.** The log line names only the exception class, never its message.
- **Both paths.** The fix covers create and PATCH.

**Tests:** both cases below give 201, invite `failed/other`, the 16-character password present, the exception message absent from the log, and the account saved with its handle and `must_change_password`.
- `httpx.DecodingError`, a `RequestError` that is not a `TransportError`.
- A `RuntimeError` standing in for a bug in the runner.

A separate PATCH test checks that the handle stays saved.

### IN-02: The CI load-test step has no timeout

**Files modified:** `.github/workflows/ci.yml`, `api/src/tests/test_ci_contract.py`
**Commit:** fb8ac04
**Applied fix:** `timeout-minutes: 5` on the Load test step. The CI contract test asserts a bound between 1 and 10 minutes.

### IN-03, IN-04, IN-07

These were fixed inside the commits above:
- IN-03 and IN-04: b5f326e.
- IN-07: 0e2557d.

## Deferred (Info, or outside this lane's file scope)

- **IN-01:** the webhook answers 400 for a non-integer `Content-Length` before the HMAC check, which contradicts its docstring. It is harmless, and the fix needs a contract decision.
- **IN-05:** `migrate` receives `GITHUB_TOKEN`. The reviewer rated this acceptable as is.
- **IN-06:** `link_pr` previews spend the server token's quota. Fixing it needs a design choice: fetch only on confirm, or a per-user limiter.
- **IN-08:** `ResyncRequest.ticket` is typed `str`, so a JSON `42` gives `invalid_input`. Changing it touches the schema and the contract, so it needs an OpenAPI export plus codegen.
- **IN-09:** resync-all can outlive nginx's 60 s timeout. This was accepted as assumption U32.
- **WR-06, second half:** widening `GitHubClient._send` and `invite` to map `httpx.HTTPError`. That file (`api/src/integrations/github_client.py`) is outside this lane's scope, and the adapter fix already makes the invite path safe.
- **WR-01, side note:** `.env.example` still says "Empty refuses every delivery (503)". That stays true for local development, and the file is outside this lane's scope. The deploy docs now say an empty value cannot be deployed.
- **WR-05, side note:** `_docs/MCP-SETUP.md` (Russian) does not mention `pr_not_found` yet. It is outside the listed doc scope. `test_mcp_setup_doc.py` does not require it.
- **`cli.py github-reconcile`** still maps any `GitHubError` to its 502 code. Reconcile never surfaces `GitHubNotFound` in practice, and `cli.py` is out of scope.

---

_Fixed: 2026-11-08T08:45:21Z_
_Fixer: Claude (gsd-code-fixer, lane: surface)_
_Iteration: 1_
