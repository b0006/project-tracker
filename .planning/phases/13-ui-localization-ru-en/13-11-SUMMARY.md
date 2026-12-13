---
phase: 13-ui-localization-ru-en
plan: 11
subsystem: ui
tags: [react, i18n, github, antd, vitest]

requires:
  - phase: 13-ui-localization-ru-en
    provides: "i18n foundation — useLanguageContext()/translate()/TranslationKey, counted(), the ticket.* dev keys reused by PrRow, and the English-mock test pattern (plans 13-01 … 13-10)"
provides:
  - "Russian-by-default GitHub surface: PR badges/rows/tags, the invite-outcome alert, the GitHub page's status/jobs/deliveries/resync cards, the unmapped-accounts panel and the map/resync actions"
  - "github.* key group (174 keys) in en.ts/ru.ts"
  - "jobCopy(language) — the pure scheduled-job copy helper every job line reads"
affects: [13-remaining-plans, github-ui, ui-localization, verifier]

actuals:
  tokens: 23662
  tasks: 3
  commits: 4

tech-stack:
  added: []
  patterns:
    - "The JOB_COPY constant became jobCopy(language: Language = 'en') returning translated {job, name, schedule} rows; the widget barrel export moved with it"
    - "Pure sentence builders inside components (InviteOutcomeAlert's outcome/failureReason, ResyncCard's outcome, ResyncTicketButton's outcome) take a trailing language parameter and call translate()"
    - "counted(count, language, forms) for pull requests, messages, people, failed deliveries, unmapped accounts and checked tickets"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/GitHub/ui/PrBadge.tsx
    - ui/src/entities/GitHub/ui/PrRow.tsx
    - ui/src/entities/GitHub/ui/GitHubTags.tsx
    - ui/src/entities/GitHub/ui/InviteOutcomeAlert.tsx
    - ui/src/widgets/GitHubStatus/StatusCard.tsx
    - ui/src/widgets/GitHubStatus/DeliveriesCard.tsx
    - ui/src/widgets/GitHubStatus/JobsCard.tsx
    - ui/src/widgets/GitHubStatus/ResyncCard.tsx
    - ui/src/widgets/GitHubStatus/jobCopy.ts
    - ui/src/widgets/GitHubStatus/index.ts
    - ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx
    - ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx
    - ui/src/features/ResyncGitHub/ResyncAllButton.tsx
    - ui/src/features/ResyncGitHub/ResyncTicketButton.tsx
    - ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx
    - "…plus 7 test files (language-context mocks: GitHub.test.tsx, GitHubTags.test.tsx, GitHubPage.test.tsx, UnmappedAccountsPanel.test.tsx, ResyncGitHub.test.tsx, UserForm.test.tsx, UsersPage.test.tsx)"

key-decisions:
  - "Verdict/status codes shown as data stay verbatim everywhere: the raw pr.state/review/ci enum words inside the badge tooltip ('Most advanced: open. Review: approved. CI: none.'), webhook event names (pull_request.opened), job period keys, `run.status`, ticket status words in the resync toast (IN_REVIEW), backend names (resend/console/disabled), env keys (RESEND_API_KEY, GITHUB_HOOK_ID, DB_SCHEMA_REPO), the BLOCKED/WONTFIX/IDEA/DONE list inside the resync explanation, repo slugs, branch refs, commit shas and @logins"
  - "The tag aria sentences keep the original composition model (word + ', ' joins), so English output is byte-identical and Russian reads naturally: 'Пул-реквест: открыт, запрошены правки, CI падает'"
  - "PrRow reuses the existing ticket.devOpensGithub and ticket.devUnmappedTip keys (the Development panel already translated the same wording) instead of duplicating github.* keys"
  - "Server error toasts (errorMessage/getErrorCode map: github_unavailable, db_schema_off, rate_limited, unmapped_account_not_found, github_login_taken) stay on the shared English copy map — deferred item #1, plan 13-16 owns it"
  - "'last seen today/yesterday/Tue, Nov 3' day words and formatAge('4 s ago') stay English until the shared date-helper sweep (deferred item #2 → 13-16); only the 'last seen' wrapper translates"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: G1
    description: "GitHub entity badges, PR rows, tags and the invite-outcome alert are language-aware"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/entities/GitHub/GitHub.test.tsx + ui/src/entities/GitHub/ui/GitHubTags.test.tsx
        status: pass
    human_judgment: false
  - id: G2
    description: "The GitHub page's status/jobs/deliveries/resync cards (worker, webhook, token, queue, email, telegram, db-schema lines, job rows, delivery tags, resync result) read github.* keys; jobCopy is language-aware"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/pages/GitHubPage/GitHubPage.test.tsx
        status: pass
    human_judgment: false
  - id: G3
    description: "The unmapped-accounts panel, the map dialog/confirm and the three resync buttons are language-aware"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.test.tsx + ui/src/features/ResyncGitHub/ResyncGitHub.test.tsx
        status: pass
    human_judgment: false
  - id: G4
    description: "English output is byte-identical under `en` across the whole GitHub surface and every consumer (board, lists, ticket page, team views, users page)"
    requirement: L10N-02
    verification:
      - kind: integration
        ref: "full ui suite: vitest 168 files / 3399 tests pass; npx tsc -b clean; npm run lint clean"
        status: pass
    human_judgment: false
  - id: G5
    description: "Russian GitHub page renders correctly end-to-end in the browser (dense status lines wrap without overflow, the jobs card reads, the resync confirm looks right)"
    verification: []
    human_judgment: true
    rationale: "Line wrapping of longer Russian status copy inside the half-width cards and the live-region announcement wording are visual/aural judgments tests cannot make"

