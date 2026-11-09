---
phase: 07-meeting-calendar-and-time-zones
plan: 03
subsystem: ui
tags: [timezones, intl, antd, select, settings, fsd, vitest]

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-01 UserResponse.timezone (effective) + timezone_is_default, PATCH /users/{id} timezone; 07-02 public GET /meta/timezones -> useListTimezonesQuery ({team_timezone, zones[{name, utc_offset_minutes}]}, 519 names)"
provides:
  - "shared/lib/timeZone.ts: browserZone, canFormatZone, safeZone, zoneOffsetLabel, zoneOffsetMinutes, offsetLabelMinutes, zoneLabel (U3), wallParts, formatClock, teamZoneLabel (moved; entities/Daily re-exports it unchanged)"
  - "entities/TimeZone: listTimezones keepUnusedDataFor 3600; useTimeZoneOptions({value}) -> {groups, loading, failed, teamTimezone, deviceZone, labelOf, optionOf}; buildTimeZoneOptions (pure); matchZoneOption, noZoneMatch; TimeZoneSelect; TimeZoneNowLine({zone, now})"
  - "features/EditProfile: ProfileTimeZoneField (Form.Item name=timezone, id=timezone anchor, device hint + Use it), profileZoneOf, ZONE_LIST_FAILED"
  - "SettingsPage: timezone in the Profile PATCH only when changed (null = team default), invalid_timezone under the field, /settings#timezone scroll + focus once"
  - "getErrorCode: invalid_timezone copy, VALIDATION_FIELD_CODE.timezone"
affects: [07-04, 07-05, 07-07, 07-16, registration-page, users-page-timezone-modal, meeting-form, meetings-page]

actuals:
  tokens: 12750
  tasks: 3
  commits: 6
plan_head_before: 5b6708b03d8617286b9286a37c19ce9907572ab9
plan_head_after: e05dd3f3d447e368dd35ef3d06447f7e138c27a1

tech-stack:
  added: []
  patterns:
    - "Every zone formatter goes through safeZone: an unknown name falls back to the browser zone, nothing throws in render"
    - "Weekday and month names come from fixed English arrays, never from ICU (en-GB 'Sept' vs 'Sep')"
    - "UI zone tests mock Intl.supportedValuesOf and DateTimeFormat.prototype.resolvedOptions (calling the real one for everything but timeZone) and use a fixture list; the zone list hook is mocked through @/shared/api"
    - "An entity component that needs a clock takes `now` as a prop; the feature passes useMinuteClock() from entities/Daily (no entity -> entity import)"

key-files:
  created:
    - ui/src/shared/lib/timeZone.ts
    - ui/src/shared/lib/timeZone.test.ts
    - ui/src/entities/TimeZone/index.ts
    - ui/src/entities/TimeZone/api/cacheTags.ts
    - ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts
    - ui/src/entities/TimeZone/ui/TimeZoneSelect.tsx
    - ui/src/entities/TimeZone/ui/TimeZoneSelect.test.tsx
    - ui/src/features/EditProfile/ProfileTimeZoneField.tsx
    - ui/src/features/EditProfile/profileZone.ts
  modified:
    - ui/src/entities/Daily/lib/teamTime.ts
    - ui/src/features/EditProfile/index.ts
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/pages/SettingsPage/SettingsPage.test.tsx
    - ui/src/shared/api/getErrorCode.ts
    - ui/src/shared/api/getErrorCode.test.ts

key-decisions:
  - "The option offsets and the sort use Intl's shortOffset at build time (parsed once per option), not the server's utc_offset_minutes"
  - "zoneOffsetLabel accepts both ICU spellings of zero (GMT and GMT+0) and folds U+2212 to the ASCII hyphen-minus"
  - "While the zone list has not loaded or failed, the team zone comes from me (a default user's effective zone is TEAM_TZ), so the placeholder still names it"
  - "When the list fails, the failed-list line replaces the field's normal extra (no now-there line, no device hint)"
  - "Non-component exports of the field (profileZoneOf, ZONE_LIST_FAILED) live in profileZone.ts, and the search helpers in lib/useTimeZoneOptions.ts, to keep react-refresh's only-export-components clean"

patterns-established:
  - "Zone fields hold null for the team default; profileZoneOf(user) is the one mapping from UserResponse to the field value"
  - "A /settings#<target> anchor inside a form field takes page-owned refs (anchorRef, selectRef) from the page's once-per-visit effect"

