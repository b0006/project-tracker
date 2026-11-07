---
phase: 03-friday-report-and-team-dashboard
reviewed: 2026-11-07T00:00:00Z
depth: standard
files_reviewed: 35
files_reviewed_list:
  - ui/openapi-config.mjs
  - ui/src/entities/Notification/api/notificationApi.ts
  - ui/src/entities/Notification/index.ts
  - ui/src/entities/Notification/model/types.ts
  - ui/src/entities/Report/api/cacheTags.ts
  - ui/src/entities/Report/index.ts
  - ui/src/entities/Report/lib/parseReportCycleRef.ts
  - ui/src/entities/Report/lib/reportStatusCopy.ts
  - ui/src/entities/Report/model/types.ts
  - ui/src/entities/Report/ui/ReportStatusTag/ReportStatusTag.tsx
  - ui/src/entities/Report/ui/ReportStatusTag/index.ts
  - ui/src/features/CommentForm/CommentForm.tsx
  - ui/src/features/CopyTeamReport/CopyTeamReportButton.tsx
  - ui/src/features/CopyTeamReport/index.ts
  - ui/src/features/EditReport/ReportAlerts.tsx
  - ui/src/features/EditReport/ReportEditor.tsx
  - ui/src/features/EditReport/SubmitReportModal.tsx
  - ui/src/features/EditReport/index.ts
  - ui/src/features/EditReport/useReportAutosave.ts
  - ui/src/features/GenerateDrafts/CreateMissingDraftsButton.tsx
  - ui/src/features/GenerateDrafts/index.ts
  - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
  - ui/src/pages/ReportPage/ReportPage.tsx
  - ui/src/pages/ReportPage/index.ts
  - ui/src/pages/TeamReportPage/TeamReportPage.tsx
  - ui/src/pages/TeamReportPage/index.ts
  - ui/src/shared/api/getErrorCode.ts
  - ui/src/shared/api/index.ts
  - ui/src/shared/api/rtkApi.ts
  - ui/src/shared/ui/ChannelText/ChannelText.tsx
  - ui/src/shared/ui/ChannelText/index.ts
  - ui/src/widgets/CommentsFeed/CommentsFeed.tsx
  - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
  - ui/src/widgets/ReportWeekSelector/ReportWeekSelector.tsx
  - ui/src/widgets/ReportWeekSelector/index.ts
findings:
  critical: 2
  warning: 3
  info: 10
  total: 15
status: issues_found
---

# Phase 3: Code Review Report (UI slice 1: report editor, team report, mentions, notifications, shared api)

**Reviewed:** 2026-11-07
**Depth:** standard
**Files Reviewed:** 35
**Status:** issues_found

## Summary

I reviewed the report editor stack (autosave hook, editor, submit modal, alerts), the My report and Team report pages, the week selector, the copy and create-drafts features, the Mentions integration in `MarkdownEditor`, the rewritten bell rows, the Report cache-tag overrides, and the shared RTK base and error map. I also checked the server schema (`api/src/schemas/report.py`), `report_service` error codes, the generated client and the store setup where the UI depends on them.

What holds up:
- **FSD import direction:** no file imports upward. Every cross-slice import goes through an `index.ts`.
- **XSS:** excerpts, team text, names and hints are always React text nodes, never HTML. No `dangerouslySetInnerHTML`, and ticket links are relative `/tickets/…` paths.
- **Error map:** `getErrorCode` / `getErrorKeys` cover every code `report_service` raises.
- **Clipboard failures:** handled, including a missing `navigator.clipboard`, because the `TypeError` is thrown inside the `try`.

The main problems are cache freshness and stale closures around autosave:
1. Because `saveReport` invalidates nothing and `getMyReport` is not refetched when the page mounts again, coming back to `/report` shows text from before your edits.
2. Submit builds its request from the `values` captured at click time. Typing during the preview round-trip either causes a false `stale_draft` or silently loses the new text.

## Critical Issues

### CR-01: Coming back to an editable week shows the draft text from before your edits, with an old revision (false `stale_draft`)

**File:** `ui/src/pages/ReportPage/ReportPage.tsx:121`, `ui/src/entities/Report/api/cacheTags.ts:14`
**Issue:** `saveReport` is overridden to `invalidatesTags: []`, and nothing writes the save response back into the `getMyReport` cache entry. `ReportWeekView` is keyed by `cycleRef`, and `useGetMyReportQuery({ cycle: cycleRef })` has no `refetchOnMountOrArgChange`. RTK keeps the unsubscribed entry for 60 s (`keepUnusedDataFor` default) and serves it again when the component mounts. Steps to reproduce: edit "This week" (autosaves land, revision 1 → 4), click **Last week**, click **This week** again within 60 s. The editor mounts from the cached first response, so it shows the text from before the edits with `revision: 1`. Leaving the page from the sidebar and coming back does the same.

