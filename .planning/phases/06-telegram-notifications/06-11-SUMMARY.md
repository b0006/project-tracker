---
phase: 06-telegram-notifications
plan: 11
subsystem: api
status: complete
tags: [telegram, team-report, outbox, worker, splitter, rest, openapi, codegen, tdd]

requires:
  - phase: 06-07
    provides: "telegram_format (esc, u16, visible_text), telegram_outbox_service (CLAIM_LEASE, BACKOFF, MAX_ATTEMPTS, claim_next_dm, record_dm), worker/telegram_outbox.send_step"
  - phase: 06-08
    provides: "telegram_state team binding (team_chat_id, team_thread_id, team_chat_title, team_last_error = broken), GET /telegram/team-chat, LEAD_ONLY_REST_UNCONFIGURED"
  - phase: 06-09
    provides: "recover_expired_leases (DM only), the in-memory _hold_until, SendResult.retry_after, test helpers (_fresh_process_state, seed_state, tick, FakeBotApi answer_all/raises)"
provides:
  - "REST (lead only): POST /api/v1/reports/team/telegram {cycle, confirm} (post_team_report_telegram); generated hook usePostTeamReportTelegramMutation"
  - "schemas: TeamTelegramPostRequest {cycle, confirm}, TelegramPartPreview {text, chars}, PostedInfo {posted_at, posted_by}, TeamTelegramPostResponse {applied, cycle_key, chat_title, parts, submitted, expected, posted, queued}"
  - "report_service.TeamReport.header and .blocks (team_text == render_team_text(header, blocks))"
  - "telegram_format: Line, RenderedPart, split_report(header, blocks, budget), cut_line(line, room), render(parts), SECTION_HEADS"
  - "telegram_outbox_service: post_team_report, TeamPostView, TeamPartPreview, PostedInfo, team_post_key, claim_next_team_part, TeamPartClaim, record_team_part, TEAM_PART_GAP (3 s), PREVIOUS_PART_FAILED, UNKNOWN_OUTCOME, TEAM_FORBIDDEN ('http_403'); recover_expired_leases now also fails expired team parts; SendResult.migrate_to"
  - "worker/telegram_outbox: each send unit tries a team part first (message_thread_id for a topic), then a DM; _send, _hold, _team_message, _NEXT_TEAM_UNIT"
  - "error codes: 409 already_posted (extras posted_at ISO, posted_by name), 409 team_chat_not_bound, 422 nothing_to_post, 503 telegram_unavailable"
  - "dedupe: post_key r:CYCLE:SHA256(team_text), part key post_key:K"
affects: [06-12, 06-13, 06-14, 06-15]

tech-stack:
  added: []
  patterns:
    - "The splitter takes the structured report (header + member blocks) and never re-parses team_text (A9); lines are cut as plain text before escaping, so no tag or entity can be cut"
    - "The (K/N) reserve is sized to the part count by re-splitting with more digits when the count outgrows it"
    - "Team parts are strictly ordered per posting (a part is claimable only when every earlier part is sent) and globally gapped (TEAM_PART_GAP since the last sent team part); with a fixed tick `now` that means one part per tick"
    - "A final failure of a team part fails the rest of its posting (previous_part_failed); the lead's repost re-queues exactly the failed parts (A15)"

key-files:
  created:
    - api/src/tests/test_telegram_post.py
  modified:
    - api/src/integrations/telegram_format.py
    - api/src/services/report_service.py
    - api/src/services/telegram_outbox_service.py
    - api/src/worker/telegram_outbox.py
    - api/src/api/v1/reports.py
    - api/src/schemas/report.py
    - api/src/schemas/__init__.py
    - api/src/tests/test_telegram_format.py
    - api/src/tests/test_telegram_secrets.py
    - api/src/tests/test_authz_matrix.py
    - api/openapi.json
    - ui/src/shared/api/generated/trackerApi.ts