requirements-completed: [PROF-TZ-01, PROF-TZ-02]

coverage:
  - id: D1
    description: "Settings -> Profile: picking Asia/Yekaterinburg and pressing Save profile sends one PATCH with timezone; after the refetched me the field shows it; clearing sends null and shows 'Team default: Europe/Moscow (UTC+3)'; no change sends no timezone key"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#tracer: picking Asia/Yekaterinburg and saving sends one PATCH, and the field keeps it"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#clearing a saved America/New_York and saving sends timezone null, then shows the default"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#a save with the zone unchanged sends no timezone key"
        status: pass
    human_judgment: false
  - id: D2
    description: "Picker options = server list intersected with Intl plus value/device/UTC when listed and formattable; Mars/Olympus never; Your device first then offset/name; search by city and offset; no-match copy; loading and failed states; a saved Europe/Kyiv shows in a Kiev-only browser"
    requirement: PROF-TZ-01
    verification:
      - kind: unit
        ref: "ui/src/entities/TimeZone/ui/TimeZoneSelect.test.tsx"
        status: pass
    human_judgment: false
  - id: D3
    description: "zoneLabel U3 (MSK, EST/EDT, Berlin, Yekaterinburg, Buenos Aires, UTC, unknown zone falls back), zoneOffsetLabel incl. ICU variants, wallParts, formatClock; teamZoneLabel moved and re-exported unchanged"
    requirement: PROF-TZ-02
    verification:
      - kind: unit
        ref: "ui/src/shared/lib/timeZone.test.ts"
        status: pass
      - kind: unit
        ref: "ui/src/entities/Daily/lib/teamTime.test.ts"
        status: pass
    human_judgment: false
  - id: D4
    description: "Device hint: browser Asia/Yekaterinburg vs default Moscow shows 'Your device is set to Asia/Yekaterinburg (UTC+5).' with Use it (fills, does not save); Minsk vs Moscow no hint; team zone named from team_timezone, never a literal"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#device on Asia/Yekaterinburg, profile on the default: the hint, and Use it fills the field without saving"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#device on Europe/Minsk, profile on Moscow: same offset, so no hint (U47)"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#names the team zone from the server, never a literal (U8): a team on Yekaterinburg"
        status: pass
    human_judgment: false
  - id: D5
    description: "Zone list loading -> Select loading, the form saves; failed -> field disabled with the failed line, Save profile saves the name only"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#while the list loads the Select is loading and the rest of the form saves"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#when the list fails the field is disabled with its line, and Save profile saves the name only"
        status: pass
    human_judgment: false
  - id: D6
    description: "invalid_timezone under the field (no toast); errorMessage copy; a schema 422 on timezone maps to invalid_timezone; /settings#timezone scrolls (80px margin) once and focuses the Select"
    requirement: PROF-TZ-01
    verification:
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#a 422 invalid_timezone shows under the field, never as a toast (D-35)"
        status: pass
      - kind: unit
        ref: "ui/src/shared/api/getErrorCode.test.ts#time zone codes (Phase 7, D-35)"
        status: pass
      - kind: automated_ui
        ref: "ui/src/pages/SettingsPage/SettingsPage.test.tsx#/settings#timezone scrolls the field in below the header once and focuses the Select (U46)"
        status: pass
    human_judgment: false
  - id: D7
    description: "The Profile card with the zone field at 320px (no side scroll, the device hint and option labels wrap) and the picker in a real browser's Intl"
    verification: []
    human_judgment: true
    rationale: "jsdom does no layout, and real browsers' Intl lists and short names differ from the mocked ones; the plan names this a verifier/UAT backstop (07-20 UAT list)"

duration: 24min
completed: 2026-11-09
status: complete
---

# Phase 7 Plan 03: Zone helpers, the TimeZone picker and Settings → Profile zone Summary

**Teammates now pick their zone in Settings → Profile with a searchable AntD picker. It only offers names the server accepts and this browser's `Intl` can format, and it is labelled `Europe/Moscow (UTC+3)`. The zone is saved with Save profile in the same PATCH. The default is shown as "Team default: {team_timezone} (UTC±h)". There is a device-zone hint with **Use it**, a `#timezone` deep link and `invalid_timezone` copy. All of it is built on new pure `Intl` helpers in `shared/lib/timeZone.ts`.**

## Performance

- **Duration:** about 24 min
- **Started:** 2026-11-09T20:30Z
- **Completed:** 2026-11-09T20:54Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 15 (9 created, 6 modified)