---

# Phase 13 Plan 11: GitHub Surface Localization Summary

**The whole GitHub surface — PR badges and rows, the seven GitHub tags, the invite-outcome alert, the status/jobs/deliveries/resync cards with the shared `jobCopy` helper, the unmapped-accounts panel and the map/resync actions — now reads Russian by default through a 174-key `github.*` group, with every English string byte-identical to before.**

## Performance

- **Duration:** ~23 min
- **Started:** 2026-12-13T11:17:24Z
- **Completed:** 2026-12-13T11:40:00Z
- **Tasks:** 3 / 3
- **Files modified:** 24 (incl. dictionaries and tests)

## Accomplishments

- New `github.*` key group (174 keys) in `en.ts`/`ru.ts`; `ru` covers every key (machine-checked parity + the typed-record compile).
- `PrBadge` aria sentence, tooltip and state words, `GitHubTags` (PrStateTag incl. the merge-elsewhere explanation, ReviewTag, CiTag, LinkedOnlyTag, RevertTag), `PrRow` (unmapped-author tooltip, new-tab title — reusing the existing `ticket.*` keys) and `InviteOutcomeAlert` (all three outcomes + the four reason lines) are language-aware.
- `jobCopy.ts` converted from a static `JOB_COPY` constant to the pure `jobCopy(language)` helper; all eight scheduled-job names and schedules translate, job ids never do.
- StatusCard: worker lines + the `Worker {state}` live region, webhook/token/sweep/queue/unmapped lines, the Email, Telegram and DB-schema lines with all nine error codes worded, schema source `with <path> at <sha> (<time>)`, and the reload buttons all read keys; backend names, env keys, commit shas and event names stay verbatim.
- DeliveriesCard (`Processed/Ignored/Queued/Failed` tags, empty state, reload), JobsCard (Off/Done/Running/Failed tags, the off-reason lines, `started {time}`, `attempt {n} of 3`), ResyncCard (explain paragraph, the counted `Checked {count}: {moved} moved…` result, recompute prefix, incomplete warning, close aria) localized.
- UnmappedAccountsPanel (title, helper, `last seen {day}` meta, no-match line, error+reload), MapGitHubAccount (toasts, the replace-handle confirm, button labels and all aria names) and the three resync buttons (confirm texts, `Not now`, toasts) localized.
- Verification: the plan's vitest targets, then the whole ui suite (168 files / 3399 tests), `npx tsc -b` and `npm --prefix ui run lint` all green.

## Task Commits

1. **Task 1: Translate the GitHub entity badges, rows and alerts** — `1f87374b` (feat)
2. **Task 2: Translate the GitHub page and status cards** — `02a50fcc` (feat)
3. **Task 3: Translate the unmapped accounts panel and the map/resync features** — `d5e6481e` (feat)
4. **Fixup: unused language destructures caught by `tsc -b`** — `ab2b4e94` (fix)

## Files Created/Modified

See frontmatter `key-files`. The dictionary pair carries the new `github.*` group appended after `docs.*`.

## Decisions Made

