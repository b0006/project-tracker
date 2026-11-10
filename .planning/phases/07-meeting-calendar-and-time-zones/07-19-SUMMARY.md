---
phase: 07-meeting-calendar-and-time-zones
plan: 19
subsystem: ui
tags: [meetings, my-work, settings, calendar-feed, reveal-once, bell, notifications, time-zones, antd, fsd, vitest]
status: complete

requires:
  - phase: 07-meeting-calendar-and-time-zones
    provides: "07-08 GET/PUT /meetings/prefs (with quiet_hours); 07-10..07-12 the bell's meeting{} and payload keys; 07-13 the 15m quiet-hours bypass semantics; 07-14 the calendar feed hooks (POST answers {url, webcal_url, created_at} once); 07-15 active:false after a reset or deactivation; 07-16 formatMeetingTime (relative) and the row time line; 07-17 MeetingAnswer, answerView and the MeetingPrefs / CalendarFeed cache tags"
provides:
  - "widgets/MyWork UpcomingMeetingsCard, rendered by MyWorkPage right after Your daily in both layouts"
  - "features/EditMeetingPrefs: EditMeetingPrefs (the three reminder switches)"
  - "features/SubscribeCalendar: SubscribeCalendar (status, Subscribe, Regenerate, Revoke) and CalendarLinkReveal (the reveal-once modal), type CalendarLink"
  - "SettingsPage: the Meetings card (id=\"meetings\", after Telegram, before Change password) and its /settings#meetings scroll"
  - "entities/Notification: NotificationReason with the five meeting reasons, MEETING_REASONS, NotificationMeeting, NotificationMeetingPayload, Notification.meeting / .payload"
  - "NotificationsPanel: the meeting-row renderer, the 15-minute reminder's Join sibling and the ^/meetings?occ=<id>:<date>$ link allow-list"
affects: [07-20, my-work, settings, bell]

actuals:
  tokens: 25600
  tasks: 3
  commits: 5
plan_head_before: 2e520e26060b45c351daffb37bce320d037f2ff5
plan_head_after: 07cd57f7dd27954be251291cbd83082117bf501c

tech-stack:
  added: []
  patterns:
    - "A query whose range is 'from now' fixes the range at mount (useState initialiser); the minute clock only filters rows, so the query argument never changes per minute (no polling)"
    - "A bell row that needs a control besides its own click target: the unread tint and divider move to a wrapper div, the role=button stays the text, and the control is its sibling inside the wrapper"
    - "Per-key in-flight state for independent never-optimistic switches over one mutation hook (Partial<Record<key, boolean>>)"

key-files:
  created:
    - ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx
    - ui/src/features/EditMeetingPrefs/index.ts
    - ui/src/features/EditMeetingPrefs/EditMeetingPrefs.tsx
    - ui/src/features/SubscribeCalendar/index.ts
    - ui/src/features/SubscribeCalendar/SubscribeCalendar.tsx
    - ui/src/features/SubscribeCalendar/SubscribeCalendar.test.tsx
  modified:
    - ui/src/widgets/MyWork/index.ts
    - ui/src/widgets/MyWork/MyWork.test.tsx
    - ui/src/pages/MyWorkPage/MyWorkPage.tsx
    - ui/src/pages/MyWorkPage/MyWorkPage.test.tsx
    - ui/src/pages/SettingsPage/SettingsPage.tsx
    - ui/src/pages/SettingsPage/SettingsPage.test.tsx
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/index.ts
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx

key-decisions:
  - "The bell's 15-minute Join is offered until start + 60 min (BELL_JOIN_WINDOW_MS): the bell's read shape (07-10 NotificationMeeting) names no end or duration, and the plan is UI-only. My work, /meetings and the Drawer keep the exact end"
  - "A 'removed' meeting_cancelled notice uses payload.title when meeting is null: the server hides the meeting from a removed reader (D-09), so without this the 'You're no longer invited to {title}.' row could never render. The payload is already served to that reader as is (07-10), so nothing new leaks"
  - "Google's one-click link follows the approved UI-SPEC and plan (calendar.google.com/calendar/r?cid=), not 07-14's /calendar/render?cid= note; both are Google's subscribe entry points"
  - "The 24h reminder sentence has no closing period, exactly as the UI-SPEC row ('{title} {tomorrow at 20:00}'); every other row ends with one"
  - "The feed status has its own loading (2-row skeleton) and error ('Couldn't load your calendar link.' / Reload calendar link), because the UI-SPEC's card-level copy names the meeting settings (the prefs query), and the two load separately"
  - "The 'Calendar subscription' heading lives inside SubscribeCalendar; the Divider before it is SettingsPage's"

patterns-established:
  - "Bell meeting rows: describeMeetingNotice(n, viewerZone, now) returns {reminder, text | null, second, joinUrl}; text null renders 'A meeting notice.'"

requirements-completed: [CAL-03, CAL-05, CAL-06]

duration: 25min
completed: 2026-11-10
---

# Phase 7 Plan 19: My work Upcoming meetings, Settings Meetings card and the bell's meeting rows Summary

**The My work card shows the next 3 calls in the viewer's own time with Join and their answer. Settings has a Meetings card: three never-optimistic reminder switches and a calendar subscription whose link is shown once (component state only, `req.reset()`, `destroyOnHidden`, a store/storage/DOM snapshot test). The bell words all five meeting reasons in the reader's zone, puts Join outside the row's button and only opens exact `/meetings?occ=` links.**

## Performance

- **Duration:** about 25 min
- **Completed:** 2026-11-10
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files:** 16 (6 created, 10 modified)

## Accomplishments

- **My work → Upcoming meetings** (D-17, U31, U32, Contract 8). It has its own `GET /meetings?from=now&to=now+7d`, with `refetchOnFocus` and `refetchOnMountOrArgChange` and no polling, because the range is fixed at mount. It shows the first 3 `scheduled` / `moved` occurrences whose end is after now. Each row has:
  - line 1: the relative time line ("Today 20:00", "Tomorrow 03:00 (your time) · Thu 20:00 MSK", with nowrap parts) and **Now**;
  - line 2: the title, a router `Link` (a push) to `/meetings?occ=<id>:<date>`;
  - line 3: `JoinButton` and `MeetingAnswer` (`size="small"` from `md`).

  The card's extra is **All meetings** → `/meetings`. It renders nothing while loading or when empty. On an error it shows an Alert, "Couldn't load your meetings.", with **Reload meetings**. `MyWorkPage` places the card right after Your daily in both layouts.
- **Settings → Meetings** (D-23, D-26, U33, U37-U41, Contract 9). The card has `id="meetings"` and `scrollMarginTop`, and sits after Telegram and before Change password. `/settings#meetings` scrolls it into view once.
  - **EditMeetingPrefs:**
    - The three switches have `aria-labelledby` and `aria-describedby`.
    - Each saves only its own key, shows `loading` while in flight and is never optimistic.
    - Toasts: "Day-before reminders on/off", "15-minute reminders on/off", "Quiet-hours bypass on/off". A failure keeps the saved value and toasts `errorMessage(code)`, falling back to "Couldn't save. …".
    - The bypass is disabled, keeping its value, while the 15-minute reminder is off.
    - The helper uses the server's `quiet_hours` (or drops the times when it is null).
    - Loading shows a 3-row skeleton. An error shows "Couldn't load your meeting settings." with **Reload meeting settings**.
  - **SubscribeCalendar:**
    - Not active: the body text and a primary **Subscribe** (`CalendarOutlined`).
    - Active: "Subscribed since … · last fetched …" (or "· not fetched yet"), the helper line, **Regenerate link** (Popconfirm "Get a new calendar link?") and **Revoke link** (danger Popconfirm "Turn off your calendar link?", then the toast "Calendar link turned off.").
  - **CalendarLinkReveal:**
    - 720px, `closable={false}`, `mask={{ closable: false }}`, `keyboard={false}`, `destroyOnHidden`.
    - Contents: `OneTimeSecret` with the reveal copy; the **Add to Google Calendar** / **Open in Apple Calendar** anchors (new tab, `noopener noreferrer`, "(opens in a new tab)"); the Collapse with Google open; **I've copied the link** as the only exit.
    - The URLs live only in the owner's state: `req.reset()` runs right after `unwrap()`, `afterClose` drops them and refetches the status.