## Accomplishments

- **`shared/lib/timeZone.ts`** (pure, `Intl` only, no dayjs):
  - `zoneLabel` follows U3: the one-entry map `Europe/Moscow → MSK`, then an `en-US` short name of 3–5 capitals that does not start with `GMT`, then the city.
  - `zoneOffsetLabel` gives `UTC+3`, `UTC+5:30`, `UTC-5` or `UTC+0`, with an ASCII minus, from either ICU spelling of zero (`GMT` or `GMT+0`).
  - Also added: `zoneOffsetMinutes`, `wallParts` (fixed English weekday and month names), `formatClock`, `browserZone`, `canFormatZone` and `safeZone`. Every formatter falls back to the browser zone for a name `Intl` does not know.
  - `teamZoneLabel` moved here verbatim. `entities/Daily` re-exports it, so its barrel and callers did not change.
- **`entities/TimeZone`:**
  - The `listTimezones` cache is kept for 3600 s.
  - `buildTimeZoneOptions` / `useTimeZoneOptions` build the options from the server list intersected with `Intl.supportedValuesOf`. The field's value, the device zone and `UTC` are always added when the server lists them and `Intl` can format them. The **Your device** group comes first, then **All time zones** sorted by offset, then name. Each option has a lower-cased search string.
  - `TimeZoneSelect` uses `showSearch.filterOption`, the no-match copy with the query, `popupMatchSelectWidth={false}` with a popup `minWidth: 280`, `loading`, `disabled` when the list failed, and `onChange(null)` on clear.
  - `TimeZoneNowLine` shows "It's {HH:mm} there now." in 12px secondary text. Its `now` is passed in by the caller.
  - Nothing in the entity imports from `@/entities/*`.
- **`features/EditProfile/ProfileTimeZoneField`:**
  - The **Time zone** field has the `id="timezone"` anchor with an 80px scroll margin.
  - The placeholder reads "Team default: {team_timezone} ({offset})". The extra line names `teamZoneLabel(team_timezone)` and is followed by the now-there line, driven by `useMinuteClock()`.
  - When the list fails, the failed-list line replaces the extra.
  - The device hint compares offsets, not names. **Use it** sets the field and marks it touched; nothing is saved until Save profile.
- **SettingsPage:**
  - The field is seeded as `profileZoneOf(me)`: null for the default, else the saved name.
  - `timezone` goes into the PATCH only when it differs from the saved value.
  - `invalid_timezone` is shown under the field, not as a toast.
  - A `#timezone` effect scrolls the field into view and focuses it once per visit, the same way `#password` works.
- **`getErrorCode`:** the `invalid_timezone` copy ("Pick a time zone from the list.") and `VALIDATION_FIELD_CODE.timezone`.

## Task Commits

1. **Task 1 (tracer): pick and save your zone in Settings → Profile**, `60878c8c` (feat)
2. **Task 2 (TDD): label, offset, options and search rules**, `a31fd827` (test), then `520db142` (refactor: write the Unicode minus as an escape)
3. **Task 3 (TDD) RED:** `7ecd50e9` (test). **GREEN:** `874cea7b` (feat). **Extra test that kills a surviving mutant:** `e05dd3f3` (test).

## TDD Gate Compliance

- **Task 1 (tracer).** `<verify>` passed on the committed tree: Settings and Daily vitest 54/54, lint and build clean. Auto mode is off and `human_verify_mode` is end-of-phase with an automated-only verify, so there was no checkpoint. Tracer verified, then the expansion tasks ran.
- **Task 2: unexpected green, no RED faked.** The tracer had already built the helpers and the options rule, so `timeZone.test.ts` and `TimeZoneSelect.test.tsx` passed on their first real run. The only fixes were to the test harness: a `ResizeObserver` stub, and the clear icon acting on mousedown.
  - I proved the tests bite with 16 mutants instead. Each mutated file was first copied to the scratchpad, then copied back. All 16 were killed. The failure counts below are on the 51-test (later 55) run.

    | Mutant | Failures |
    |---|---|
    | no MSK map | 2 |
    | any Intl short name accepted | 4 |
    | weekday from the UTC instant | 2 |
    | `safeZone` trusts any name | 5 |
    | no value/device/UTC additions | 4 |
    | no `canFormatZone` filter | 2 |
    | sort by name only | 2 |
    | no `_`-as-space in search | 3 |
    | no Your device group | 3 |
    | query not trimmed or lower-cased | 1 |
    | failed list stays enabled | 1 |
    | clear sends undefined | 1 |
    | no loading state | 1 |
    | no no-match copy | 1 |
    | UTC without `+0` | 1 |
    | no U+2212 fold | 1 |

  - "UTC without `+0`" first **survived**: Node 26's ICU says `GMT+0`, not `GMT`. I added the ICU-variance test, which mocks `formatToParts` to return `GMT`, `GMT+0`, `GMT−5` and `GMT+5:30`. It kills both that mutant and the minus mutant.