key-decisions:
  - "Order of checks in post_team_report: require_lead, then 503 telegram_unavailable, then 409 team_chat_not_bound, then the cycle (team_report), then 422 nothing_to_post; the preview runs the same checks and writes nothing"
  - "`posted` (preview and 409) is the first part's created_at and the poster's display name, and only while no part of that posting failed; a pending posting counts as posted"
  - "The confirm response also carries the parts and `posted` (additive to the plan's {applied, queued, chat_title}), so the UI can show the Posted line without a second call"
  - "A repost after a failure re-queues only the failed parts (body re-rendered, attempts 0, not_before now, last_error cleared, posted_by = the reposting lead); `queued` is that count"
  - "Nothing is claimed while the team chat is unbound or broken (team_last_error set); queued parts wait for the lead to bind again, and then go to the chat bound at that moment"
  - "A 403 sets team_last_error = 'http_403' (the plan's code; the 06-09 hand-off suggested BOT_REMOVED, the UI shows the same broken copy for any value), only if the state still names the chat the part went to"
  - "A migrated answer moves team_chat_id only when the state still names the claimed chat, returns the attempt and leaves the part due now; the send loop goes on, so the part reaches the new id in the same tick"
  - "A long line fills what the open part has left before it is cut (unless less than a quarter of a part is left), and a block too long for any part fills the open part line by line; a block that fits a part of its own still starts a new part"
  - "The section heads are repeated in telegram_format (the module imports nothing from the app); a test pins them to report_format's"

requirements-completed: [TG-03, TG-04]

coverage:
  - id: D1
    description: "Tracer: a lead previews the team report (one part equal to team_text, UTF-16 count, chat title, 2/2, no ids), confirms (queued 1, posted by the lead), and one tick posts it to the bound topic (message_thread_id 55, HTML, visible text equals the preview, row sent, body nulled)"
    requirement: TG-03
    verification:
      - kind: automated_integration
        ref: "api/src/tests/test_telegram_post.py#test_tracer_preview_then_post_reaches_the_topic"
        status: pass
    human_judgment: false
  - id: D2
    description: "Splitter: Copy and Post agree; short report one bold-headed part; block boundaries, then lines, then a space or a code point (emoji whole); no blocks no parts; 2000 seeded hostile reports within the budget with visible text equal to the preview, balanced tags, no cut entity and every line in order; 100+ parts stay within the budget"
    requirement: TG-03
    verification:
      - kind: automated_unit
        ref: "api/src/tests/test_telegram_format.py -k split (13 tests)"
        status: pass
    human_judgment: false
  - id: D3
    description: "Refusals and duplicates: 409 already_posted with posted_at/posted_by and the preview's posted; a changed text posts again; member 403 first, 503, 409 team_chat_not_bound, 422 nothing_to_post; authz matrix row"
    requirement: TG-03
    verification:
      - kind: automated_integration
        ref: "api/src/tests/test_telegram_post.py#test_confirm_twice_is_already_posted_and_the_preview_says_so, #test_a_new_submission_changes_the_text_and_may_be_posted_again, #test_refusals_come_in_order_and_a_member_is_refused_first; api/src/tests/test_authz_matrix.py -k team/telegram"
        status: pass
    human_judgment: false
  - id: D4
    description: "Ordering and failures: three parts in order at least 3 s apart; a backing-off part holds the rest; no quiet hours at 23:30 MSK; chat read at claim; 403 breaks the chat and fails the rest, repost re-queues and they go after a rebind; supergroup upgrade resends at once; read timeout and expired lease fail unknown_outcome; 429 holds and returns the attempt; permanent 400 fails the rest"
    requirement: TG-04
    verification:
      - kind: automated_integration
        ref: "api/src/tests/test_telegram_post.py (14 tests)"
        status: pass
    human_judgment: false
  - id: D5
    description: "The post flow (preview, confirm, a 500 then an ok) logs no bot token"
    requirement: TG-04
    verification:
      - kind: automated_integration
        ref: "api/src/tests/test_telegram_secrets.py#test_the_team_post_flow_never_logs_the_token"
        status: pass
    human_judgment: false
  - id: D6
    description: "A 4000-character Cyrillic part is accepted by the real Bot API (A11: the length is UTF-16 units of the visible text)"
    requirement: TG-03
    verification: []
    human_judgment: true
    rationale: "Needs the live bot and a real group; the tests use the fake Bot API. The UAT probe of A11."

