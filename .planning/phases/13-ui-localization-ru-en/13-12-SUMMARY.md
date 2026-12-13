---
phase: 13-ui-localization-ru-en
plan: 12
subsystem: ui
tags: [i18n, react, antd, users-page, vitest]

requires:
  - phase: 13-ui-localization-ru-en (plans 13-01…13-11)
    provides: the shared/lib/language context, translate()/TranslationKey dictionaries, the en-pinned test mock pattern, profile.*/password.*/timeZone.* key groups
provides:
  - users.* key group (~100 keys) covering the Users page, row actions, admin modals, create-account form, role tags and the login message
  - RoleTag and buildLoginMessage are language-aware; every Users-surface component reads copy through t()/translate()
affects: [13-16 shared sweep (OneTimeSecret defaults, errorMessage map, zone/date helpers), UAT of the Users surface in Russian]

actuals:
  tokens: 16700    # chars/4 over the realized diff (66,819 chars, measured 242e16cf..4f5b311d)
  tasks: 3
  commits: 3       # measured from the plan ledger (242e16cf..4f5b311d)

plan_head_before: 242e16cf7d470d8605fe212c778cdb0e0cde54ef
plan_head_after: 4f5b311df5f7954cf20734d4877f3e219b60a89c

tech-stack:
  added: []
  patterns:
    - "Component pattern (useLanguageContext t()) applied to the whole Users surface"
    - "Pure-helper pattern: buildLoginMessage gained a trailing language: Language = 'en' parameter"
    - "Error-code → copy maps keep English code keys; only the values translate (SIGNIN_LINK_ERRORS)"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/User/ui/RoleTag/RoleTag.tsx
    - ui/src/entities/User/lib/loginMessage.ts
    - ui/src/pages/UsersPage/UsersPage.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.tsx
    - ui/src/features/UserAdminActions/ContactDetailsModal.tsx
    - ui/src/features/UserAdminActions/GitHubHandleModal.tsx
    - ui/src/features/UserAdminActions/SignInLinkReveal.tsx
    - ui/src/features/UserAdminActions/TimeZoneModal.tsx
    - ui/src/features/UserForm/UserForm.tsx
    - ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx
    - ui/src/features/UserAdminActions/UserAdminActions.store.test.tsx

key-decisions:
  - "Russian role display words follow the dictionary majority: лид / сублид / участник (en stays lead / sub-lead / member byte-identical)"
  - "Field labels and validation reused from profile.*/password.*/timeZone.* where wording is identical (Username, Email, Telegram, Current password, Time zone, Team default, temporary password, zone list failure)"
  - "OneTimeSecret stays untouched (shared, plan 13-16); its callers now pass every copy prop translated so the reveals are fully RU even before the shared sweep"
  - "TimeZoneModal now renders t('timeZone.zoneListFailed') instead of the entity's ZONE_LIST_FAILED constant (identical wording; the entity constant itself belongs to its later sweep)"

patterns-established:
  - "Admin modals in features/UserAdminActions pass OneTimeSecret all copy props (label, warning, copy labels) instead of relying on its English defaults"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "User role tag (lead/sub-lead/member) and the lead's login-message text are language-aware"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx (4 tests, en-pinned)
        status: pass
      - kind: unit
        ref: ui/src/pages/SettingsPage/SettingsPage.test.tsx + ui/src/widgets/Header/Header.test.tsx + ui/widgets AppShell suite render RoleTag through the en mock
        status: pass
    human_judgment: true
    rationale: "Tests pin language to en and assert exact English; the Russian tag words (лид/сублид/участник) are verified by a person only"
  - id: D2
    description: "Users page table, header, alerts, tooltips, footnotes and the row-actions menu/confirms/toasts read Russian under ru and English under en"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/pages/UsersPage/UsersPage.test.tsx (45 tests, en-pinned)
        status: pass
      - kind: unit
        ref: ui/src/features/UserAdminActions/UserAdminActions.test.tsx + UserAdminActions.store.test.tsx (en-pinned)
        status: pass
    human_judgment: true
    rationale: "English-asserting tests only pin the en side; Russian wording of the Users page needs human eyes"
  - id: D3
    description: "Create-account form and the four admin modals (contacts, GitHub handle, sign-in link reveal, time zone) are localized, including the one-time reveal copy"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: ui/src/features/UserForm/UserForm.test.tsx (en-pinned)
        status: pass
      - kind: automated_ui
        ref: "npm --prefix ui test — full suite 168 files / 3399 tests passed; npx tsc -b and npm --prefix ui run lint clean"
        status: pass
    human_judgment: true
    rationale: "Russian rendering (wording, numeral/gender forms in confirms and toasts) is a human visual check; tests pin en"
  - id: D4
    description: "Login-message semantics unchanged: same fields revealed for the same flows, no account-existence or secret leakage in any message; error code keys stay English identifiers"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/features/UserAdminActions/UserAdminActions.test.tsx sign-in-link refusal cases (account_deactivated / system_user / forbidden)
        status: pass
    human_judgment: false

