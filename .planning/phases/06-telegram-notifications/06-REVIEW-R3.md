---
phase: 06-telegram-notifications
lane: all
round: 3
reviewed: 2026-11-09T23:45:00Z
depth: standard
diff_base: 042932f
files_reviewed: 29
files_reviewed_list:
  - .env.example
  - CHANGELOG.md
  - CLAUDE.md
  - _docs/MCP-SETUP.md
  - api/src/api/v1/reports.py
  - api/src/cli.py
  - api/src/core/config.py
  - api/src/mcp_server/tools/reports.py
  - api/src/schemas/report.py
  - api/src/services/telegram_outbox_service.py
  - api/src/services/user_service.py
  - api/src/tests/test_cli.py
  - api/src/tests/test_deploy_worker.py
  - api/src/tests/test_mcp_reports.py
  - api/src/tests/test_settings_guard.py
  - api/src/tests/test_telegram_outbox.py
  - api/src/tests/test_telegram_post.py
  - api/src/tests/test_telegram_secrets.py
  - api/src/worker/telegram_outbox.py
  - deploy/README.md
  - docs/ARCHITECTURE.md
  - docs/adr/0022-telegram-notifications.md
  - ui/src/features/PostTeamReport/PostTeamReport.test.tsx
  - ui/src/features/PostTeamReport/PostTeamReportModal.tsx
  - ui/src/pages/TeamReportPage/TeamReportPage.test.tsx
  - ui/src/shared/api/getErrorCode.test.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/lib/linkExpiry.test.ts
  - ui/src/shared/lib/linkExpiry.ts
context_read:
  - api/src/services/telegram_service.py (bind, unbind, migrate, bot-removed, token issue)
  - api/src/worker/jobs.py (prune by created_at), api/src/services/telegram_service.py status_counts
  - ui/src/features/PostTeamReport/PostTeamReportButton.tsx, ui/src/pages/TeamReportPage/TeamReportPage.tsx
  - ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx, ui/src/features/ConnectTelegram/ConnectTelegram.tsx
  - .planning/phases/06-telegram-notifications/06-15-SUMMARY.md (the R2 ui WR-03 leftover filter)
findings:
  critical: 0
  high: 0
  warning: 0
  info: 6
  total: 6
  necessity: 0
status: issues_found
---

# Phase 6: Code Review Report, round 3 (one lane, everything)

**Reviewed:** 2026-11-09
**Depth:** standard
**Files Reviewed:** 29. This is the round 2 fix diff `042932f..HEAD -- . ':!.planning' ':!ui/src/shared/api/generated' ':!api/openapi.json'`, read in full-file context. I also traced into the callers and callees named under `context_read`.
**Status:** issues_found (Info only)

## Summary

Every R2 Warning (backend WR-01..03, ui/docs WR-01..03) is fixed in the code paths it named. Every Info that was assigned is fixed or has a recorded decision. The one deferral, R2 ui IN-05, is justified (R3-IN-05 covers where it is tracked). I found no Critical, High or Warning regression. The six findings below are all Info.

**Checks I ran in this worktree.** There is no `api/.env`, and I read no env file.
- `pytest` on the seven touched backend test files (`test_cli`, `test_deploy_worker`, `test_mcp_reports`, `test_settings_guard`, `test_telegram_outbox`, `test_telegram_post`, `test_telegram_secrets`): **242 passed** in 59 s.
- `vitest` on PostTeamReport, TeamReportPage, getErrorCode, linkExpiry, ConnectTelegram and ConnectTeamChat: **6 files, 211 passed**.
- `ruff check` and `ruff format --check` on the touched python: clean. `eslint` on the touched UI slices: clean.
- The 06-15 leftover filter (R2 ui WR-03): on this branch it prints 15 Telegram lines, the same as the total "ADR 0022" hit count, and against `origin/main` it prints nothing.
- The leak-check `PIPESTATUS` idiom under bash, sh and zsh (R3-IN-04).

**Regression hunt: the areas the brief named.**