- The badge tooltip prints the raw enum words (`open`, `draft`, `none` fallback aside) because the original string interpolates `pr.state` directly; translating the code inside a code-shaped sentence would break the data/word boundary the plan enforces. `Review:`/`CI:` values DO translate (they were already UI words via the maps), and `none` got a real word key.
- Visible tag words and their lowercase aria forms are separate keys (`github.reviewTagNeeded` 'Review needed' / `github.reviewWordNeeded` 'review needed') instead of runtime `.toLowerCase()`, which would mangle Russian capitals unpredictably per locale rule.
- `github.resyncSchema`/`github.cardResync` RU uses the team's established 'Ресинк' loanword; 'сопоставить' matches the existing `ticket.devUnmappedTip` wording for map actions.
- GitHubPage.tsx itself has no translatable copy (the 'GitHub' title is the verbatim product name, the org is data), so it stayed untouched; its test got the mock as planned.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `UserForm.test.tsx` renders the localized `InviteOutcomeAlert` and had no language mock**
- **Found during:** Task 1 (GitHub entity)
- **Issue:** `UserForm` (create-user reveal) renders `InviteOutcomeAlert`; the file had no `@/shared/lib/language` mock, so after Task 1 its two invite-alert tests crashed with "useLanguageContext must be used within a LanguageProvider". Not in the plan's file list.
- **Fix:** Added the standard English language-context mock to `ui/src/features/UserForm/UserForm.test.tsx`.
- **Verification:** full suite green (3399 tests).
- **Committed in:** `1f87374b`

**2. [Rule 3 - Blocking] The widget barrel exported the now-dead `JOB_COPY` constant**
- **Found during:** Task 2 (status cards)
- **Issue:** The plan requires `jobCopy` to take a language parameter, which retires the `JOB_COPY` constant — but `widgets/GitHubStatus/index.ts` (not in the plan's file list) re-exported it, breaking the build until updated.
- **Fix:** Barrel now exports `jobCopy` instead. No external consumers existed (repo-wide grep).
- **Verification:** `npx tsc -b` clean; GitHubPage suite green.
- **Committed in:** `02a50fcc`

**3. [Rule 3 - Blocking] `UsersPage.test.tsx` renders the localized unmapped panel and map controls**
- **Found during:** Task 3 (unmapped panel + resync features)
- **Issue:** UsersPage mounts `UnmappedAccountsPanel` (with rows in two tests); without a mock the localized panel/map controls would throw. The file is not in the plan's list.
- **Fix:** Added the standard English language-context mock.
- **Verification:** UsersPage, UnmappedAccountsPanel and ResyncGitHub suites green.
- **Committed in:** `d5e6481e`

**4. [Rule 1 - Nit caught by gate] Two unused `language` destructures**
- **Found during:** final verification (`npx tsc -b`)
- **Issue:** `StatusCard` and `UnmappedRow` destructured `language` they no longer use (sub-components own their hooks).
- **Fix:** dropped both; committed separately as `ab2b4e94`.

---

**Total deviations:** 4 (three Rule-3 mocks/barrel required by the language-context rule the plan itself establishes, one compile nit).
**Impact on plan:** no scope creep — the added files are exactly where the plan's own surfaces render or re-export; all English output verified unchanged by the full suite.

## Issues Encountered

- None blocking. `en`/`ru` key parity was checked per edit group (174 = 174, Compare-Object clean) before relying on the typed-record compile.

## Known Stubs

None — every added key is wired at a live call site; no placeholders or TODOs were introduced.

## Deferred (already owned elsewhere, unchanged by this plan)

- Error-toast copy (`github_unavailable`, `db_schema_off`, `rate_limited`, `unmapped_account_not_found`, `github_login_taken`) — deferred item #1 → plan 13-16.
- `formatTeamDay` day words and `formatAge` units inside translated sentences — deferred item #2 → plan 13-16.

## Threat Flags

None — UI copy only; no new endpoints, auth paths, storage or schema changes (matches the plan's threat model).

## Self-Check: PASSED

- Files verified present: `ui/src/widgets/GitHubStatus/jobCopy.ts`, `ui/src/widgets/GitHubStatus/index.ts`, `ui/src/widgets/GitHubStatus/StatusCard.tsx`, `ui/src/widgets/GitHubStatus/DeliveriesCard.tsx`, `ui/src/widgets/GitHubStatus/JobsCard.tsx`, `ui/src/widgets/GitHubStatus/ResyncCard.tsx`, `ui/src/entities/GitHub/ui/PrBadge.tsx`, `ui/src/entities/GitHub/ui/PrRow.tsx`, `ui/src/entities/GitHub/ui/GitHubTags.tsx`, `ui/src/entities/GitHub/ui/InviteOutcomeAlert.tsx`, `ui/src/widgets/UnmappedAccountsPanel/UnmappedAccountsPanel.tsx`, `ui/src/features/MapGitHubAccount/MapGitHubAccount.tsx`, `ui/src/features/ResyncGitHub/ResyncAllButton.tsx`, `ui/src/features/ResyncGitHub/ResyncTicketButton.tsx`, `ui/src/features/ResyncGitHub/ResyncSchemaButton.tsx`, `ui/src/shared/lib/i18n/en.ts`, `ui/src/shared/lib/i18n/ru.ts`
- Commits verified ancestors of HEAD: `1f87374b`, `02a50fcc`, `d5e6481e`, `ab2b4e94`
