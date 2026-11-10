---
phase: 07-meeting-calendar-and-time-zones
reviewed: 2026-11-09T23:45:00Z
depth: standard
files_reviewed: 28
files_reviewed_list:
  - ui/openapi-config.mjs
  - ui/src/app/providers/router/AppRouter.tsx
  - ui/src/entities/Daily/lib/teamTime.ts
  - ui/src/entities/Meeting/api/cacheTags.ts
  - ui/src/entities/Meeting/index.ts
  - ui/src/entities/Meeting/lib/formatMeetingTime.ts
  - ui/src/entities/Meeting/lib/meetingState.ts
  - ui/src/entities/Meeting/ui/MeetingTags.tsx
  - ui/src/entities/TimeZone/api/cacheTags.ts
  - ui/src/entities/TimeZone/index.ts
  - ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts
  - ui/src/entities/TimeZone/ui/TimeZoneSelect.tsx
  - ui/src/entities/User/index.ts
  - ui/src/entities/User/lib/profileZone.ts
  - ui/src/features/EditProfile/ProfileTimeZoneField.tsx
  - ui/src/features/EditProfile/index.ts
  - ui/src/features/RegisterAccount/RegisterForm.tsx
  - ui/src/features/UserAdminActions/TimeZoneModal.tsx
  - ui/src/features/UserAdminActions/UserAdminActions.tsx
  - ui/src/pages/MeetingsPage/MeetingsPage.tsx
  - ui/src/pages/MeetingsPage/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/const/router.ts
  - ui/src/shared/lib/timeZone.ts
  - ui/src/widgets/MeetingList/MeetingList.tsx
  - ui/src/widgets/MeetingList/MeetingRow.tsx
  - ui/src/widgets/MeetingList/index.ts
  - ui/src/widgets/Sidebar/Sidebar.tsx
findings:
  critical: 0
  warning: 5
  info: 6
  total: 11
  necessity: 1
status: issues_found
---

# Phase 7: Code Review Report (UI core lane)

**Reviewed:** 2026-11-09T23:45:00Z
**Depth:** standard (cross-file where an invariant spans files)
**Files Reviewed:** 28
**Status:** issues_found

## Summary

I reviewed the Phase 7 UI core changes (`git diff 6443ee7d..HEAD`): the shared time zone helpers, the time display rule, the week and agenda ranges, the `/meetings` page and its URL state, the meeting list widget, the zone picker and its three host fields, the meeting cache tags, and the router and sidebar wiring.

To check the date logic I bundled `formatMeetingTime.ts` and `timeZone.ts` with esbuild and ran them under Node 26.13 (ICU, Chromium-class zone data). I also ran the targeted vitest suites: `entities/Meeting/lib`, `entities/TimeZone`, `pages/MeetingsPage` and `shared/lib/timeZone`, 140 tests, all passing.

What holds up:
- Every pinned row of the time display rule gives the expected output.
- Week ranges come out right across DST weeks (Berlin 2027-03-22 and 2026-10-19 give 167 h and 169 h windows), and weeks start on Monday.
- `?week`, `?view` and `?occ` are normalised with `replace` and no loop, and no request is sent while the URL is being fixed.
- All 16 generated meeting and calendar endpoints get a tag override. Every override checks for a successful result (`DELETE /calendar/feed` correctly checks the error instead, since it returns 204). A self-edit through `patchUser` invalidates `auth`, so the viewer's zone refreshes.
- No FSD direction violations, and no slice is imported other than through its `index.ts`.
- No `dangerouslySetInnerHTML`. Titles are React text, and call links are used only when they start with `https://`.

The defects found:
- A `?week` URL near the end of year 9999 passes validation and crashes the whole app.
- `zonedMidnight` returns 23:00 of the previous day when a DST gap swallows midnight in zones west of UTC.
- The Agenda can show a heading for yesterday, and the Week can drop a call that is in progress.
- The focus return can race the AntD Drawer's own focus restore and focus trap in a real browser, where history is async.
- In Chromium-class engines the zone picker cannot find renamed cities (`kyiv`, `kolkata`), although the spec says it must.

## Warnings

### WR-01 (High): `?week` near year 10000 passes validation, then crashes the whole app in render