duration: 21min
completed: 2026-11-09

actuals:
  tokens: 21400
  tasks: 3
  commits: 5
plan_head_before: a2d0865479365b3f482e8233c64af0af64e300cc
plan_head_after: 1f01af9bbe1282ad42f426a39b202ea074c698f0
---

# Phase 6 Plan 11: Posting the team report to Telegram Summary

**`POST /reports/team/telegram` previews the team report as the exact messages the chat will get. With `confirm` it queues them as ordered `team_report` parts. The worker posts the parts to the bound chat and topic, at least 3 s apart, with the chat read at claim time and no quiet hours. The text is exactly `team_text`. It is split by a property-tested splitter on member blocks, then lines, then inside a line, and every failure leaves a state the lead can see and act on instead of a silent duplicate.**

## Performance
- **Duration:** about 21 min
- **Started:** 2026-11-09T04:49:47Z
- **Completed:** 2026-11-09T05:10:39Z
- **Tasks:** 3 of 3
- **Files:** 13 (1 created, 12 modified)

## Accomplishments
- **REST (lead only, `require_lead` first in the service):** `POST /api/v1/reports/team/telegram {cycle, confirm}`.
  - The preview writes nothing. It returns each part as plain text with its UTF-16 count, the cycle key, the chat title and `submitted/expected`. It adds `posted {posted_at, posted_by}` when this exact text is already posted for the week.
  - The confirm queues one `team_report` row per part (`post_key` `r:CYCLE:SHA256`, `dedupe_key` `post_key:K`, due now) and returns `applied`, `queued`, the parts and `posted`.
  - Refusals: 409 `already_posted` (body adds `posted_at` and `posted_by`), 409 `team_chat_not_bound`, 422 `nothing_to_post` and 503 `telegram_unavailable`. A member gets 403 before any of them. No chat or topic id is ever in a response.
- **Copy and Post agree (D-21, A9):** `TeamReport` gains `header` and `blocks`, `team_text` is byte-identical, and the splitter takes the structure, never a re-parse.
- **Splitter (`telegram_format`):** `split_report` / `cut_line` / `render`.
  - The header, member lines and section heads are bold; every line is escaped.
  - Parts after the first start with "(K/N)".
  - Splits fall on member blocks first, then lines, then a space past half the room, else a code point.
  - A long line fills what the open message has left.
  - The numbering reserve grows past 99 parts.
- **Sender:** each worker unit tries a team part before a DM.
  - A part is claimable only when every earlier part of its posting is `sent`, and only 3 s after the last sent team part. Quiet hours never apply.
  - The chat and topic come from `telegram_state` at the claim. Nothing goes while the chat is unbound or broken.
  - Outcomes (D-12 team side, A7, A8):
    - `ok`: sent.
    - 403: failed, with the rest `previous_part_failed` and the chat broken (`http_403`).
    - Supergroup upgrade: the binding moves and the part is resent in the same tick.
    - Read timeout or expired lease: `unknown_outcome` with the rest, never resent.
    - 429 / 401: the shared hold, with the attempt returned.
    - Other 400: failed with the rest.
    - 5xx: backoff, then failed with the rest.
  - A repost after a failure re-queues exactly the failed parts (A15).

## Task Commits
1. **Task 1 (tracer):** preview, confirm, team sender, route, authz row, contract. `50f7ff7` (feat)
2. **Task 2 (TDD):** RED `abcf621` (test), GREEN `1095afe` (feat)
3. **Task 3 (TDD):** RED `8bbf674` (test), GREEN `1f01af9` (feat)

**Plan metadata:** the docs(06-11) commit that adds this file.