What follows:
- The member sees their edits as gone.
- The next keystroke autosaves with revision 1 and gets a 409. The page then shows "This draft changed somewhere else…", even though nothing else touched the draft.
- **Submit** previews the old text and fails `stale_draft` the same way.

The server's revision check prevents an overwrite, but the editor's state is wrong on a very common path (the week toggle). No test covers going back. The `switching weeks saves the pending edit first` test stops after the first switch.

`MyWorkPage` already works around the same gap with `refetchOnMountOrArgChange: true` (its comment says autosaves "change the report status without touching the 'team' tag"). The report page needs the same fix.

**Fix:**
```tsx
// ReportPage.tsx
const { currentData, error, isError, refetch, isFetching } = useGetMyReportQuery(
  { cycle: cycleRef },
  { refetchOnMountOrArgChange: true },
)
// ...and do not mount the editor from a stale entry while the mount refetch is running:
} else if (!currentData || !report || (isFetching && !live)) {
  content = <Spin />   // first paint after a remount waits for the fresh copy
```
Or, in `cacheTags.ts`, patch every cached `getMyReport` entry with the same `id` from the save response in `saveReport.onQueryStarted`, using `trackerApi.util.selectCachedArgsForQuery` + `updateQueryData`. That keeps the cache equal to what the server holds without refetching while you type.

### CR-02: Submit sends the `values` captured at click time; typing during the preview causes a false conflict or silently loses text

**File:** `ui/src/features/EditReport/ReportEditor.tsx:268`, `ui/src/features/EditReport/ReportEditor.tsx:183`, `ui/src/features/EditReport/SubmitReportModal.tsx:64-77`, `ui/src/features/EditReport/useReportAutosave.ts:170-180`
**Issue:** `start()` runs with the `getRequest` prop from the render in which the button was clicked. That closure returns `sections: values` from that render, but `revision: autosave.getRevision()` read live from the ref. The textareas stay editable while `prepare()` (flush) and the `confirm: false` request are in flight. Two failure paths:

1. **Typing after the flush, before or while the modal is open.** The `values` effect arms the 1500 ms timer. The timer fires while the member reads the preview and saves, which moves the revision R → R+1. **Submit report** in the modal then sends `request.revision = R`, gets 409 `stale_draft`, and the editor shows the "changed somewhere else" alert for a conflict the editor caused itself.
2. **Typing during the flush itself.** `drain()` saves the newer text (revision R+1), but the request carries the older click-time sections with revision R+1. The preview passes, and `confirm: true` writes the older sections over the newer saved text on the server (D-10: confirm saves the draft sections). `handleSubmitted` then calls `autosave.reset(request.sections, …)`, which sets `valuesRef` and `savedRef` to the old text while the textarea state still shows the new text. The `values` effect does not run again, so nothing is scheduled. A blur's `flush()` compares `valuesRef` (old) with `savedRef` (old) and saves nothing. The unmount cleanup only drains when `timerRef` is set. Navigating away inside the app therefore drops the typed words for good.

**Fix:** Freeze the inputs for the whole submit flow and read the live text after `prepare`. Also keep `reset()` from overwriting `valuesRef` with anything other than what the textareas actually show:
```tsx
// useReportAutosave: expose the live values
const getValues = useCallback(() => valuesRef.current, [])
// reset(): only move savedRef; leave valuesRef alone and re-arm if they differ
const reset = useCallback((sections, nextRevision, { replaceValues = true } = {}) => {
  stopTimer(timerRef)
  const copy = sectionsOf(sections)
  savedRef.current = copy
  if (replaceValues) valuesRef.current = copy
  ...
  if (!same(valuesRef.current, copy)) timerRef.current = setTimeout(() => void flush(), AUTOSAVE_DELAY_MS)
}, [flush])

// ReportEditor
const [submitting, setSubmitting] = useState(false)   // set in onStart, cleared on close/error/success
getRequest={() => ({ sections: autosave.getValues(), revision: autosave.getRevision() })}
<Input.TextArea readOnly={submitting} ... />
// handleSubmitted: autosave.reset(request.sections, result.revision, { replaceValues: false })
```
At a minimum, call `stopTimer` when the preview starts and set `readOnly` on the textareas while `previewing || open || confirming`.