**File:** `ui/src/pages/MeetingsPage/MeetingsPage.tsx:66-70`, `ui/src/entities/Meeting/lib/formatMeetingTime.ts:50-53,166-172,190-193,211-221`
**Issue:** `normalisedSearch` accepts any real date (`isDayKey('9999-12-27')` is `true`). `weekRange(monday)` then calls `shiftDayKey(monday, 7)`. That uses `toISOString().slice(0, 10)`, which turns 10000-01-03 into `"+010000-01"`. `keyParts` then gives `d = NaN`, `Date.UTC(...)` gives `NaN`, and `Intl.DateTimeFormat#formatToParts(NaN)` throws `RangeError: Invalid time value`. I reproduced this: `weekRange('9999-12-27','Europe/Moscow')` throws, and `formatWeekLabel` returns `"27 Dec 9999 – undefined Jan 10000"`.

The throw happens during render of `MeetingsPage` (line 284). The only boundary is the root `AppErrorBoundary`, so the whole app is replaced by the error screen. Reloading crashes again, because the bad value is in the URL. The same happens from `?week=9999-12-20` with one click on **Next week**. Contract 1 says "a malformed value is dropped", but a value that cannot be shown is never dropped. Anyone can share such a link with a teammate.
**Fix:** Bound the week in the normaliser, and make `shiftDayKey` safe for any year:
```ts
// MeetingsPage.normalisedSearch
const MIN_YEAR = 1970, MAX_YEAR = 9998
if (week !== null) {
  const y = Number(week.slice(0, 4))
  if (!isDayKey(week) || y < MIN_YEAR || y > MAX_YEAR) next.delete('week')
  else if (mondayOf(week, null) !== week) next.set('week', mondayOf(week, null))
}
// formatMeetingTime.shiftDayKey: build the key from UTC parts, not toISOString().slice
const at = new Date(Date.UTC(y, m - 1, d) + days * DAY_MS)
return `${String(at.getUTCFullYear()).padStart(4, '0')}-${String(at.getUTCMonth() + 1).padStart(2, '0')}-${String(at.getUTCDate()).padStart(2, '0')}`
```
Disable **Next week** at the bound too, and add a test for `?week=9999-12-27`.

### WR-02 (Medium): `zonedMidnight` returns 23:00 of the previous day when a DST gap swallows midnight west of UTC

**File:** `ui/src/entities/Meeting/lib/formatMeetingTime.ts:162-172` (used by `weekRange` at 190-193 and `agendaRange` at 199-205)
**Issue:** The docstring promises "the first valid minute when a DST gap swallows midnight". The two-pass offset guess gets this wrong for zones with a negative offset. Results from running it:
- `zonedMidnight('2026-09-06','America/Santiago')` gives `2026-09-06T03:00Z`, which is **Sat 5 Sep 23:00** local. The right answer is 04:00Z, Sun 01:00.
- `zonedMidnight('2027-03-14','America/Havana')` gives `2027-03-14T04:00Z`, which is **Sat 13 Mar 23:00** local.
- Zones east of UTC (Beirut, Cairo) come out right.

On those days `agendaRange` starts one hour early. Occurrences between 23:00 and 24:00 of the previous day then come back and get a heading for yesterday (see WR-03). `wallToUtc` in the same layer already implements the right rule for a gap (it uses the offset from before the gap).
**Fix:** Reuse that one rule:
```ts
export const zonedMidnight = (key: string, zone: string | null | undefined): number => {
  const iso = wallToUtc(key, '00:00', zone)
  return iso === null ? NaN : Date.parse(iso)
}
```
Add Santiago 2026-09-06 and Havana 2027-03-14 rows to `formatMeetingTime.test.ts`.

### WR-03 (Medium): the server returns overlapping occurrences, so the Agenda shows a heading for yesterday and the Week drops a call that is in progress