- **Bell** (D-17, D-21, U34-U36, Contract 11):
  - `isShown` and `targetOf` accept the five reasons.
  - Every row from the UI-SPEC table renders in `me.timezone`. A row has the **Meeting** (`CalendarOutlined`) or **Reminder** (`ClockCircleOutlined`) tag, and "(your time)" appears only when the organizer's wall time differs.
  - The RSVP reason is a 12px ellipsis second line. "A meeting notice." covers a gone meeting and any payload without what the sentence needs.
  - The 15-minute **Join** is a sibling of the `role="button"` inside the unread-tinted wrapper, for `https://` links only.
  - Links must match `^/meetings\?occ=\d{1,18}:\d{4}-\d{2}-\d{2}$` (and the meeting must be present), else they open `/meetings`.

## Task Commits

1. **Task 1 (tracer): My work Upcoming meetings:** `dd8f8b20` (feat)
2. **Task 2: Settings Meetings card:** `63a97105` (test, RED), `d264e464` (feat, GREEN)
3. **Task 3: bell meeting rows:** `235061a8` (test, RED), `07cd57f7` (feat, GREEN)

## Tracer feedback gate

Task 1 is `type="tracer"`, with `human_verify_mode` end-of-phase, auto-advance off and an automated-only `<verify>`. After the commit I re-ran the verify (`src/widgets/MyWork src/pages/MyWorkPage`: 73 passed, then lint and build). It passed, so I expanded to Task 2 with no checkpoint. Its 320px human check is in the 07-20 UAT list below.

## TDD Gate Compliance

- **Task 2:**
  - RED `63a97105`: `SubscribeCalendar.test.tsx` failed to import (no module), and 12 new or updated `SettingsPage` cases failed, including the card order.
  - GREEN `d264e464`: 60 of 60 passed.
  - **Mutation proof for the hygiene snapshot (T-07-62):** I copied the file to the scratchpad and restored it from there afterwards.
    - Without `req.reset()`, the hygiene test fails.
    - Without `setLink(null)` and with `destroyOnHidden={false}`, both the hygiene test and the close test fail.
- **Task 3:**
  - RED `235061a8`: 23 failing.
  - GREEN `07cd57f7`: 64 of 64. After GREEN I made one test-only fix: `Text strong` puts the class on the wrapper span, not the `<strong>`, so I dropped a wrong class assertion.
- **Task 1** is a tracer, not TDD. Its card tests passed on the first run with the implementation.
- **No REFACTOR commits.** None was needed.

## Decisions Made

