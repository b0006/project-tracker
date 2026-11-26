---
phase: 12-pr-digest
plan: 04
subsystem: telegram, github
tags: [telegram, pr-digest, selection, rendering, utf16, tracer]
status: complete

requires:
  - phase: 12-pr-digest
    provides: "12-02: core/pr_digest (PrRow, Recipient, Selection, select, org_pr_url), integrations/pr_digest_format.render, pr_digest_service.run, pr_digest_helpers; 12-03: review_state and ready_at in the store"
provides:
  - "core/pr_digest: INCLUDE_BOTS = False, is_own (id first, else login ignoring case), age_label (<1h / Nh / Nd), waiting_since, tags_of (draft, merged, closed, waiting for review), the TAG_* constants"
  - "select: own and bot PRs left out of both sections; New ordered by gh_created_at then id, Waiting by ready_at or gh_created_at then id; waiting_ids counts the recipient's waiting PRs (New ones included); seq still covers excluded PRs"
  - "integrations/pr_digest_format: SECTION_MAX 10, TITLE_MAX 100, LOGIN_MAX 39, header_text, more_line (plain), HEADING_NEW / HEADING_WAITING; rows with an escaped age and tags; rows added in turns while the visible UTF-16 text fits the budget"
  - "api/src/tests/test_pr_digest_content.py: the content tracer through the job and one send, and the login-only lead"
  - "api/src/tests/test_pr_digest.py (18 tests) and test_pr_digest_format.py (9 tests): the pure rules and the text"
affects: [12-05, 12-06, 12-07]

actuals:
  tokens: 10000
  tasks: 2
  commits: 2
plan_head_before: 818ca87eeb2f8375311ec1ca27c07dd64f2a1620
plan_head_after: c367d476f80c150d2f098e961db75051c41c1705

tech-stack:
  added: []
  patterns:
    - "a budget-fitted message is built by trying one more row at a time against the whole rendered message (headings and overflow lines included), never by cutting the HTML"
    - "every age, tag and count in the HTML goes through esc (the `<1h` age holds a `<`)"

key-files:
  created:
    - api/src/tests/test_pr_digest_content.py
    - api/src/tests/test_pr_digest.py
    - api/src/tests/test_pr_digest_format.py
  modified:
    - api/src/core/pr_digest.py
    - api/src/integrations/pr_digest_format.py

key-decisions:
  - "The header's waiting count is len(waiting_ids), and waiting_ids now holds only the waiting PRs the recipient may see (own and bot PRs left out). The plan's tracer header (`3 new · 2 waiting`) needs this. The 12-02 baseline still commits every waiting PR, which is a harmless superset"
  - "Ownership follows review_requests_for: the numeric id decides when both the recipient and the PR author have one, and the login (ignoring case) decides otherwise. A PR whose stored author id is missing falls back to the login even for an id-bound lead"
  - "A repo that is not a plain repo of the org is shown in full (`owner/name#n`, escaped) with no link, so it never looks like an org repo. Org repos show their short name, linked"
  - "When the budget is tight the two sections take turns adding rows, so a full New section never hides the whole review queue. A row that does not fit stops its section, so no shorter later row is shown out of order"
  - "Only open drafts get the `draft` tag; a merged or closed PR gets `merged` or `closed`"

patterns-established:
  - "pure digest tests build PrRow and Selection directly and pass org, now and budget in; no database, no settings"

requirements-completed: []

coverage:
  - id: D1
    description: "The lead's digest lists New (A waiting, D draft, H merged; in creation order) and Waiting (E, 2d) and leaves out the lead's own PR, a bot's PR, an approved and a changes-requested PR; repo#number links to the org PR URL"
    requirement: PRD-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_content.py#test_tracer_the_digest_lists_new_and_waiting_under_the_leads_rules"
        status: pass
  - id: D2
    description: "A lead bound by login only gets their own digest that leaves out their PR (login matched ignoring case); an id-bound lead keeps a PR by a namesake login with another id"
    requirement: PRD-02
    verification:
      - kind: integration
        ref: "api/src/tests/test_pr_digest_content.py#test_a_lead_bound_by_login_only_gets_their_own_digest_without_their_prs"
        status: pass
  - id: D3
    description: "The trigger matrix, the committed seq and since, closed or draft PRs never waiting, ownership, bots both ways with INCLUDE_BOTS, ordering, tags, ages and org links"
    requirement: PRD-02
    verification:
      - kind: unit
        ref: "api/src/tests/test_pr_digest.py"
        status: pass
  - id: D4
    description: "Hostile titles, logins and repos are neutralised (escaped, @ and word-start / made full-width, controls dropped); only org PR URLs are links; titles cut on words before escaping; 10 rows a section and a plain overflow line; astral titles fit the default and the minimum budget in UTF-16 units; tags balanced"
    requirement: PRD-03
    verification:
      - kind: unit
        ref: "api/src/tests/test_pr_digest_format.py"
        status: pass

duration: 5min
completed: 2026-11-25
---

# Phase 12 Plan 04: Digest content Summary

**The lead's hourly PR digest now lists the team's new PRs and the whole review queue, with ages and `draft` / `merged` / `waiting for review` tags. It leaves out the lead's own PRs and bot PRs, links only to real org PRs, and always fits one Telegram message (10 rows a section, a plain `…and N more`, and a UTF-16 budget).**

