---
phase: 13-ui-localization-ru-en
plan: 09
subsystem: ui-localization
tags: [i18n, meetings, localization, react, rsvp]

requires:
  - plan: 13-01 (i18n foundation: translate/counted, language context, dictionaries)
  - plan: 13-02 (the meetings preferences keys: meetings.remind*, meetings.on/off)
  - plan: 13-06 (the timeZone.* device-hint key the meetings page reuses)
provides:
  - "meetings.* page/form/move/RSVP key groups in en.ts / ru.ts (~205 new keys)"
  - "Language-aware Meeting entity: formatMeetingTime/describeRepeat/formatDuration/kindLabel take a trailing language"
  - "Localized /meetings surface: page, week/agenda lists, occurrence drawer, meeting form, skip/move/restore/cancel, RSVP"
affects:
  - ui/src/entities/Meeting
  - ui/src/pages/MeetingsPage
  - ui/src/widgets/MeetingList, ui/src/widgets/OccurrenceDrawer
  - ui/src/features/EditMeeting, ui/src/features/ManageOccurrence, ui/src/features/RsvpMeeting
tech-stack:
  added: []
  patterns:
    - "formatMeetingTime(startIso, opts, language = 'en') — the time-line rule localizes only the words around the wall clocks"
    - "MOVE-form and RSVP copy seams take `language` (pure helpers) or a passed `t` (checkMove/moveRefusal/failureCopy) — the same trailing-parameter rule as reportStatusCopy/statusWord"
    - "counted(count, language, forms) for the RU numeral forms of the answer counts (пойдёт/пойдут, может/могут, не сможет/не смогут, не ответил/не ответили)"
    - "KIND_OPTIONS became kindOptions(language) so the Select options follow the reader; KIND_LABELS stays the value/label table behind it"
key-files:
  created: []
  modified:
    - ui/src/shared/lib/i18n/en.ts
    - ui/src/shared/lib/i18n/ru.ts
    - ui/src/entities/Meeting/lib/formatMeetingTime.ts
    - ui/src/entities/Meeting/ui/MeetingTags.tsx
    - ui/src/entities/Meeting/lib/formatMeetingTime.test.ts
    - ui/src/pages/MeetingsPage/MeetingsPage.tsx
    - ui/src/widgets/MeetingList/MeetingList.tsx
    - ui/src/widgets/MeetingList/MeetingRow.tsx
    - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx
    - ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.test.tsx
    - ui/src/pages/MeetingsPage/MeetingsPage.test.tsx
    - ui/src/features/EditMeeting/meetingForm.ts
    - ui/src/features/EditMeeting/MeetingFormDrawer.tsx
    - ui/src/features/EditMeeting/EditMeeting.test.tsx
    - ui/src/features/ManageOccurrence/ManageOccurrence.tsx
    - ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx
    - ui/src/features/ManageOccurrence/lib/occurrenceActions.ts
    - ui/src/features/ManageOccurrence/ManageOccurrence.test.tsx
    - ui/src/features/RsvpMeeting/RsvpControl.tsx
    - ui/src/features/RsvpMeeting/lib/pastAnswer.ts
    - ui/src/features/RsvpMeeting/RsvpMeeting.test.tsx
    - ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx
key-decisions:
  - "The time line localizes only the WORDS: `Thu 22:00 (ваше время) · 20:00 MSK` keeps the wall clock, the fixed English weekday/month table and the zone labels (`MSK`, `EST`, cities) verbatim — the same rule as the server's core/meeting_time; the tables themselves belong to plan 13-16"
  - "The (your time) suffix has two shapes: components compose `t('meetings.yourTime')` (with the leading space, mirroring myWork.yourTime), while formatMeetingTime's `viewer` field uses the full template `meetings.viewerYourTime` = `{when} (your time)`"
  - "The cancelled-series Alert splits into cancelledOnBy / cancelledOn / cancelledPlain so the Russian sentence stays grammatical where English interpolated an optional ` by {name}`"
  - "The Move-modal and meeting-form checks share keys (dateRequired, timeRequired, durationRange, pickDateAndTime, movePast) — word-for-word identical copy, one line each"
  - "The device-zone hint reuses the existing `timeZone.deviceHint` key instead of duplicating it"
  - "meetingForm's COPY object folded into the dictionaries and was removed; the client checks now read the reader's language through a trailing `language` (validateMeeting/pastWarning/previewLine/orphanedNotice)"
  - "Russian RSVP words: buttons Пойду/Возможно/Не смогу vs the Who's-coming groups Пойдут/Возможно/Не придут/Без ответа — first-person choice vs third-person tally are separate keys"