## Tracer feedback gate
Task 1's `<verify>` is automated only. It was green before expansion:
- the four test files and the full suite (3122 passed);
- ruff check and format;
- export + codegen (`usePostTeamReportTelegramMutation` count 1);
- the UI build.

So I expanded with no checkpoint.

## TDD Gate Compliance
- **Task 2 RED `abcf621`:** 5 of 13 failed for real reasons. Two were the 2-part expectations for a 4500-character line and a no-space emoji line (the Pattern 7 prototype flushes before cutting, which gives a header-only message). Three were fuzz seeds that produced 100+ parts, where "(10/138)" pushed a part to 501 units at budget 500, a real bug. GREEN `1095afe`: 13/13.
- **Task 3 RED `8bbf674`:** 7 of 19 failed for the intended reasons: no 409, no team outcomes, an attempt not returned, no team lease recovery. The 12 that passed (order, gap, night, claim-time chat, refusals, the secrets flow) were already built by the Task 1 tracer, as the plan intended. GREEN `1f01af9`: 19/19.
- REFACTOR: none needed.

## Test counts
- Full api suite: **3149 passed, 3 deselected** (base 3117): 3122 after Task 1 (+5), 3135 after Task 2 (+13), 3149 after Task 3 (+14). The 8 warnings are the pre-existing `uq_users_telegram_lower` reflection warnings.
- `test_telegram_post.py`: 14 functions. `test_telegram_format.py -k split`: 13 (the fuzz is 4 seeds x 500 cases = 2000 reports). `test_telegram_secrets.py`: +1. `test_authz_matrix.py`: +2 cases. `test_forced_change.py` covers the new route automatically.
- Acceptance:
  - The path is in `openapi.json`, both `TeamReport` fields and all three format functions exist, and `-k tracer` gives 1 passed.
  - `-k split` gives 13 passed, and `random.Random(` is present.
  - `def test_` count is 14, the three codes and `TEAM_PART_GAP` are present.
- Plan verification:
  - The contract re-export plus codegen gives a clean `git diff --exit-code`.
  - Ruff is clean.
  - The load test (`-m load`, the real worker) gives 3 passed.
  - The UI build is green. Vitest was not run: no UI source changed, only the generated client.
- Alembic: untouched (no migration).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The "(99/99)" reserve overflowed at 100+ parts**
- **Found during:** Task 2 (the fuzz).
- **Issue:** With the fixed reserve, a report that splits into 100 or more parts has prefixes like "(10/138)". These pushed parts past the budget.
- **Fix:** `split_report` re-splits with a wider reserve until the part count fits it.
- **Commit:** `1095afe`.

**2. [Rule 1 - Bug] A long line made a header-only message**
- **Found during:** Task 2.
- **Issue:** The prototype flushed the open part before a block that fits no part. A 4500-character line therefore became three messages, the first holding only the header.
- **Fix:** Such a block now fills the open part line by line. An over-long line is cut to fill what the open part has left, unless less than a quarter of a part is left.
- **Commit:** `1095afe`.