**File:** `ui/src/widgets/MeetingList/MeetingList.tsx:41-51,153-165` (with `api/src/core/recurrence.py:199,223`)
**Issue:** `recurrence.expand` returns every occurrence that overlaps the window (`occ.end > start and occ.start < end`). `groupByDay` keys each one by the day of its start in the viewer's zone.
- **Agenda:** `AgendaList` renders every key. A meeting that started yesterday at 23:30 and ends at 00:30 today, or a long session from last evening, gets its own heading, `Sun 8 Nov`, above `Today · Mon 9 Nov`. That contradicts "today plus 30 days" (U20) and the headings the spec allows. The same happens on the DST days in WR-02.
- **Week:** `WeekList` only renders the seven `inWeek` keys. On Monday at 00:10, a call that began on the previous Sunday at 23:30 and is still on is silently dropped. Its **Now** tag and **Join now** never appear, although it is the one the viewer most needs.

**Fix:** Pick one rule and apply it in both lists. For example, put an occurrence that is still running in today's group:
```ts
const today = dayKeyOf(props.now, props.viewerZone)
const key = (occ) => {
  const k = dayKeyOf(occ.start, zone)
  return k < today && Date.parse(occ.end) > now ? today : k
}
// and in AgendaList drop any remaining key < today
```
Or drop keys before `today` in the Agenda and document that the Week leaves out cross-midnight starts. Pin the choice with a test.

### WR-04 (Medium, verify in a real browser): the focus return races the AntD Drawer's own focus restore and focus trap

**File:** `ui/src/pages/MeetingsPage/MeetingsPage.tsx:206-234` (with `ui/src/widgets/OccurrenceDrawer/OccurrenceDrawer.tsx:386-395`)
**Issue:** The `Drawer` from `@rc-component/drawer` 1.4.2 (`es/Drawer.js:53-67`) records `document.activeElement` when it opens. After its close animation it focuses that element (`focusTriggerAfterClose` defaults to on). While open, it also traps focus (`hooks/useFocusable.js`, on by default when there is a mask). The page runs its own focus return on a `setTimeout(0)` and does not turn either behaviour off. In production (`BrowserRouter`), `navigate(-1)` is an async `history.go`, so the Drawer is still open when that timeout fires:
- **Edit series:** `closeDrawer(false)` is followed by `openForm`. The form Drawer opens and focuses **Title**. When the Occurrence Drawer's close animation ends, rc-drawer focuses the list title link that was active when it opened. The form's focus trap then pulls focus to the form panel, not to Title. Keyboard users lose their place at the moment the spec says Title is focused (Contract 12).
- **Deep link close:** the page focuses the active tab at t≈0, while the closing Drawer may still hold the trap. After the animation, rc-drawer focuses the element that was active at open, which is `body` on a cold deep link.

The tests run under `MemoryRouter`, where `navigate(-1)` is synchronous, so they don't exercise this order of events.
**Fix:** Make the page the only owner of the focus return, and run it after the close animation:
```tsx
// OccurrenceDrawer
<Drawer focusTriggerAfterClose={false} afterOpenChange={(o) => { if (!o) onAfterClose?.() }} ... />
// MeetingsPage: closeDrawer() only navigates and remembers whether to refocus;
// onAfterClose calls returnFocus() (no setTimeout needed); editSeries skips it.
```

### WR-05 (Medium): in Chromium-class engines the zone picker cannot find renamed cities (`kyiv`, `kolkata`, `ho chi minh`)

**File:** `ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts:86-89,34-43`
**Issue:** Options are the server list intersected with `Intl.supportedValuesOf('timeZone')`. Chromium-class ICU (checked in Node 26) lists only the CLDR legacy spellings: `Europe/Kiev`, `Asia/Calcutta`, `Asia/Saigon`, `Asia/Katmandu`, `America/Godthab`, `Asia/Rangoon`. So `Europe/Kyiv`, `Asia/Kolkata`, `Asia/Ho_Chi_Minh`, `Asia/Kathmandu`, `America/Nuuk` and `Asia/Yangon` are filtered out, unless one is the field's value or the device zone. The search string is built from the option's own name only.