metrics:
  duration: 25min
  completed: 2026-12-13
status: complete
---

# Phase 13 Plan 12: Users Surface Localization (RU/EN) Summary

**The whole Users surface — role tags, login message, Users page table/alerts, row-action confirms and reveals, the create-account form and the four lead admin modals — now reads Russian by default and English on switch, with a new ~100-key `users.*` group and English copy byte-identical under `en`.**

## Performance

- **Duration:** ~25 min (11:45:09Z → 12:07:41Z plus verification)
- **Tasks:** 3/3
- **Files modified:** 13

## Accomplishments

- **Task 1 — User entity:** `RoleTag` renders `users.roleLead/roleSubLead/roleMember` via `t()`; `buildLoginMessage` gained the trailing `language: Language = 'en'` parameter and routes its three prose lines through `translate()`; role/username/app-name/URL/password values stay verbatim.
- **Task 2 — Users page + row actions:** page title, column headers, the `(you)`/`Registered themselves on {when}` lines, unconfirmed/linked/temp-password/active/deactivated tags and tooltips, the GitHub `· not seen yet` note, load/refresh error alerts, the onboarding alert, the system-account footnote and registration-link footnote are all `users.*`; every `UserAdminActions` confirm, ok/cancel label, toast, the reset reveal and the last-lead tooltip are translated, and the `account_deactivated` sign-in-link override keeps its English code key with translated copy.
- **Task 3 — form + modals:** `UserForm` (labels, extras, validation messages, the created-account reveal incl. the login-message copy button), `ContactDetailsModal`, `GitHubHandleModal`, `SignInLinkReveal` and `TimeZoneModal` localized; emails, Telegram handles, GitHub logins, sign-in URLs, IANA zone names, example placeholders and the one-time secrets themselves are never translated.
- Key reuse kept the dictionaries flat of duplicates: `profile.*` field labels/validation, `password.temporaryPassword`, `timeZone.teamDefault*`/`teamTime*`/`zoneListFailed` were reused verbatim; `OneTimeSecret` (shared, plan 13-16's sweep) is untouched but every caller now passes all copy props translated.
- Semantics safety honored on the login paths: messages reveal exactly what they revealed before (same flows, same fields), unknown refusals keep identical server-code mapping, no token or existence leaks introduced.

## Task Commits

1. **Task 1: Translate the User entity role tag and login message** — `ae415342` (feat)
2. **Task 2: Translate the Users page and its row actions** — `21352996` (feat)
3. **Task 3: Translate the create-user form and the admin modals** — `4f5b311d` (feat)

## Files Created/Modified

- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — new `users.*` group (role tag, login message, page, row actions, form/modals; 149 lines each)
- `ui/src/entities/User/ui/RoleTag/RoleTag.tsx` — t()-driven role words
- `ui/src/entities/User/lib/loginMessage.ts` — trailing `language` param, prose via translate()
- `ui/src/pages/UsersPage/UsersPage.tsx` — full page localized
- `ui/src/features/UserAdminActions/UserAdminActions.tsx` — menu/confirms/toasts/reveal localized; passes `language` to `buildLoginMessage`
- `ui/src/features/UserAdminActions/{ContactDetailsModal,GitHubHandleModal,SignInLinkReveal,TimeZoneModal}.tsx` — localized
- `ui/src/features/UserForm/UserForm.tsx` — form + reveal localized
- `ui/src/entities/User/ui/RoleTag/RoleTag.test.tsx` — language-context mock added
- `ui/src/features/UserAdminActions/UserAdminActions.store.test.tsx` — language-context mock added

## Decisions Made

- Russian role words **лид / сублид / участник** — matches the ru dictionary majority (`ticketAction.assignOthersHint` 'лид или сублид') over the minority 'лидер'.
- `users.zonePurpose` keeps the original `{name}'s … use this zone. Team deadlines stay on {team}.` shape and feeds `{team}` from the existing `timeZone.teamTime`/`teamTimeDefault` keys, so the zone-label table (deferred item #2, plan 13-16) stays the single source.
- `SIGNIN_LINK_ERRORS` became a `(language) => Record<code, copy>` factory — codes remain English identifiers, only values translate.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added the language-context mock to `UserAdminActions.store.test.tsx`**
- **Found during:** Task 2 (Translate the Users page and its row actions)
- **Issue:** the store test renders `UserAdminActions` (which now calls `useLanguageContext`) without a provider or mock — the hook throws outside the provider; the file was not in the plan's file list
- **Fix:** added the standard en-pinned `vi.mock('@/shared/lib/language', …)` block used by every other suite in this phase
- **Verification:** `UserAdminActions.store.test.tsx` passes (included in the 139/139 and full-suite runs)
- **Committed in:** `21352996` (Task 2 commit)

**2. [Rule 2 - Missing Critical] Full OneTimeSecret copy props from both reveals**
- **Found during:** Task 2/3 (reset + create reveals)
- **Issue:** `OneTimeSecret`'s English defaults (`Copy password`, `Password copied`, its copy-failed line) would have stayed untranslated under `ru` since the component itself is 13-16's sweep
- **Fix:** callers pass `copyLabel`/`copiedMessage`/`copyFailedMessage` from `users.*` keys, so the reveals are fully localized now; the shared component is untouched
- **Verification:** en assertions unchanged; full suite green
- **Committed in:** `21352996`, `4f5b311d`

---

**Total deviations:** 2 auto-fixed (1 blocking test mock, 1 missing copy wiring)
**Impact on plan:** both keep the phase's Russian-by-default promise without touching 13-16's owned files; no scope creep.

## Issues Encountered

- None beyond the deviations above. `npm --prefix ui test` under PowerShell needed the exit code read via `$LASTEXITCODE` (stderr noise from jsdom "Not implemented" lines), otherwise clean.

## Verification (all run post-plan)

- `npm --prefix ui test -- src/entities/User/ui/RoleTag/RoleTag.test.tsx src/entities/User/model/selectors.test.ts` → 18/18
- `npm --prefix ui test -- src/pages/UsersPage/UsersPage.test.tsx src/features/UserAdminActions/UserAdminActions.test.tsx …store.test.tsx` → 139/139
- `npm --prefix ui test -- src/features/UserForm/UserForm.test.tsx` (+ the Users suites re-run) → 160/160
- `npx tsc -b` (ui) → exit 0
- `npm --prefix ui run lint` → exit 0
- Full UI suite → **168 files, 3399 tests passed**, exit 0

## User Setup Required

None — UI copy only.

## Next Phase Readiness

- The Users surface joins the phase's human UAT list (Russian rendering of role tags, confirms and the one-time reveals).
- Plan 13-16 still owns: `errorMessage`/`getErrorCode` copy, `OneTimeSecret` internals, `ZONE_LIST_FAILED`/`contactRules` constants, weekday/month/zone-name tables — this plan avoided duplicating them via key reuse.
- No stubs introduced; no threat surface added (UI copy only, per plan threat model).

---

## Self-Check: PASSED

All 12 claimed files exist; task commits `ae415342`, `21352996`, `4f5b311d` verified ancestors of HEAD; measured plan commits from ledger `242e16cf..HEAD` = 3.

---

*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