See `key-decisions` in the frontmatter. In short:
- Join in the bell is offered until start + 60 min, because the bell knows no end.
- The removed notice uses the payload title.
- Google's link follows the UI-SPEC (`/r?cid=`).
- The 24h row has no closing period, as the UI-SPEC writes it.
- The feed status has its own loading and error copy.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] MyWorkPage tests answered 404 to the new `/meetings` request**
- **Found during:** Task 1
- **Issue:** the page tests serve 404 for unknown paths. The new card then rendered its error card, which broke three card-order and "no alert" assertions.
- **Fix:** the default `serve()` answers `/meetings` with `[]`. I added three page cases: the narrow order, the `lg` order (through a `matchMedia` spy) and a failed `/meetings` that leaves My work working.
- **Files modified:** `ui/src/pages/MyWorkPage/MyWorkPage.test.tsx` (not in the plan's file list)
- **Commit:** `dd8f8b20`

**2. [Rule 3 - Blocking] react-refresh lint on the card file**
- **Found during:** Task 1
- **Issue:** the card file exported non-component helpers.
- **Fix:** the helpers and constants are no longer exported.
- **Commit:** `dd8f8b20`

**3. [Rule 2 - Missing functionality] The bell has no meeting end for "while the meeting has not ended"**
- **Found during:** Task 3
- **Issue:** `NotificationMeeting` (07-10) carries no duration and the reminder payload no end.
- **Fix:** Join is offered until `start + 60 min` (`BELL_JOIN_WINDOW_MS`). I documented this in code and here, and left a backend hand-off. A UI-only plan does not change the schema.
- **Commit:** `07cd57f7`

**Total:** 3 auto-fixed (2 blocking, 1 missing functionality). No scope creep. No architectural change.

## Issues Encountered

- **Test copy:** AntD `Modal` in this version gives its dialog no accessible name from the title, and a `Button` with an icon includes the icon's label in its name. So the tests use `findByRole('dialog')` and `/Copy link/`.
- **Full suites:**
  - UI: 144 files, 2951 tests passed (baseline 2580). Lint and build are green. The known `TzPage` timing flake did not show up.
  - API: the full suite passed: 5287 passed, 3 deselected (the load test), in 9 min 7 s. No API file changed in this plan.

## Threat Flags

None. The plan's register covers every surface:
- **T-07-62:** owner state only, `reset()`, `afterClose`, `destroyOnHidden`, plus the snapshot test.
- **T-07-63:** anchors open in a new tab with `noopener noreferrer`, and exist only while the modal is open.
- **T-07-64:** the occ allow-list, and Join only for `https://` links.
- **T-07-65:** React text only, with the markup cases in the bell and the card.

No route, schema or storage was added.

## Known Stubs

None. Every surface reads its real route.

## Hand-offs for Later Plans

**07-20 (docs, UAT):**
- **CLAUDE.md "Where to find"** should list:
  - `ui/src/widgets/MyWork/UpcomingMeetingsCard.tsx`;
  - `ui/src/features/EditMeetingPrefs/` and `ui/src/features/SubscribeCalendar/` (the Settings Meetings card, the reveal);
  - the bell meeting rows in `ui/src/widgets/NotificationsPanel/`.
- **UAT backstops:**
  - **At 320px:** My work card rows with a 120-character unbroken title; the Settings Meetings buttons stacked full width; the reveal's quick buttons stacked and the URL wrapping with no side scroll; bell rows with a 300-character reason and a long name.
  - **Focus:** the reveal puts the focus on **Copy link**, through a mount effect. Check in a real browser that AntD's Modal focus does not take it back.
  - **Subscribe from real Google, Apple and Outlook accounts.** The Google button uses `/calendar/r?cid=`.
  - **Bell Join:** for a 15-minute reminder of a meeting longer than an hour, Join disappears from the bell an hour after the start. Check that this is acceptable.
- **Optional server follow-up:** add `duration_min` (or `end`) to `NotificationMeeting` so the bell's Join follows the real end. Then replace `BELL_JOIN_WINDOW_MS` with it.
- **MCP-SETUP «Созвоны»:** the calendar link is created in Settings → Meetings → **Subscribe**, so the 07-15 wording holds.

## Next Phase Readiness

All the phase's UI surfaces are in place. 07-20 (docs and UAT) can proceed, and nothing blocks it.

## Self-Check: PASSED

- All 6 created files exist.
- All 5 task commits (`dd8f8b20`, `63a97105`, `d264e464`, `235061a8`, `07cd57f7`) are ancestors of HEAD.
- The acceptance greps hit: `UpcomingMeetingsCard` placement and export, "Couldn't load your meetings.", `id="meetings"`, `destroyOnHidden`, `ulcal_` in the test, 13 meeting-reason lines in `types.ts`, and "A meeting notice.".
- UI: 2951 tests passed, plus lint and build. API: 5287 passed.