Typing `kyiv`, which the UI-SPEC names as a query that must match ("Search ... (`new york`, `kyiv`, `yekat`)"), therefore shows "No time zone matches "kyiv"". Indian users typing `kolkata` get the same. All of these names format fine (`new Intl.DateTimeFormat('en-US',{timeZone:'Europe/Kyiv'})` resolves to `Europe/Kiev`) and the server accepts both spellings (`api/src/core/timezones.py`). The filter is stricter than it needs to be, and the lost names are not searchable under any spelling.
**Fix:** Keep the legacy option, but add the server's other spellings that resolve to it to its search string:
```ts
const canonical = (n: string) => { try { return new Intl.DateTimeFormat('en-US', { timeZone: n }).resolvedOptions().timeZone } catch { return n } }
const aliases = new Map<string, string[]>()
for (const n of serverNames) if (!names.includes(n) && canFormatZone(n)) {
  const c = canonical(n); aliases.set(c, [...(aliases.get(c) ?? []), n])
}
// toOption: search += ' ' + (aliases.get(name) ?? []).map(a => `${a} ${a.replace(/_/g, ' ')}`).join(' ').toLowerCase()
```
Add a test that stubs a Chromium-like `supportedValuesOf` and checks that `kyiv` finds `Europe/Kiev`.

## Info

### IN-01: Impossible-state guard: the fallback for engines without `supportedValuesOf` cannot help, because the same engines throw on `shortOffset` first

**File:** `ui/src/entities/TimeZone/lib/useTimeZoneOptions.ts:24-32`, `ui/src/shared/lib/timeZone.ts:39-49`
**Category:** necessity
**Issue:** `supportedZones()` returns `null` "for old Safari", and the module docs promise that nothing throws in render. Every engine that lacks `Intl.supportedValuesOf` (Safari < 15.4, Chrome < 99, Firefox < 93) also lacks `timeZoneName: 'shortOffset'` (Safari 15.4, Chrome 95, Firefox 91). On those engines `zoneNamePart` throws a `RangeError` in `toOption` before the fallback list is ever used. In addition, `vite.config.ts` sets no `build.target`, so Vite 7's default baseline target is newer than all of them. This rests on judgment about which browsers are supported, hence Info.
**Fix:** Either remove the `null` branch and the "old Safari" claim, or wrap `zoneNamePart` in `try/catch` (returning `''`) so that the fallback really degrades without throwing.

### IN-02: a viewer range that crosses midnight has no next-day marker

**File:** `ui/src/entities/Meeting/lib/formatMeetingTime.ts:137-138`
**Issue:** A 23:30–00:30 Moscow meeting reads `23:30–00:30` under Thursday's heading. This follows rule 7 but can be misread. Suggestion only: add a `+1` or the end's weekday when the end's viewer date differs.

### IN-03: when the profile zone is unknown to the browser, the subtitle names one zone and the times use another

**File:** `ui/src/pages/MeetingsPage/MeetingsPage.tsx:162,302-304`
**Issue:** If `me.timezone` cannot be formatted here, `safeZone` silently falls back to the browser zone for every time, the week range and the offset. The subtitle still shows the profile city (`teamZoneLabel(viewerZone)`) next to the browser's offset. Suggestion: when `!canFormatZone(viewerZone)`, show the zone actually used (`browserZone()`) in the subtitle.

### IN-04: an 18-digit `?occ` id loses precision in `Number()`

**File:** `ui/src/pages/MeetingsPage/MeetingsPage.tsx:44,52`
**Issue:** `\d{1,18}` allows ids above `Number.MAX_SAFE_INTEGER`, so `Number('999999999999999999')` becomes `1e18` and a different id is requested. The result is harmless (a 404), but the value in the URL and the value fetched differ. Use `\d{1,15}` (the bell allow-list would need the same change) or check `Number.isSafeInteger`.

### IN-05: `createMeetingNotes` does not invalidate the docs caches

**File:** `ui/src/entities/Meeting/api/cacheTags.ts:66`
**Issue:** Creating notes writes a docs page at `notes_path`, but only the meeting tags are invalidated. A docs tree (`DocTree`) cached in the last `keepUnusedDataFor` window shows no new page. Add `'DocTree'` when `result.created`, and a `{ type: 'Doc', id: result.notes_path }` tag.

### IN-06: the fixed weekday and month tables are duplicated

**File:** `ui/src/entities/Meeting/lib/formatMeetingTime.ts:13-14`, `ui/src/shared/lib/timeZone.ts:101-102`
**Issue:** The same `WEEKDAYS` and `MONTHS` tables are defined twice, and the dates on meeting surfaces must match each other (U6). Export them once from `shared/lib/timeZone.ts` and import them in `entities/Meeting`.

---

_Reviewed: 2026-11-09T23:45:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