- **`binding_gen` on preview and confirm, REST and MCP.** It is clean.
  - Both adapters pass `binding_gen` into the same service, and both previews return it (`reports.py:155`, `mcp_server/tools/reports.py:264`).
  - The check order is the documented one, and every check runs before any write (`telegram_outbox_service.py:801-827`): 422 `text_sha256_required`, 422 `binding_gen_required` (`None` only, so 0 is valid), 409 `team_chat_broken`, 409 `team_chat_changed` (extra `binding_gen`, detail without the title), 409 `report_changed`, then 409 `already_posted`.
  - I traced every writer of `team_chat_id`/`team_thread_id` (`telegram_service.py:437-443, 757-763, 782`). Every bind, rebind (also a new topic) and unbind goes through `_end_binding`, which bumps the generation. Only the supergroup migration keeps it, and that is the same audience. So no path changes the destination without changing `binding_gen`.
  - The sessions use BEGIN IMMEDIATE, so a poll-side bind cannot slip in between the check and the insert.
  - MCP has no `ge=0`, but a negative value only yields `team_chat_changed`.
- **Posting order by `created_at`.** It is clean.
  - The claim orders by `min(created_at), min(id)` over `pending`/`sending` rows only (`:1045`). Sent rows keep their old stamp and do not pull a half-sent posting forward. A re-post re-stamps only the rows it really re-queues (`:873`).
  - Within a posting, parts still go strictly in part order (`_earlier_parts_done`).
  - The values are consistent for SQLite text ordering: both the Core insert and the ORM update bind the same aware-UTC `now` through the same column type.
- **Side effects of the re-stamp.** I checked four:
  - `posted.posted_at` and the `already_posted` detail use part 1's stamp, which is documented (ARCHITECTURE flow 4, CLAUDE.md).
  - `status_counts.failed_24h` counts by `created_at`, so a re-posted part that fails again is counted once more, which is correct.
  - The prune job (`jobs.py:116-118`) deletes finished rows by `created_at`. A re-posted part now outlives part 1 by up to 7 days. I traced this: it removes a duplicate case instead of adding one. Before, a re-post 6 days in was pruned with the original, so a later confirm re-sent part 1. Now the surviving part keeps `already_posted` true.
  - `_expire_team_parts` keys on `not_before`, which the re-post also resets.
- **`record_team_part` same-binding (R2-IN-01).** It is clean. A stale `migrated` puts the row back `pending`, and the next claim's `_fail_other_generations` fails it `chat_changed` (test `test_a_stale_answer_never_breaks_or_moves_a_same_chat_rebind`).
- **The digest render-failure path.** It is correct: rows end `failed` `render` with their bodies nulled, the step goes on to the next chat, and `CancelledError` is not swallowed. One doc nit: R3-IN-03.
- **The leak-check recipe.** It is correct in bash. `exit "${PIPESTATUS[0]}"` inside the substitution carries docker's own status, so a failed or missing docker prints `LOGS FAILED (not a pass)`, whether pasted or run as a script (tests). One portability nit: R3-IN-04.
- **Link expiry from receipt.** The deadline always lies in [receipt + TTL − 30 s, receipt + TTL]. Both callers compute it once, from a fresh mutation response, and `issue_link_token` always issues a fresh token. One display regression: R3-IN-02.
- **The post modal's 409 handling.** It is clean apart from R3-IN-01.
  - `report_changed` and `team_chat_changed` both keep the modal open, set `refreshing`, and fetch the same week again. `team_chat_changed` also refetches the Team chat line.
  - OK is disabled through `okButtonProps` and guarded in `confirm()` until the re-keyed modal mounts. The page keeps `teamChat.data` during the refetch, so the button and its modal never unmount mid-refresh.
  - A refresh that fails closes the modal.
- **Docs vs code.** CLAUDE.md, ARCHITECTURE flows 3-4, ADR 0022, MCP-SETUP (Russian), the runbook, `.env.example` and CHANGELOG all match the code on these points:
  - the check order and the new codes and extras;
  - the confirm-order rule and the `posted_at` side effect;
  - the detail that never names the chat;
  - the "may already be in" wording;
  - `OUTBOX_STEP_DEADLINE_SECONDS` 0..28;
  - the `telegram-test` quiet-hours wording;
  - the expiry/hold wording in the 401 and Rotate lines;
  - the checked env-edit line for the GitHub keys.

  The one mismatch is R3-IN-03.

Necessity was assessed with `necessity-review.md`. Nothing qualified:
- `binding_gen_required` guards a trust boundary.
- The `refreshing` early return in `confirm()` backs up the disabled button against a press that lands before the re-render.
- The kept `asyncio.shield` is deliberate defense in depth, which the rubric's negative space excludes.

## Narrative Findings (AI reviewer)

## Info

### R3-IN-01: Cancel during the post-409 refresh does not stick: the refreshed preview reopens the modal by itself

