---
phase: 13-ui-localization-ru-en
plan: 14
subsystem: ui
tags: [i18n, react, antd, auth, vitest]

requires:
  - phase: 13-ui-localization-ru-en (plans 13-01…13-13)
    provides: the shared/lib/language context, translate()/TranslationKey dictionaries, the en-pinned test mock pattern, profile.*/password.*/timeZone.*/header.* key groups
provides:
  - auth.* key group (87 keys) covering the login page (credentials + email-link + code), the sign-in link page, registration, verify-email, the forced-change page chrome and the account banners
  - every auth-surface component now has t()/language in scope, so the 13-16 error-copy sweep only threads the shared errorMessage map
affects: [13-16 shared sweep (errorMessage map, orphaned entity copy constants), UAT of the auth pages in Russian]

actuals:
  tokens: 17170    # chars/4 over the realized diff (68,680 chars, measured ff32199a..8ba65481)
  tasks: 3
  commits: 3       # measured from the plan ledger (ff32199a..HEAD)

plan_head_before: ff32199ad4cc5006bda7989943025e7588d3aa4c
plan_head_after: 8ba65481396015b12c928f94de1cbe3954410b83

tech-stack:
  added: []
  patterns:
    - "Component pattern (useLanguageContext t()) applied to the whole auth surface, public pages included — the provider wraps the app, so /login, /signin/link, /group12 and /verify-email read the localStorage language like any other page"
    - "Module-level copy tables (LOGOUT_BANNER, EMAIL_STEP_COPY, CODE_STEP_INVALID, GITHUB_EXTRA) became key tables / in-component t() calls so the dictionary stays the single source"
    - "The hedged sent-line is split into auth.sentHedgedBefore/sentHedgedAfter around the <Text strong> email, keeping one identical answer for an existing and a missing address in both languages (D-07)"

key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/pages/LoginPage/LoginPage.tsx
    - ui/src/features/AuthByCredentials/LoginForm.tsx
    - ui/src/features/AuthByEmailLink/ConsumeLink.tsx
    - ui/src/features/AuthByEmailLink/EmailLinkSteps.tsx
    - ui/src/pages/SignInLinkPage/SignInLinkPage.tsx
    - ui/src/pages/RegisterPage/RegisterPage.tsx
    - ui/src/features/RegisterAccount/RegisterForm.tsx
    - ui/src/pages/VerifyEmailPage/VerifyEmailPage.tsx
    - ui/src/features/VerifyEmail/ConfirmEmail.tsx
    - ui/src/features/VerifyEmail/ResendConfirmationButton.tsx
    - ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx
    - ui/src/widgets/AccountBanners/AccountBanners.tsx
    - ui/src/pages/LoginPage/LoginPage.test.tsx
    - ui/src/pages/LoginPage/LoginPage.emailLink.test.tsx
    - ui/src/pages/SignInLinkPage/SignInLinkPage.test.tsx
    - ui/src/pages/VerifyEmailPage/VerifyEmailPage.test.tsx
    - ui/src/features/VerifyEmail/ResendConfirmationButton.test.tsx
    - ui/src/widgets/AccountBanners/AccountBanners.test.tsx

