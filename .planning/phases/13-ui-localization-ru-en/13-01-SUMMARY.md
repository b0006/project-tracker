---
status: complete
phase: 13-ui-localization-ru-en
plan: 01
subsystem: ui
tags: [localization, i18n, my-work, notifications]
---

# Phase 13 Plan 01: My Work + notifications tracer

## One-liner

Localized the My Work surface end-to-end (page → widget → pure helper → dictionaries), locking the two translation patterns for every later plan: components call `t()` from `useLanguageContext`, pure helpers take a `language: Language = 'en'` parameter and route through `translate()`.

## What was built

- `describeEvent` (`ui/src/entities/Notification/lib/describeEvent.ts`) now takes a `language` parameter (default `'en'`) and renders every summary/`describe*` string via `translate(language, 'notifications.<key>', params)` — English wording unchanged under `en`, zero drift.
- `NotificationsPanel`, `NotificationBell`, `MyWorkPage` and the six My Work panels (`MyCycleTicketsPanel`, `ReportStatusCard`, `ReviewsRequestedPanel`, `UpcomingMeetingsCard`, `WaitingOnYouPanel`, `YourDailyCard`) render through `t()` from `useLanguageContext`.
- New flat key groups `notifications.*` (182 lines) and `myWork.*` (168 lines) added to both `en.ts` and `ru.ts`; `ru` is typed to cover every key.
- Tests: `describeEvent.test.ts` passes `'en'` explicitly; `NotificationsPanel.test.tsx` / `MyWorkPage.test.tsx` / `MyWork.test.tsx` mock `@/shared/lib/language` to `'en'`.
- L10N-01 verified intact (RU default + header switcher + AntD locale), not re-implemented.

## Verification

- `npm --prefix ui test -- src/entities/Notification/lib/describeEvent.test.ts src/widgets/NotificationsPanel/NotificationsPanel.test.tsx src/pages/MyWorkPage/MyWorkPage.test.tsx src/widgets/MyWork/MyWork.test.tsx` — 222 pass
- `npx tsc -b` (from `ui/`) — clean
- `npm --prefix ui run lint` — clean

## Commits

- `226d914a` — feat(13-01): localize the notification summary → My Work path (tracer)
- `2e282320` — feat(13-01): translate the remaining My Work panels

## Deviations from Plan

None — executed as planned.

## Known Stubs

None.