- **Task 3: genuine RED.**
  - Four tests failed: the Settings `invalid_timezone` field test, and three `getErrorCode` tests (the copy-table row, the code-plus-copy test and the schema-422 mapping).
  - Records went to `gsd-tools check tdd-red-evidence`, and both returned `RED_EVIDENCE_OK` / `target_test_failed`:
    - `api/.pytest_cache/red/07-03-t3-code.json` (TAP `tap-flat`; target "folds a schema 422 whose loc ends in timezone into invalid_timezone").
    - `api/.pytest_cache/red/07-03-t3-settings.json` (JUnit; target "a 422 invalid_timezone shows under the field, never as a toast (D-35)").
    - Both are gitignored and kept locally.
    - The first combined TAP record was refused as `invalid_record`, because Testing Library's multi-line DOM dump in a failure message breaks vitest's TAP YAML. So I recorded the two targets separately: one in TAP, one in JUnit.
  - **Semantic assessment:** both targets ran and failed on their planned assertions. The mapping test got `undefined` instead of `invalid_timezone`, and the field test could not find the copy because the generic error text was shown. The cause was the missing `ERROR_COPY` / `VALIDATION_FIELD_CODE` entries, which is the intended reason.
  - **GREEN** (`874cea7b`): 193/193 across the three target paths.
  - **REFACTOR:** none needed.
  - The Settings behaviour tests that were already green (built by the tracer) were mutation-checked with 13 mutants: 10 killed, 2 equivalent, 1 survivor killed by a new test.
    - Killed: zone always sent, clearing never sent, the hint compares names, Use it does nothing, no failed line, no `#timezone` landing, no focus, `invalid_timezone` as a toast, the seed uses the raw effective zone, no team fallback from `me`.
    - Equivalent: the post-save `setFields` using the raw zone (the seed effect re-applies `profileZoneOf(me)` after `setUser`), and dropping `!failed` from the hint (a failed list has no device option).
    - Survivor: a literal "Moscow" in the extra survived because the fixture's team zone is Moscow. `e05dd3f3` adds a team on `Asia/Yekaterinburg`, which kills it.

## Decisions Made

See `key-decisions` in the frontmatter. In short:

- Display offsets come from `Intl`, not the server.
- Both ICU spellings of the zero offset are accepted.
- The team zone falls back to `me` while the list is missing.
- When the list fails, the failed line replaces the extra.
- Helpers live outside the component files, for react-refresh.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `zoneOffsetLabel` would mislabel an ICU that spells zero as `GMT+0`, or a minus as U+2212.**
- **Found during:** Task 2 (mutation check)
- **Issue:** the plan's mapping covers `GMT` → `UTC+0`, but Node 26's ICU says `GMT+0`. The code already handled both, but no test pinned either form for other ICUs.
- **Fix:** the regex strips the `GMT`/`UTC` prefix and keeps any sign, and U+2212 is folded to ASCII. The ICU-variance test covers all four spellings. The Unicode minus in the source is now written as `−`.
- **Files modified:** `ui/src/shared/lib/timeZone.ts`, `ui/src/shared/lib/timeZone.test.ts`
- **Commits:** a31fd827, 520db142

### Notes

- **Added helpers beyond the plan's list, not a scope change:**
  - `zoneOffsetMinutes` / `offsetLabelMinutes`, for the offset sort and the device-hint comparison.
  - `buildTimeZoneOptions`, the pure, testable options rule.
  - `useTimeZoneOptions` also returns `deviceZone` and `optionOf`.
  - `profileZoneOf` / `ZONE_LIST_FAILED` in `features/EditProfile/profileZone.ts`. This 15th file is not in the plan's list; it keeps react-refresh lint clean.
- **The search string** includes the offset forms as the plan says. A query like `+3` also matches `+3:30` zones, which is accepted.
- **`TimeZoneSelect`** also takes `aria-label` and `ref` (React 19 ref-as-prop), for the Settings focus and the later modals.