**File:** `ui/src/features/PostTeamReport/PostTeamReportButton.tsx:66-73`, `:125-127`; `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:163-170`, `:192-197`
**Evidence:**
- After a 409 `report_changed` or `team_chat_changed`, the modal sets `refreshing` (OK off) and calls `onReportChanged()`, which runs `start(preview.data.cycle_key)`.
- Cancel stays live: `confirmLoading` is already false after the `finally`, and `onCancel={onClose}` only runs `setOpen(false)`.
- When the refresh lands, `start` runs `setPreview(...)` and then `setOpen(true)` unconditionally (`:72-73`). Nothing records that the lead closed the modal in the meantime.

The R1 `report_changed` path had the same shape. R2 extends it to `team_chat_changed`, and the new `refreshing` state makes Cancel the only live control during the refresh.
**Failure scenario:** The lead presses Post and gets "The team chat changed since the preview. Review it again." They press Cancel to look at the Team chat line, which is refetching. A moment later the modal pops back open with the new chat's preview. Nothing is posted without a new press, so this is a UX defect, not a mis-post.
**Fix:** Make the refresh reopen the modal only if it is still open:
```ts
const start = async (cycle: string = cycleKey, refresh = false) => {
  ...
  setPreview((p) => ({ round: (p?.round ?? 0) + 1, data }))
  setOpen((wasOpen) => (refresh ? wasOpen : true))
```
Pass `refresh = true` from `onReportChanged`. Add a test: 409, then Cancel, then the refresh resolves, and no dialog is shown.

### R3-IN-02: The team-chat modal still prints the server's `expires_at`, while its timer now runs from receipt, so on a skewed clock the copy and the behaviour disagree

**File:** `ui/src/features/ConnectTeamChat/ConnectTeamChatModal.tsx:422` (copy) vs `:198-199` (deadline); `ui/src/shared/lib/linkExpiry.ts:18-27`
**Evidence:**
- The R2 ui WR-02 fix makes the deadline `receipt + TTL − 30 s` whenever the server's remaining time is outside [TTL − 30 s, TTL].
- The modal still says "The link and the command work once, until {formatTimestamp(bind.expiresAt)}", which is the server instant rendered on the browser clock.
- Before R2, for skews under 30 minutes the deadline was the server instant, so the two agreed.
**Failure scenario:**
- A lead's laptop runs 25 minutes fast. The modal shows "until 12:30" while the laptop clock reads 12:25. The lead rushes, or assumes the link is about to die. The modal then keeps offering the link until 12:54:30 laptop time: the copy says it is expired, the UI says it is live.
- With the clock 25 minutes slow, the copy promises the link until 12:30 (the laptop reads 11:35), but the modal drops it at 12:04:30 laptop time.

The link itself works as the timer says, so the copy is the only wrong part.
**Fix:** Derive the shown time from the deadline the timer uses, for example `until {formatTimestamp(new Date(bind.deadline).toISOString())}`. Or drop the clock time and say "for 30 minutes", as `ConnectTelegram.tsx:382, 431` already do. Then remove `expiresAt` from the `bind` state if nothing else reads it.

### R3-IN-03: A digest that fails to render logs two WARNINGs, but ARCHITECTURE says it logs one

**File:** `api/src/worker/telegram_outbox.py:157` and `:281-283`; `docs/ARCHITECTURE.md:236`
**Evidence:**
- `_render_and_send` logs `telegram: DM to user <id> not rendered: <Class>` and returns `TgResult("permanent", "render")`.
- Back in `send_step`, `permanent` is not `ok`, not a hold and not `forbidden`, so it falls through to `log.warning("telegram: DM to user %s not sent: %s (%s)", …)`, a second WARNING: `… not sent: render (permanent)`.
- ARCHITECTURE says it "logs one WARNING `telegram: DM to user <id> not rendered: <Class>`".
- The inserted clause also leaves that sentence reading "…(review round 2 IN-07) (one line per notice, …", two parentheticals back to back.

The runbook line (`deploy/README.md:345`) makes no "one" claim and is fine.
**Failure scenario:** An operator counting render failures by grepping `not rendered` gets the right number. One who reads the doc and counts WARNINGs gets twice that. A future edit that "dedupes" logs against the doc may drop the wrong line.
**Fix:** Either skip the generic line for this case (`if result.error == "render": continue` before the `not sent` warning, since `permanent` is in `_NEXT_CHAT` anyway), or change the doc to "logs `… not rendered: <Class>` (and the usual `… not sent: render (permanent)`)". Repair the double parenthetical at the same time.