**3. [Rule 2 - Correctness] No sending to a broken or unbound chat; guarded state writes**
- `claim_next_team_part` claims nothing while `team_chat_id` is null or `team_last_error` is set. Queued parts wait for a rebind (the plan's "sent after the lead rebinds").
- The 403 and migrate state writes happen only when the state still names the claimed chat, so a rebind that lands mid-send is never overwritten.
- **Commit:** `50f7ff7` / `1f01af9`.

**4. Additive response fields**
- The confirm response also carries `parts` and `posted`.
- The schema names follow the plan (`PostedInfo`). The service uses its own dataclasses (`TeamPostView`, `TeamPartPreview`, `PostedInfo`).

**5. The section heads are repeated in `telegram_format`**
- The layering test allows that module only the standard library.
- `test_split_section_heads_match_the_report_format` pins the copy to `report_format`'s.

**6. The worker's lease log line changed**
- It now reads "telegram: N rows recovered from an expired lease", because it counts team parts too.
- It was "N DM rows back from an expired lease", as listed in the 06-09 SUMMARY.

**Total deviations:** 2 bugs fixed, 1 correctness guard, 3 notes. **Impact:** none on scope. The contract is the plan's, with additive fields.

## Threat Flags
None beyond the plan's threat model.
- **T-06-30:** `require_lead` comes first. The authz matrix and the refusal test show that a member gets 403 even with Telegram off and no chat.
- **T-06-31:** preview by default, explicit confirm, 409 `already_posted`, ordered parts with a 3 s gap, `unknown_outcome` instead of a resend, and `posted_by` recorded.
- **T-06-32:** every line is escaped and the only tags are `b`. The fuzz asserts that the visible text equals the preview and that tags are balanced.
- **T-06-SC:** nothing was installed.

## Known Stubs
None.

## Hand-offs for later plans
- **06-12 (MCP `post_team_report`):**
  - Call `telegram_outbox_service.post_team_report(db, actor=user, cycle_ref=cycle, confirm=confirm)` after `_actor(db)`, then commit.
  - Wrap each `view.parts[i].text` in `untrusted()`.
  - The `already_posted` `detail` already names the time (UTC) and the poster, because MCP shows only `detail`.
  - `TeamPostView` has `applied`, `cycle_key`, `chat_title`, `submitted`, `expected`, `parts` (`text`, `chars`), `posted` (`posted_at`, `posted_by`) and `queued`.
- **06-13 (Post to team chat UI):**
  - The 409 body carries `posted_at` (ISO with offset) and `posted_by` (a name, or null).
  - The preview's `posted` is the after-reload state.
  - After a repost of a failed posting, `queued` is the number of re-queued parts, which can be less than `parts.length`.
  - The confirm returns `posted` for the Posted line.
  - The server accepts a confirm while the chat is broken: the parts wait for a rebind. The UI disables Post in that state anyway.
- **06-14 / 06-15 (docs, runbook, ADR):**
  - New log lines: "telegram: team report part K/N sent", "telegram: team report part K/N not sent: CODE (OUTCOME)", and "telegram: N rows recovered from an expired lease" (replaces the 06-09 wording).
  - `team_last_error` is `http_403` after a refused part and `bot_removed` after the bot leaves.
  - CLAUDE.md's "The tracker never posts the report" needs rewording, and so does the `team_report` MCP tool docstring. The `GET /reports/team` docstring is already updated.
  - Document the dedupe keys.
- **Open, not done here:**
  - Parts queued before the lead disconnects the team chat stay pending and go to the next chat bound, because the chat is read at claim, by design. A stale-posting guard, such as failing pending parts on unbind, would be a `telegram_service.unbind_team_chat` change.
  - If `TELEGRAM_TEXT_BUDGET` changes between a failed posting and its repost, only the failed parts that still exist in the new split are re-queued.
- **UAT:** the A11 probe: post a ~4000-Cyrillic-character part through the dev bot.

## Issues Encountered
None blocking.

## User Setup Required
None. Every test runs on the fake Bot API.

## Next Phase Readiness
06-12 (MCP tool) and 06-13 (the button) are thin adapters over `post_team_report`, which is ready.

---
*Phase: 06-telegram-notifications*
*Completed: 2026-11-09*

## Self-Check: PASSED
- FOUND: api/src/tests/test_telegram_post.py and this SUMMARY. The service, format, worker, route, schemas, openapi.json and generated client are modified.
- FOUND: 50f7ff7, abcf621, 1095afe, 8bbf674, 1f01af9 are ancestors of HEAD. `a2d0865..1f01af9` is 5 commits, measured.
- Re-run before writing: post + format + secrets 41 passed; `-k split` 13; `-k tracer` 1; authz `-k team/telegram` 2. Full suite 3149 passed. Ruff clean. Contract diff clean. Load test 3 passed.
- STATE.md, ROADMAP.md and REQUIREMENTS.md untouched (lane rule).