## Performance

- **Duration:** about 5 min
- **Tasks:** 2 (a tracer, then a TDD task)
- **Files:** 2 modified, 3 created

## Accomplishments

- `core/pr_digest.py` holds the whole selection rule. It covers own PRs (`is_own`), bots (`INCLUDE_BOTS = False`), tags, ages (`age_label`, `waiting_since`) and the order of both sections. It also fixes what the header counts as waiting.
- `integrations/pr_digest_format.py` renders rows as `repo#number title — author (age) · tag`, with the age escaped (`&lt;1h`). It caps each section at 10 rows and then adds a plain `…and N more` with no link. Rows are added only while the visible text, overflow lines included, stays within `TELEGRAM_TEXT_BUDGET` in UTF-16 units. Repos outside the org are shown in full with no link.
- End to end, through the worker tick and the fake Bot API, the lead gets `PR digest · 3 new · 2 waiting for review` with exactly the expected rows. A second lead bound by login only gets their own digest.
- 27 pure tests cover the trigger, ownership, bots, ages, hostile text, foreign repos, caps and both budgets.

## Task Commits

1. **Task 1: Tracer, the lead's digest lists New and Waiting under the lead's rules** - `ac7720ee` (feat)
2. **Task 2: The selection and the renderer hold under every edge** - `c367d476` (test)

## Files Created/Modified

- `api/src/core/pr_digest.py`: `INCLUDE_BOTS`, `is_own`, `age_label`, `waiting_since`, `tags_of`, and the own/bot exclusions and ordering in `select`
- `api/src/integrations/pr_digest_format.py`: caps, the overflow line, the budget loop, escaped ages, and org-only links
- `api/src/tests/test_pr_digest_content.py`: the tracer and the login-only lead, through the job
- `api/src/tests/test_pr_digest.py`: the pure selection rules
- `api/src/tests/test_pr_digest_format.py`: the pure text rules

## Decisions Made

See `key-decisions` in the frontmatter. The most important one is the header count: `waiting_ids` now holds only the waiting PRs this recipient may see, which makes `2 waiting` correct when the lead's own PR and a bot's PR also wait.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The `<1h` age would have broken the HTML message**
- **Found during:** Task 1
- **Issue:** A raw `<1h` inside Telegram HTML is an unclosed tag. Telegram would refuse the message, and `visible_text` would have miscounted it.
- **Fix:** The age goes through `esc`, and the tests assert `(&lt;1h)`.
- **Files modified:** `api/src/integrations/pr_digest_format.py`
- **Commit:** `ac7720ee`

**2. [Plan inconsistency] F and G in the tracer are opened before the subscription began**
- **Found during:** Task 1
- **Issue:** The behavior says F (approved) and G (changes requested) were "created after the baseline", but it also expects `3 new` (A, D, H). Under D-02's own rule, F and G would then be New too.
- **Fix:** F and G are first stored after the baseline but opened earlier (yesterday). They are not New, and their review state keeps them out of Waiting. This is the plan's "an old PR first stored now is never New" case, and the test still shows they are absent from both sections.
- **Files modified:** `api/src/tests/test_pr_digest_content.py`
- **Commit:** `ac7720ee`

**3. [Orchestrator rule] STATE.md and ROADMAP.md updated**
- The plan's executor rules say not to edit them, but the orchestrator's success criteria for this run ask for both, so I followed the orchestrator (the same as 12-03).

## TDD Gate Compliance

Task 2 was `tdd="true"`. Task 1's tracer had already put the rules in place, so the pure tests had no implementation left to drive. The only failure on the first run was an off-by-one in one test's line indices, and I fixed the test, not the code. All 27 tests now lock the rules as regressions, and Task 2 is one `test(12-04)` commit with no GREEN commit after it.

## Issues Encountered

None beyond the deviations above.

## Verification

- `pytest -q src/tests/test_pr_digest_content.py src/tests/test_pr_digest_job.py`: 7 passed. The 12-02 tracer is still green.
- `pytest -q src/tests/test_pr_digest.py src/tests/test_pr_digest_format.py src/tests/test_pr_digest_content.py src/tests/test_layering.py`: 1128 passed.
- `pytest -q src/tests -k "pr_digest or layering or github_pr_store"`: 1163 passed.
- `ruff check` and `ruff format --check` (0.17.2, `* 2.py` excluded) are clean.
- `git diff --exit-code 87149fd2 -- api/openapi.json ui/src/shared/api/generated` prints nothing.
- Both pure modules stay within the import allow-lists: `core/pr_digest.py` imports `__future__`, `re`, `dataclasses` and `datetime`. `integrations/pr_digest_format.py` imports `__future__`, `dataclasses`, `datetime`, `core.pr_digest`, `telegram_cards` and `telegram_format`.

## Next Phase Readiness

12-05 can lock the two modules' import allow-lists as they stand. `pr_digest_service.run` is unchanged, so 12-05's state machine work starts from 12-02's version of it.

## Self-Check: PASSED

- FOUND: api/src/core/pr_digest.py, api/src/integrations/pr_digest_format.py, api/src/tests/test_pr_digest_content.py, api/src/tests/test_pr_digest.py, api/src/tests/test_pr_digest_format.py
- FOUND: ac7720ee, c367d476 (both ancestors of HEAD)