---

**Total deviations:** 1 auto-fixed (Rule 1), 3 notes. **Impact:** none on scope.

## Issues Encountered

None.

## Verification

- **Full UI vitest:** 137 files, **2649 passed**, up from the 2580 baseline.
- **Task verifies:**
  - Task 1: Settings + Daily, 54/54.
  - Task 2: `timeZone` + `TimeZone`, 55/55.
  - Task 3: Settings + `shared/api` + `EditProfile`, 193/193.
- **Lint:** `npm --prefix ui run lint` is clean after every task.
- **Build:** `npm --prefix ui run build` is clean (no `error TS`). Only the existing chunk-size notice appears.
- **Acceptance greps (all PASS):**
  - `zoneLabel`, `zoneOffsetLabel` and `teamZoneLabel` are exported from `timeZone.ts`.
  - `teamTime.ts` mentions `teamZoneLabel` only on its re-export line.
  - There are no `@/entities/` imports inside `entities/TimeZone`.
  - `useMinuteClock` is in `ProfileTimeZoneField.tsx`.
  - `ProfileTimeZoneField` and `#timezone` are in `SettingsPage.tsx`.
  - Test counts: `timeZone.test.ts` has 11 `it(` lines (14 with `it.each`), and `TimeZoneSelect.test.tsx` has 13 (at least 5 were required).
  - `supportedValuesOf` is mocked in `TimeZoneSelect.test.tsx`.
  - `invalid_timezone` appears on the copy line and in `VALIDATION_FIELD_CODE`.
  - "Your device is set to" is in the field.
- **Prohibitions:**
  - No package changes: `ui/package.json` and `ui/package-lock.json` are unchanged.
  - No `dayjs`.
  - "Moscow" and "MSK" appear only in the zoneLabel map entry and in code comments.
  - Every test passes explicit zones and mocks `Intl`.
- **api:** untouched by this plan, so the api suite was not re-run (07-02 ended at 4728 passed).

## Hand-offs for Later Plans

- **07-04 (registration, Users modal):**
  - Use `TimeZoneSelect` from `@/entities/TimeZone`, with `allowClear` and `size="large"` on `/group12`.
  - For the default placeholder, use `useTimeZoneOptions().teamTimezone`. `deviceZone` is the browser zone when it is listed, so it can serve as the `/group12` prefill.
  - `TimeZoneNowLine` needs `now` from `useMinuteClock()` (`@/entities/Daily`), passed in by the feature.
  - `invalid_timezone` copy already exists. Add `FIELD_OF_CODE.invalid_timezone → timezone` in `RegisterAccount`.
  - The generated `UserResponse` requires `timezone` / `timezone_is_default`. `profileZoneOf(user)` in `@/features/EditProfile` maps a user to the field value, but features must not import features, so move it to `entities/User` if the Users modal needs it.
- **Meeting surfaces (07-05+):**
  - `zoneLabel(tz, at)`, `wallParts(at, tz)` (`date`, `time`, `weekday`, `day`, `month`, `year`) and `formatClock` are the building blocks for `formatMeetingTime`.
  - `zoneOffsetMinutes` is there for the `/meetings` device-zone Alert, which compares offsets.
- **Tests:** copy the `mockBrowser` / `mockIntl` helpers. They spy on `Intl.supportedValuesOf` and on `DateTimeFormat.prototype.resolvedOptions`, calling the real one for everything but `timeZone`. Mock `useListTimezonesQuery` through `vi.mock('@/shared/api', ...)` with `importOriginal`. Selected Select values are read from `.ant-select-content[title]`, because AntD 6's live region repeats the text.
- **07-16:** `getRouteSettings('timezone')` is still to add. The `#timezone` target already works.

## Known Stubs

None.

## Threat Flags

None. Labels and names render as React text only (T-07-07). The field writes only the caller's own zone through the existing PATCH (T-07-08). No package was added (T-07-SC).

## Next Phase Readiness

The picker entity and the zone helpers are ready for registration, the Users modal and the meeting surfaces.

## Self-Check: PASSED

- All 9 created files exist on disk.
- All 6 commits are ancestors of HEAD: 60878c8c, a31fd827, 520db142, 7ecd50e9, 874cea7b, e05dd3f3.
- `check evaluation-scope --plan 07-03 --commits-only` resolves the plan's commits on this branch.