### R3-IN-04: The leak check relies on bash's `PIPESTATUS`, and under zsh a failed `logs` call is read as a pass again

**File:** `deploy/README.md:290-291`
**Evidence:** `n=$($DCL logs --no-color "$c" 2>&1 | grep -cF -f "$k"; exit "${PIPESTATUS[0]}")`. I checked the idiom on this machine:
- bash: `FAILED`, correct.
- sh: `FAILED` (a "bad substitution" error, which fails safe).
- zsh: `pass n=0`, because zsh's array is `pipestatus`, so `exit ""` exits 0.

The runbook defines the box shell as root over `ssh` on the Ubuntu droplet, which is bash, so production is unaffected today. The `test_deploy_worker` tests run it under bash only.
**Failure scenario:** Someone runs the block from a zsh root shell, for example after `chsh` or from a future zsh-default image. With a broken `current` symlink it prints `worker: 0` … `redacted: 0`, which is the vacuous pass R2 ui WR-01 set out to remove.
**Fix:** Take docker's status without bash arrays, which also keeps the count off the error text:
```bash
for c in worker api migrate; do
  if out=$($DCL logs --no-color "$c" 2>/dev/null); then printf '%s: %s\n' "$c" "$(printf '%s\n' "$out" | grep -cF -f "$k")"
  else printf '%s: LOGS FAILED (not a pass)\n' "$c"; fi
done
```
Alternatively, state "bash only" next to the block and add a zsh run to the test, expecting `LOGS FAILED`.

### R3-IN-05: The R2 ui IN-05 deferral is justified, but its follow-up is recorded only in the planning disposition, and the modal copy stays false on a re-post

**File:** `ui/src/features/PostTeamReport/PostTeamReportModal.tsx:204` and `:190` (`okText`); `docs/ARCHITECTURE.md:343` (Known gaps); `.planning/phases/06-telegram-notifications/06-REVIEW-R1-DISPOSITION.md:326`
**Evidence:**
- The deferral reason holds. The preview carries no `resend_parts`/`sent_parts`, so the UI cannot tell which parts a re-post will send (`post_team_report` re-queues only `_known_missing` rows, `telegram_outbox_service.py:861-876`).
- But `git grep resend_parts` finds the follow-up only in two `.planning` review files. There is nothing in ARCHITECTURE "Known gaps", `.planning/todos/` or the ADR.
- After a partial failure, the modal still says "This is exactly what the chat gets, in N messages" and labels OK "Post N messages", while the server sends a subset, from the stored split, which can differ from the shown one after a `TELEGRAM_TEXT_BUDGET` change.
**Failure scenario:** After the merge, the planning folder is archived (`/gsd-cleanup`), and the follow-up disappears with it. A lead whose part 2 of 3 failed sees "Post 3 messages", presses it, and the chat gets 2 messages. They may then think part 1 is missing and repost by rebinding, which duplicates part 1.
**Fix:** Add a Known-gaps bullet in ARCHITECTURE: "Telegram: a re-post's preview shows every part, but only the parts that surely did not arrive are sent (needs `resend_parts` in the preview)". Or file it under `.planning/todos/pending/`. Optionally soften the copy until then: when `posted` is null and an earlier posting exists, there is no flag for that today, so this also needs the API field.

### R3-IN-06: The "may already be in" detail is ungrammatical for more than one part, and it is the text MCP agents read verbatim

**File:** `api/src/services/telegram_outbox_service.py:837-843`
**Evidence:** `listed = ", ".join(...)` followed by `f"part {listed} may not have arrived and is never sent again."` produces "part 2, 3 may not have arrived and is never sent again." The UI builds its own copy (`listParts`/`unknownPartsNote`, "Messages 2 and 3 … aren't sent again"), so only REST `detail` readers and MCP see this text. The test covers only the single-part case (`test_telegram_post.py:461-465`).
**Failure scenario:** This is cosmetic. An agent relays "part 2, 3 … is never sent again" to the lead, which reads as a typo in a message about possible data loss.
**Fix:** `noun, verb = ("part", "is") if len(unknown) == 1 else ("parts", "are")`, with "2 and 3" joining as the UI does. Add a two-part case to the test.

## R2 finding → status