## Warnings

### WR-01: The unmount save skips the single-flight guard and skips the failed-save state

**File:** `ui/src/features/EditReport/useReportAutosave.ts:136-144`
**Issue:** The cleanup calls `drain()` directly instead of `flush()`. If save A is in flight with revision R and a newer edit has armed the timer, unmounting starts a second `saveOnce` with the same revision R alongside it. One of the two gets 409 and sets `staleRef`. If that 409 is processed before A's response, the running drain stops (`while (!staleRef.current …)`) and the newest text is never sent. This depends on the order of requests and responses, and it breaks the "one save in flight at a time" contract. Separately, the cleanup runs only when `timerRef.current !== null`. After a failed save (`status === 'error'`, timer already cleared by `flush`), unmounting retries nothing. That is the exact case where text is still unsaved.
**Fix:**
```ts
useEffect(() => () => {
  stopTimer(timerRef)
  if (!staleRef.current && !same(valuesRef.current, savedRef.current)) void flush()
}, [flush])
```
`flush()` chains onto `runningRef`, so a drain that is already running picks up the latest values on its next loop.

### WR-02: Switching weeks ignores a failed flush, and there is no leave-with-pending-save confirm

**File:** `ui/src/pages/ReportPage/ReportPage.tsx:126-129`
**Issue:** `select()` awaits `editor.current?.flush()` and then calls `navigate` without checking the result. When the save fails (network) or autosave is paused (`stale_draft`), `flush()` resolves `false`, the editor unmounts, and the unsaved text is dropped without a word. The UI-SPEC component inventory lists `modal.confirm` for a "leave-with-pending-save confirm", and Interaction Contract 2 says switching weeks "first awaits the pending save". Neither is honoured on the failure path. This is the one in-app navigation the page controls, so it is the one place this loss can be prevented.
**Fix:**
```tsx
const select = async (cycle?: string) => {
  const ok = (await editor.current?.flush()) ?? true
  if (!ok) {
    modal.confirm({
      title: "Your latest changes aren't saved",
      content: 'Copy your text first if you need it. Switch weeks anyway?',
      okText: 'Switch anyway', okButtonProps: { danger: true }, cancelText: 'Stay here',
      onOk: () => navigate(getRouteReport(cycle)),
    })
    return
  }
  navigate(getRouteReport(cycle))
}
```

### WR-03: Refetch-on-focus is assumed but never turned on, so the lead can copy a stale team report

**File:** `ui/src/shared/api/rtkApi.ts:134-156`
**Issue:** UI-SPEC Interaction Contract 4 says "RTK refetch-on-focus is enough at this scale", and `MyWorkPage` documents refetches "on focus". `store.ts` calls `setupListeners`, but neither `createApi` nor any hook sets `refetchOnFocus: true`, so focus events trigger nothing. Example: a lead opens `/report/team` on Friday morning and returns to the tab after members submit. The page still shows the old `6/8 submitted`, and **Copy team report** copies `team_text` without the newer submissions. The UI says nothing about it. `getTeamReport` also has no `refetchOnMountOrArgChange`, so navigating back within 60 s serves the cached copy too.
**Fix:** Add `refetchOnFocus: true` (and optionally `refetchOnReconnect: true`) to `createApi` in `rtkApi.ts`. If that is too broad, add `{ refetchOnFocus: true, refetchOnMountOrArgChange: true }` to `useGetTeamReportQuery` in `TeamReportPage.tsx:134`. The report editor is safe with refetch-on-focus because it ignores later `report` props (but see CR-01 for the remount case).

## Info

### IN-01: A `cycle_read_only` on autosave drops unsaved text without offering Copy my text
**File:** `ui/src/features/EditReport/useReportAutosave.ts:93-97`, `ui/src/features/EditReport/ReportEditor.tsx:149-152`
**Issue:** When last week turns read-only while the member types (Monday 00:00 for "previous"), autosave stops with status `idle` and the page refetches into `ReadOnlyWeek`. The unsaved tail is gone and the member is never shown the text. The spec calls for only a toast, but **Copy my text** costs one line.
**Fix:** Before calling `onReadOnly`, copy the sections to the clipboard or show the stale-style alert with **Copy my text**.