key-decisions:
  - "Shared wording reused instead of duplicated: profile.email/emailInvalid/telegram/telegramInvalid/username/usernameRequired/displayNameMax/timeZone (labels and validation lines), password.mismatch (the register confirm rule), timeZone.teamDefault/teamDefaultWithOffset/teamTime/teamTimeDefault/zoneListFailed (the zone field), header.logOut (the page's Log out) — all byte-identical to the literals they replace; only page-specific copy got new auth.* keys"
  - "The RegisterForm's module constants EMAIL_INVALID/TELEGRAM_INVALID/ZONE_LIST_FAILED call sites became t('profile.emailInvalid')/t('profile.telegramInvalid')/t('timeZone.zoneListFailed'); the constants themselves (entities/User contactRules, entities/TimeZone) are untouched and now have no auth-surface consumers — their removal is the 13-16 sweep's call, like the GENERATED_TAG_TOOLTIP case in the deferred ledger"
  - "toLoginError/loginMessage stay code-driven: every server-code refusal (invalid_credentials, rate_limited, network, invalid_link, registration_unavailable, the field refusals) still renders through the shared errorMessage() map — deferred item #1, plan 13-16 owns it; only the deactivated pair, which was inline copy in LoginForm and the logout banner, became auth.deactivatedTitle/Body"
  - "Data never translated: the 6-digit code, emails, GitHub logins and the org name inside auth.githubExtra, sign-in/confirm link URLs, APP_NAME (passed as the {app}/{app} params in auth.joinTitle/pressToConfirm/passwordSetToast), user usernames (auth.loggedInAs {username}), and every error CODE"
  - "The OTP digit names read t('auth.codeDigitAria', { n, total }) inside the labeling effect with [t] in deps, so a language switch relabels the six boxes"

requirements-completed: [L10N-02, L10N-03, L10N-04]

coverage:
  - id: D1
    description: "The login card (username/email + password, logout banners, forgot-password/lead-link hint) and the sign-in link page read Russian under ru and English under en"
    requirement: L10N-02
    verification:
      - kind: unit
        ref: ui/src/pages/LoginPage/LoginPage.test.tsx + ui/src/pages/SignInLinkPage/SignInLinkPage.test.tsx (en-pinned)
        status: pass
    human_judgment: true
    rationale: "Tests pin language to en and assert exact English; the RU wording (Войти, Логин или email, Выйти…) is verified by a person"
  - id: D2
    description: "The email-link flow (email step, the hedged check-email line, the 6-digit code step, resend cooldown, Back to password) and the link-spend page localize all copy while the 202 answer keeps one identical hedged sentence per language"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/pages/LoginPage/LoginPage.emailLink.test.tsx (incl. the two-202s text-equality case) + SignInLinkPage.test.tsx consume cases (en-pinned)
        status: pass
    human_judgment: true
    rationale: "The privacy equivalence itself is structural (nothing is read from the answer), but the RU hedge needs human eyes"
  - id: D3
    description: "Registration (GitHub-org gate copy, field labels/helpers/validation lines, the zone field, the taken-account Sign in link), the verify-email page and the forced-change page chrome read Russian by default"
    requirement: L10N-03
    verification:
      - kind: unit
        ref: ui/src/pages/RegisterPage/RegisterPage.test.tsx + ui/src/features/RegisterAccount/RegisterForm.test.tsx + ui/src/pages/VerifyEmailPage/VerifyEmailPage.test.tsx + ui/src/pages/ChangePasswordPage/ChangePasswordPage.test.tsx (56 tests, en-pinned)
        status: pass
      - kind: unit
        ref: registration error mapping untouched — the FIELD_OF_CODE table and errorMessage() refusals still route not_org_member / registration_unavailable / github_account_taken exactly as before
        status: pass
    human_judgment: true
    rationale: "RU form copy (Логин GitHub, Создать аккаунт, Проверяем ваше членство в GitHub…) is a human visual check"
  - id: D4
    description: "The account banners (link-session nudge, confirm-email nudge, Resend confirmation, the Dismiss label) localize; email addresses and the 48-hour link stay verbatim data"
    requirement: L10N-04
    verification:
      - kind: unit
        ref: ui/src/widgets/AccountBanners/AccountBanners.test.tsx + AppShell/SettingsPage/AuthGuard cross-consumer suites (en-pinned)
        status: pass
    human_judgment: true
    rationale: "RU banner lines need human eyes; tests pin en"
  - id: D5
    description: "No contract change: every mutation body, rate-limit path and link-spend step is untouched; only rendering moved behind t()"
    requirement: L10N-05
    verification:
      - kind: automated_ui
        ref: "npx tsc -b exit 0; npm --prefix ui run lint exit 0; three request-shape suites (login body trim, email-link 202 handling, consume/resend POSTs) still assert the same payloads"
        status: pass
    human_judgment: false