requirements-completed: [L10N-02, L10N-03, L10N-04]
status: complete
metrics:
  duration: 26min
  tasks: 3
  commits: 3
  files-changed: 20
completed: 2026-12-13
plan_head_before: 840a5a46b34fa6ad41eb96f051ae7de0b31f91f4
plan_head_after: d5633dc6f793393f3ceb23aa2d477d0137c5efd6
actuals:
  tokens: 35827
  tasks: 3
  commits: 3
---

# Phase 13 Plan 09: Meetings localization Summary

Translated the whole meetings surface — the Meeting entity's one zone/one wall-time wording and tags, the `/meetings` page with its Week/Agenda lists and occurrence Drawer, and the lead's form with the skip/move/restore/cancel and RSVP controls — through the established `useLanguageContext()` / `translate()` foundation. `formatMeetingTime`, `describeRepeat`, `formatDuration` and `kindLabel` gained a trailing `language` parameter that moves only the words around the times, so `Thu 20:00 (your time) · 20:00 MSK` reads `Thu 20:00 (ваше время) · 20:00 MSK` under `ru` and stays byte-identical under `en`.

## Tasks executed

| Task | Name | Commit | Files |
| ---- | ---- | ------ | ----- |
| 1 | Translate the Meeting entity time wording and tags | 67e2b99f | formatMeetingTime.ts, MeetingTags.tsx, formatMeetingTime.test.ts (+ ru cases), en/ru dictionaries |
| 2 | Translate the meetings page, list and occurrence drawer | 822c1bef | MeetingsPage.tsx, MeetingList.tsx, MeetingRow.tsx, OccurrenceDrawer.tsx, OccurrenceDrawer.test.tsx (en mock), en/ru dictionaries |
| 3 | Translate the edit, move and RSVP meeting features | d5633dc6 | MeetingFormDrawer.tsx, meetingForm.ts, ManageOccurrence.tsx, MoveOccurrenceModal.tsx, occurrenceActions.ts, RsvpControl.tsx, pastAnswer.ts, en mocks in ManageOccurrence/RsvpMeeting tests, en/ru dictionaries |

All ~205 new `meetings.*` keys were added to both dictionaries in the Task 1 commit (the file list the plan assigns per task); Tasks 2–3 consume them.

## Verification results

- `npm --prefix ui test -- src/entities/Meeting/lib/formatMeetingTime.test.ts` → 59 passed
- `npm --prefix ui test -- src/pages/MeetingsPage/MeetingsPage.test.tsx src/widgets/OccurrenceDrawer/OccurrenceDrawer.test.tsx` → 76 passed
- `npm --prefix ui test -- src/features/EditMeeting/EditMeeting.test.tsx src/features/ManageOccurrence/ManageOccurrence.test.tsx src/features/RsvpMeeting/RsvpMeeting.test.tsx` → 109 passed
- Full UI suite: **168 files / 3399 tests passed, exit 0** (the known `TzPage.test.tsx` timing flake did not reproduce; MyWork 34/34 green as the cross-consumer of JoinButton and the relative time wording)
- `npx tsc -b` (from `ui/`) → exit 0; `npm --prefix ui run lint` → exit 0
- English identity: every pre-existing meetings assertion is untouched and passes under the `'en'` language mock; the `ru` path is proven by new assertions (`Thu 22:00 (ваше время) · 20:00 MSK`, `Завтра 03:00 …`, `+1 д.`, `Кажд. Thu в 20:00 MSK · 1 ч`, `Синк`, `1 ч 30 мин`)
- Key audit: a script cross-checked every `meetings.*` reference in the changed files against `en.ts`/`ru.ts` — no missing keys in either direction of use (218 keys per dictionary after the plan)