### IN-02: Autosave shows "we'll try again when you type" for non-retryable 4xx answers
**File:** `ui/src/features/EditReport/useReportAutosave.ts:98-100`
**Issue:** Every error other than `stale_draft` / `cycle_read_only` becomes `error`. The server schema caps each section at 50,000 characters (`_FIELD_MAX`) and answers 422 `report_too_long`, so a large paste loops through failing saves forever while the copy promises a retry.
**Fix:** Map `report_too_long` (and any other non-network 4xx) to a dedicated status that shows `errorMessage(code)`.

### IN-03: The client `UL-n` regex differs from the server's, so error highlighting can miss or over-match
**File:** `ui/src/features/EditReport/ReportEditor.tsx:58-60`
**Issue:** The server uses `(?<![A-Za-z0-9])UL-(\d+)(?!\d)`. The client `/UL-\d+/gi` also matches `XUL-12`. Because it compares raw tokens, a section holding `UL-012`, which the server reports as `UL-12`, does not get `status="error"`.
**Fix:** Use `/(?<![A-Za-z0-9])UL-(\d+)(?!\d)/gi` and compare `` `UL-${Number(m[1])}` ``.

### IN-04: The character counts use UTF-16 length; the server counts code points
**File:** `ui/src/features/EditReport/ReportEditor.tsx:254`, `:320-323`
**Issue:** `.length` and AntD's default count strategy count an emoji as 2. The counter can turn red or show the total line while the server (Python `len`) accepts the text.
**Fix:** `count={{ strategy: (t) => [...t].length, ... }}`, and the same for `total`.

### IN-05: The editor and team report flash the phone layout on first paint
**File:** `ui/src/features/EditReport/ReportEditor.tsx:132`, `ui/src/pages/TeamReportPage/TeamReportPage.tsx:200-202`
**Issue:** `Grid.useBreakpoint()` returns `{}` on the first render, so `!screens.md` is true and the buttons stack, or the Copy button moves into the card body, for one frame on desktop. `MyWorkPage` avoids this with `screens.lg === false`.
**Fix:** `const phone = screens.md === false`.

### IN-06: Literal sizes and an off-scale gap in the new team report page
**File:** `ui/src/pages/TeamReportPage/TeamReportPage.tsx:59`, `:188`, `:201`
**Issue:** `fontSize: 12` breaks the UI-SPEC rule "Always `token.fontSizeSM`, never the literal `12`". The title also hardcodes `fontSize: 16, fontWeight: 600`, and `gap={12}` is outside the {4, 8, 16, 24…} scale.
**Fix:** Use `token.fontSizeSM`, `token.fontSizeLG` / `Title level={5}`, and `gap={16}`.

### IN-07: Bell rows use a raw color, a deprecated Drawer prop and an Enter-only key handler
**File:** `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx:43`, `:69`, `:74-76`
**Issue:** These rows were rewritten in this phase.
- AntD 6.3.6 marks the Drawer `width` prop deprecated (`['width', 'size']` in `antd/es/drawer/Drawer.js:148`), so it logs a dev warning.
- `'rgba(250, 219, 20, 0.10)'` is a raw color, which the "No raw hex in new component code" rule forbids.
- The `role="button"` rows react to Enter but not Space.
**Fix:** Use `size={420}`, a token such as `token.colorWarningBg`, and handle `e.key === ' '` with `preventDefault()`.

### IN-08: The status card sentence reads "last saved ." when no timestamp is passed
**File:** `ui/src/entities/Report/lib/reportStatusCopy.ts:36-37`, `:46`, `:56`
**Issue:** `timestamp ?? ''` leaves a dangling space before the period (`Submitted .`).
**Fix:** Leave the time clause out when `timestamp` is undefined.

### IN-09: Any 429 shows the login copy
**File:** `ui/src/shared/api/getErrorCode.ts:67`, `:29`
**Issue:** `rate_limited` maps every HTTP 429 to "Too many login attempts…". A 429 from Cloudflare or nginx on an autosave or submit would show login copy.
**Fix:** Make the copy generic ("Too many requests. Wait a minute and try again."), or return `rate_limited` only for `/auth/login`.

### IN-10: The missing-people helper reads "1 person haven't submitted yet"
**File:** `ui/src/pages/TeamReportPage/TeamReportPage.tsx:205-207`
**Issue:** The copy follows the UI-SPEC literally, but the verb does not agree for n = 1.
**Fix:** `` `${plural(m, 'person', 'people')} ${m === 1 ? "hasn't" : "haven't"} submitted yet.` ``

---

_Reviewed: 2026-11-07_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