metrics:
  duration: 26min
  completed: 2026-12-13
status: complete
---

# Phase 13 Plan 14: Auth Surface Localization (RU/EN) Summary

**The whole auth surface — `/login` (password, email-link and 6-digit-code steps), `/signin/link`, `/group12` registration, `/verify-email`, the forced-change page chrome and the app-wide account banners — now reads Russian by default and English on switch, with a new 87-key `auth.*` group and English copy byte-identical under `en`; every server-code refusal still routes through the untouched `errorMessage()` map (deferred item #1 → 13-16).**

## Performance

- **Duration:** ~26 min (19:40:23 → 20:06 local, including tsc, lint and the full-suite run)
- **Tasks:** 3/3
- **Files modified:** 20 (39 + 43 + 5 auth keys per task commit)

## Accomplishments

- **Task 1 — login + sign-in link (`327ad0af`):** `LoginPage`'s `LOGOUT_BANNER` became a key table rendered through `t()` (the three logout titles/bodies, `auth.logoutRevoked*`, `auth.expired*`), the card subtitle and the identifier/password fields/buttons came from `auth.*`; `LoginForm`'s inline deactivated copy now shares `auth.deactivatedTitle/Body` with the banner (one wording, two surfaces) and `toLoginError(e, t)` threads the translator through; `EmailLinkSteps` lost its module `EMAIL_STEP_COPY`/`CODE_STEP_INVALID` constants — the signin/reset titles, the "check your email" hedged sentence (`auth.sentHedgedBefore/After` around the bold email), the resend line (`auth.sentAgain`, `{time}` interpolated), the OTP label/`auth.codeDigitAria` names, the resend cooldown (`auth.sendAnotherLinkIn`) and every button now read `t()`; `ConsumeLink` and `SignInLinkPage` follow (press-to-sign-in, incomplete-link alert, Back to sign in). en mocks landed in `LoginPage.test.tsx`, `LoginPage.emailLink.test.tsx`, `SignInLinkPage.test.tsx`; 42/42 green.
- **Task 2 — registration, verify-email, change password (`16330ac7`):** `RegisterPage` (Join {app}, unavailable Result, retry Alert, reload) and `RegisterForm` (GitHub-org gate copy, all eight field labels/helpers/required lines, the taken-account line keeps `errorMessage('github_account_taken')` + a translated **Sign in** link, the zone field reuses the `timeZone.*` keys, the welcome toast is `auth.welcomeToast {name}`) read `t()`; `VerifyEmailPage`/`ConfirmEmail` localize the title, the press-to-confirm sentence ({app} param), the two page-specific invalid/incomplete lines (U12 wording preserved), the Result and both buttons; `ResendConfirmationButton` translates its label and the 48-hour toast ({email} stays verbatim); the `ChangePasswordPage` chrome (title, link/temp subtitles, Logged in as @{username}, the password-set toast, Log out via `header.logOut`) while `ChangePasswordForm` keeps its plan-02 keys. 56/56 green.
- **Task 3 — account banners (`8ba65481`):** link-session banner title/action and the confirm-email title (`{email}` interpolated) / body / Dismiss aria-label read `auth.banner*`; the copy does not come from `entities/User/lib/loginMessage` (that helper was localized in 13-12 and is unrelated to the banners), so no extra parameter was needed. 17/17 green.
- Key parity: 87 `auth.*` keys in each dictionary, every one referenced (scripted audit: 0 orphans); total dictionary parity enforced by `ru: Record<keyof typeof en, string>` + `tsc -b` (2063/2063 keys, diffed sets empty).

## Task Commits

1. **Task 1: Translate the login page (credentials + email-link) and the sign-in link page** — `327ad0af` (feat)
2. **Task 2: Translate registration, verify-email and the change-password page** — `16330ac7` (feat)
3. **Task 3: Translate the account banners** — `8ba65481` (feat)

## Files Created/Modified

- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — new `auth.*` group appended under one section comment per dictionary
- `ui/src/pages/LoginPage/LoginPage.tsx`, `ui/src/features/AuthByCredentials/LoginForm.tsx` — logout banners and the credentials form localized
- `ui/src/features/AuthByEmailLink/ConsumeLink.tsx`, `ui/src/features/AuthByEmailLink/EmailLinkSteps.tsx` — link-spend, email step and code step localized
- `ui/src/pages/SignInLinkPage/SignInLinkPage.tsx`, `ui/src/pages/VerifyEmailPage/VerifyEmailPage.tsx`, `ui/src/features/VerifyEmail/ConfirmEmail.tsx`, `ui/src/features/VerifyEmail/ResendConfirmationButton.tsx` — public link pages localized
- `ui/src/pages/RegisterPage/RegisterPage.tsx`, `ui/src/features/RegisterAccount/RegisterForm.tsx`, `ui/src/pages/ChangePasswordPage/ChangePasswordPage.tsx` — registration and forced-change localized
- `ui/src/widgets/AccountBanners/AccountBanners.tsx` — banners localized
- Six test files got the standard en-pinned `vi.mock('@/shared/lib/language', …)` block (`LoginPage.test.tsx`, `LoginPage.emailLink.test.tsx`, `SignInLinkPage.test.tsx`, `VerifyEmailPage.test.tsx`, `ResendConfirmationButton.test.tsx`, `AccountBanners.test.tsx`); `RegisterPage.test.tsx`, `RegisterForm.test.tsx` and `ChangePasswordPage.test.tsx` already carried it from earlier waves and needed no edit

## Decisions Made

- Reused byte-identical existing keys for shared wording (`profile.*` labels/validation, `password.mismatch`, `timeZone.*`, `header.logOut`) instead of duplicating them under `auth.*`, matching the phase's reuse decisions (e.g. 13-13 reusing `myWork.*`).
- The email-link sent line is one key pair (`auth.sentHedgedBefore/After`) so both the EN and RU sentences keep the same hedge for existing and missing addresses — the two-202s equality test in `LoginPage.emailLink.test.tsx` still proves nothing in the body changes the UI.
- The registration page's error mapping table (`FIELD_OF_CODE`) and all `errorMessage()` refusals stay untouched; the pages only translate chrome, so the code→field mapping and every error CODE remain machine-facing (L10N-05).
- `auth.joinTitle`/`auth.pressToConfirm`/`auth.passwordSetToast` take APP_NAME as a parameter rather than hard-coding it, keeping the constant verbatim and the dictionaries parameter-clean.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 — Deferred-ledger scoping] Shared error-copy lines kept via `errorMessage()`**
- **Found during:** Tasks 1 and 2
- **Issue:** the plan says error/expiry messages "become `t('auth.*')`", but phase deferred item #1 assigns the `errorMessage()`/`getErrorCode` map to plan 13-16; duplicating those lines under `auth.*` would collide with 13-16's `error.*` keys.
- **Fix:** every `errorMessage(...)` call site (invalid_credentials, rate_limited, network, the shared invalid_link line, registration refusals, email_already_verified) stays as-is; all auth components now have `t`/`language` in scope, so 13-16 only threads the map. Page-LOCAL copy (the deactivated pair, the code-step's own R2-WR-01 line, the confirm-link's own U12 lines, the incomplete-link alert) was translated as planned.
- **Committed in:** `327ad0af`, `16330ac7`