| R2 finding | Status | Evidence |
|---|---|---|
| backend WR-01 (confirm not bound to the previewed chat) | verified fixed | `binding_gen` in the preview (`:794`), required on the confirm (`:806-810`), 409 `team_chat_changed` before any write (`:816-821`); REST `schemas/report.py:133`, MCP `tools/reports.py:205`; every destination change bumps the gen (`telegram_service.py:437`); tests REST `test_a_confirm_needs_the_previews_binding_and_refuses_a_chat_bound_since`, MCP `test_post_team_report_refuses_a_chat_bound_after_the_preview` |
| backend WR-02 (re-post of an older posting jumps in) | verified fixed | `created_at = now` on re-queued rows (`:873`); claim `ORDER BY min(created_at), min(id)` (`:1045`); the regression test fails against `min(id)` ordering (it would send P1 2/3 at T0+25 s). Side effects are traced in the Summary and are benign |
| backend WR-03 (raw chat title in the MCP error) | verified fixed | the detail names "the team chat" (`:831-845`), the title only in the extras; MCP tests assert the title is absent from `ToolError` |
| backend IN-01 (record compares chat only) | verified fixed | `same_binding` (`:1150-1153`) guards the move and the broken marker; parametrized test |
| backend IN-02 (`le=55`) | verified fixed | `config.py:203` `le=28`; test ties it to `STEP_BUDGETS_MAX_SECONDS - ge` |
| backend IN-03 (`not_a_group` unreachable) | note only, accepted | no change needed |
| backend IN-04 (shield) | kept as defense in depth, docstrings corrected | `worker/telegram_outbox.py:40-44`, `:216-220` |
| backend IN-05 (timing-dependent test) | verified fixed | `send_step` called directly with a 1.5 s budget; asserts row states and send starts on the step clock, with no wall-clock bound |
| backend IN-06 (unknown-only stated as fact) | verified fixed | "may already be in" detail and `unknown_parts` extra; UI `unsure` Alert. Grammar: R3-IN-06 |
| backend IN-07 (digest outside the guard) | verified fixed | `_render_and_send` (`worker/telegram_outbox.py:145-159`); test `test_a_digest_that_fails_to_render_fails_its_rows_and_the_next_chat_goes`. Doc nit: R3-IN-03 |
| backend IN-08 (reset leaves the team chat bound) | decision recorded | comment `user_service.py:378-380`; ADR 0022 sentence (a84be51) |
| backend IN-09 (`telegram-test` reason) | verified fixed | `cli.py:182-187` (`quiet_end(due - 1 µs) == due`); 4-case parametrized test; runbook wording matches |
| ui WR-01 (leak check vacuous pass) | verified fixed (in bash) | no `release.env` gate, own `DCL`, `PIPESTATUS` status per count; 4 tests (failing and missing docker, script and pasted). zsh nit: R3-IN-04 |
| ui WR-02 (`linkDeadline` trusts skew) | verified fixed | `linkExpiry.ts:23-27` window [TTL − 30 s, TTL]; 25-minute-fast test. Display nit: R3-IN-02 |
| ui WR-03 (leftover filter hides Telegram lines) | verified fixed | exact Lane B phrases blanked per occurrence; reran: 15 of 15 hits printed on this branch, nothing on `origin/main` |
| ui IN-01 (CLAUDE.md confirm body) | verified fixed | `CLAUDE.md:39` `{cycle, confirm, text_sha256, binding_gen}` |
| ui IN-02 (401 hold / rotate vs expiry) | verified fixed | `deploy/README.md:337`, `:356` |
| ui IN-03 (BSD-sed probe on the runner's PATH) | verified fixed | `RECIPE_PATH` used for the probe and `shutil.which` |
| ui IN-04 (stale OK live during refresh) | verified fixed | `refreshing` state; test proves the stale OK is disabled and a click sends nothing. Residual Cancel behaviour: R3-IN-01 |
| ui IN-05 (button counts every part on a re-post) | deferral justified (cross-lane: needs an API field) | not tracked outside `.planning`: R3-IN-05 |
| ui IN-06 (rebind between preview and confirm) | covered by backend WR-01 and the UI wiring | `PostTeamReportModal.tsx:143`, `:163-170`; test `409 team_chat_changed keeps the modal open…` |
| ui IN-07 (GitHub hand edits without the settings check) | verified fixed | `deploy/README.md:67` checked env-edit line; the four GitHub sentences point at it; tests forbid an unchecked recreate in prose |

---

_Reviewed: 2026-11-09_
_Reviewer: Claude (gsd-code-reviewer), round 3_
_Depth: standard_