## Files Created/Modified

- `ui/src/entities/Meeting/lib/formatMeetingTime.ts` — `formatMeetingTime(startIso, opts, language)`, `describeRepeat(series, now, language)`, `formatDuration(minutes, language)`, `kindLabel(kind, language)`; dates, times, IANA names and zone abbreviations stay verbatim data
- `ui/src/entities/Meeting/ui/MeetingTags.tsx` — KindTag/status tags/Moved tooltip/RSVP counts/Join read the language context (`counted()` for the tallies)
- `ui/src/pages/MeetingsPage/MeetingsPage.tsx` — title + doc title (`nav.meetings`), zone subtitle, device hint (`timeZone.deviceHint` + own keys), tabs, reload/error alerts, role-dependent empty bodies
- `ui/src/widgets/MeetingList/MeetingList.tsx` — Today/Tomorrow day tags and agenda headings, `No meetings` lines, the 30-day intro, Previous/Next/This week
- `ui/src/widgets/MeetingList/MeetingRow.tsx` — passes `language` into the time rule; the `(your time)` suffix is `t('meetings.yourTime')`
- `ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx` — sections (Your answer/Agenda/Notes/Who's coming/Manage), groups, skip/cancel alerts with the split cancelled keys, moved line, copy-link flow, the 404 Result and reload alert
- `ui/src/features/EditMeeting/meetingForm.ts` — COPY folded into `meetings.*`; `validateMeeting`/`pastWarning`/`previewLine`/`orphanedNotice` take a trailing `language`; `KIND_OPTIONS` → `kindOptions(language)`
- `ui/src/features/EditMeeting/MeetingFormDrawer.tsx` — every label, hint, placeholder, option, confirm, stale/re-key alert and toast through `t()`
- `ui/src/features/ManageOccurrence/ManageOccurrence.tsx` — Edit/Move/Skip/Cancel/Restore buttons, confirms with the moved-restore sentence, all toasts, Create notes
- `ui/src/features/ManageOccurrence/MoveOccurrenceModal.tsx` — title, note, zone warning, checks (a passed `t`), preview, both footer buttons
- `ui/src/features/ManageOccurrence/lib/occurrenceActions.ts` — `movePreview(..., language)` via `meetings.moveNewTime`/`moveTyped`/`moveYourTime`/`pickDateAndTime`
- `ui/src/features/RsvpMeeting/RsvpControl.tsx` + `lib/pastAnswer.ts` — answer group aria/options, Can't modal, extras (reason line, Edit/Clear), past wording and saved toasts in both languages
- `ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx` — passes its language into `formatMeetingTime` so the card's `Today`/`Tomorrow` localize (deviation 4)
- `ui/src/shared/lib/i18n/en.ts` / `ru.ts` — ~205 new `meetings.*` keys in three commented groups; `ru` covers every key (the typed record enforces it)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Translated copy lives in `meetingForm.ts`, not listed in the plan's files**
- **Found during:** Task 3 (translate the edit/move/RSVP features)
- **Issue:** the task's action names "validation messages" and the form copy, but `validateMeeting`, `pastWarning`, `previewLine`, `orphanedNotice` and `COPY`/`KIND_OPTIONS` live in `ui/src/features/EditMeeting/meetingForm.ts`, which the plan's file list omits — leaving it English would fail the task's done criterion.
- **Fix:** the helpers gained a trailing `language: Language = 'en'`; `COPY` folded into dictionary keys; `KIND_OPTIONS` became `kindOptions(language)`.
- **Files modified:** ui/src/features/EditMeeting/meetingForm.ts
- **Verification:** EditMeeting.test.tsx 76 assertions incl. the direct `validateMeeting`/`previewLine`/`orphanedNotice` English calls, unchanged, pass.
- **Committed in:** d5633dc6 (Task 3 commit)

**2. [Rule 3 - Blocking] The move preview and the RSVP past/toast wording live in lib helpers**
- **Found during:** Task 3
- **Issue:** `movePreview` (`features/ManageOccurrence/lib/occurrenceActions.ts`) and `pastAnswerText`/`savedToast` (`features/RsvpMeeting/lib/pastAnswer.ts`) render user-visible English on the surfaces the task requires to read Russian.
- **Fix:** trailing `language` parameters (or the shared `meetings.pickDateAndTime` key); the feature barrels' exports keep their signatures through the default.
- **Files modified:** occurrenceActions.ts, pastAnswer.ts (+ their callers)
- **Verification:** ManageOccurrence (34) and RsvpMeeting (26+… ) suites pass; the preview assertions are unchanged.
- **Committed in:** d5633dc6 (Task 3 commit)

**3. [Rule 1 - Bug] `meetings.cancelMeeting` key missing from both dictionaries**
- **Found during:** Task 3 verification (first ManageOccurrence run)
- **Issue:** six tests failed — the Cancel meeting button rendered empty because the key referenced by `ManageOccurrence.tsx`/its confirm was not added with the others.
- **Fix:** added the key to `en.ts` and `ru.ts` (`'Cancel meeting'` / `'Отменить встречу'`), then a script cross-checked every referenced `meetings.*` key against both dictionaries.
- **Files modified:** ui/src/shared/lib/i18n/en.ts, ru.ts
- **Verification:** Task 3 suite 109/109; key audit shows 0 missing.
- **Committed in:** d5633dc6 (Task 3 commit)

**4. [Rule 1 - Drift guard] UpcomingMeetingsCard must pass its language into the time rule**
- **Found during:** Task 1 (entity wording)
- **Issue:** the My work card (localized in 13-01) is the only consumer of `formatMeetingTime` with `relative: true`; under `ru` its `Today`/`Tomorrow` words would have stayed English — new drift introduced by the foundation this plan builds on.
- **Fix:** destructure `language` (the card already has the context) and pass it as the third argument.
- **Files modified:** ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx
- **Verification:** MyWork.test.tsx 34/34 unchanged and passing.
- **Committed in:** 67e2b99f (Task 1 commit)

**5. [Rule 3 - Blocking] `meetings.*` reference the plan's tests need already existed for settings (context, not change)**
- The dictionaries already owned a `meetings.*` group (Settings → Meetings, plan 13-02); new keys joined the same group name in new commented sections at the dictionary tail instead of colliding.

---

**Total deviations:** 4 auto-fixed (3 blocking copy seams, 1 missing-key bug, 1 drift guard — #5 is a note, not a fix)
**Impact on plan:** the copy simply lives below the listed component files; the trailing-`language` pattern is exactly the one established in plans 13-05…13-08, so no interface drift. No scope creep.

## Issues Encountered

- The pinned time-table tests prove the English rule is byte-identical after the dictionary move; the one structural risk (a conditional hook call while shaping `RsvpCounts`) was caught and fixed before running tests.
- `EditMeeting.test.tsx` and `MeetingsPage.test.tsx` already carried the `'en'` language mock from earlier plans, so only `OccurrenceDrawer`, `ManageOccurrence` and `RsvpMeeting` tests needed it added; no tree reaches the Header, so `LANGUAGE_CONFIGS` was not needed.

## User Setup Required

None — UI copy only, no external service configuration.

## Known Stubs

None — every translated path is wired to the dictionaries; no placeholders, TODOs or dead props were introduced.

## Next Phase Readiness

- The meetings surface reads Russian by default; English stays byte-identical under `en`.
- The English weekday/month tables (`shared/lib/timeZone`'s `WEEKDAYS`/`MONTHS`, `formatDayKey`/`formatWeekLabel`) and `Intl` date words are intentionally untouched — plan 13-16 localizes the shared date helpers and sweeps their callers; meetings rows will pick that up through this plan's seams.
- Remaining surfaces for the phase: Docs (13-10), GitHub (13-11), Users (13-12), Daily (13-13), auth pages (13-14), Cycles (13-15), error map + shared chrome (13-16).

## Self-Check: PASSED

All 18 key files present; commits 67e2b99f, 822c1bef, d5633dc6 are ancestors of HEAD (3 measured from the plan ledger).

---
*Phase: 13-ui-localization-ru-en*
*Completed: 2026-12-13*