**2. [Rule 3 — Blocking] `EMAIL_INVALID`/`TELEGRAM_INVALID`/`ZONE_LIST_FAILED` call sites translated via reuse**
- **Found during:** Task 2 (RegisterForm)
- **Issue:** the form's email/telegram/zone-list lines came from untranslated entity constants, which would have left Russian forms showing English validation.
- **Fix:** the three call sites now read `t('profile.emailInvalid')` / `t('profile.telegramInvalid')` / `t('timeZone.zoneListFailed')` (all three dictionary values verified byte-identical to the constants, en dash included, by a code-point script); the constants themselves are left in `entities/` for the 13-16 sweep to prune or repoint — removing entity exports is outside this plan's file list.
- **Committed in:** `16330ac7`

---

**Total deviations:** 2 documented (1 deferred-ledger scoping, 1 blocking reuse translation)
**Impact on plan:** none change scope or files beyond the plan's lists; 13-16's ownership of the error map stays intact.

## Issues Encountered

- One edit temporarily duplicated `auth.pressToSignIn`/`auth.backToSignIn` in both dictionaries; caught by the post-edit grep before any build, and the duplicate pair was removed in the same working pass (Task 1 commit contains no duplicates — verified by the 87-key audit and `tsc`).
- Full-suite run under parallel load failed one `PhaseEditor.test.tsx` renumber case (`tests 1684s` wall time across the run); re-running it alone — plus the whole roadmap/phase suite group (`PhasePage`, `PhaseEditor`, `EditPhase`, `RoadmapPage`) — passed **112/112, exit 0**. The file belongs to wave 13-08, imports nothing from the auth surface, and the failure is the documented flake class (timing under load), not a regression.

## Verification (all run post-plan)

- `npm --prefix ui test -- src/pages/LoginPage/LoginPage.test.tsx src/pages/LoginPage/LoginPage.emailLink.test.tsx src/pages/SignInLinkPage/SignInLinkPage.test.tsx` → 42/42 (Task 1 gate)
- `npm --prefix ui test -- src/pages/RegisterPage/RegisterPage.test.tsx src/features/RegisterAccount/RegisterForm.test.tsx src/pages/VerifyEmailPage/VerifyEmailPage.test.tsx src/features/VerifyEmail/ResendConfirmationButton.test.tsx src/pages/ChangePasswordPage/ChangePasswordPage.test.tsx` → 56/56 (Task 2 gate)
- `npm --prefix ui test -- src/widgets/AccountBanners/AccountBanners.test.tsx` → 17/17 (Task 3 gate)
- Cross-consumers: `AppShell + SettingsPage + AuthGuard + AppRouter + ChangePasswordForm` → 101/101 after Task 2
- `npx tsc -b` (ui) → exit 0; `npm --prefix ui run lint` → exit 0
- Dictionary audit: en/ru key sets equal (2063 keys each), 87 `auth.*` keys, 0 unreferenced
- Full UI suite → **168 files, 3400/3401 passed**; the single `PhaseEditor.test.tsx` failure under parallel load is the documented flake class — re-run alone: 112/112, exit 0 (the file is outside this plan's diff)

## User Setup Required

None — UI copy only.

## Next Phase Readiness

- The auth surface joins the phase's human UAT list: Russian rendering of `/login` (both steps), `/signin/link`, `/group12`, `/verify-email`, `/change-password` and the banners; the RU default + switcher persistence check now also covers the public routes.
- Plan 13-16 still owns: the `errorMessage` map (it serves the auth refusals), the now-consumerless `EMAIL_INVALID`/`TELEGRAM_INVALID`/`ZONE_LIST_FAILED` entity constants, and the shared weekday/month tables.
- No stubs introduced; no threat surface added (UI copy only, per the plan's threat model; no npm installs — T-13-SC accepted).

---

## Self-Check: PASSED

All 20 claimed files exist; task commits `327ad0af`, `16330ac7`, `8ba65481` verified ancestors of HEAD; measured plan commits from ledger `ff32199a..HEAD` = 3; key audit: 87 `auth.*` keys per dictionary, all 87 referenced in source (no orphans), en/ru key sets equal.

---

*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
