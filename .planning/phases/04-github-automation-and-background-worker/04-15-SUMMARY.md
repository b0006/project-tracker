---
phase: 04-github-automation-and-background-worker
plan: 15
subsystem: ui
tags: [ui, github, pr-badge, notifications, report-reminder, describe-event, gh-05, rep-05, d-06, d-17, d-25]
status: complete

requires:
  - phase: 04-github-automation-and-background-worker
    provides: "04-07: generated PrSummary + `pr` on ticket rows; 04-01: event-less report_reminder notifications with `link`; 04-13: entities/GitHub barrel (PrStateTag, ReviewTag, CiTag)"
provides:
  - "entities/GitHub `PrBadge({pr})`: one outlined state tag + compact Changes requested / CI failing while the PR is open; aria-label and tooltip built from the summary; null renders nothing"
  - "Ticket.pr?: PrSummary | null on the hand-written Ticket type"
  - "KanbanBoard badge row: mid-cycle, carried or pr; TicketList Title cell carries the PR badge"
  - "Notification: reason 'report_reminder', event_id/event nullable, link?: string | null; EventKind 'GIT_LINK'"
  - "describeEvent: GitHub actor fallback (GITHUB_ACTOR exported), STATUS_CHANGE '· from PR #n' / '· from branch ref', GIT_LINK summaries, KIND_LABEL.GIT_LINK 'GitHub update'"
  - "NotificationsPanel: report_reminder row (Report tag + D-06 sentence), click opens n.link when it is a /report path (else /report), marks read"
affects: [04-16, activity-timeline, recent-activity-panel, my-work]

actuals:
  tokens: 9500
  tasks: 2
  commits: 4
plan_head_before: bad04716e6206814bce415e2818e436187fa85eb
plan_head_after: f2bb3c9af8d9068913aabdc254c93d85d2e4db8d

tech-stack:
  added: []
  patterns:
    - "Badge reads only the summary fields it needs (count/state/review/ci); untrusted extra fields on the row never render"
    - "Event-less notification rows: branch on `n.event` presence, whitelist the reason, validate the in-app link against a path regex before navigating"
    - "dnd-kit backstop test in jsdom: pointerDown on the inner element + pointerMove on document > activation distance, then assert the card's `cursor: grabbing`"

key-files:
  created:
    - ui/src/entities/GitHub/ui/PrBadge.tsx
    - ui/src/entities/GitHub/GitHub.test.tsx
  modified:
    - ui/src/entities/GitHub/index.ts
    - ui/src/entities/Ticket/model/types.ts
    - ui/src/widgets/KanbanBoard/KanbanBoard.tsx
    - ui/src/widgets/KanbanBoard/KanbanBoard.test.tsx
    - ui/src/widgets/TicketList/TicketList.tsx
    - ui/src/widgets/TicketList/TicketList.test.tsx
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/index.ts
    - ui/src/entities/Notification/lib/describeEvent.ts
    - ui/src/entities/Notification/lib/describeEvent.test.ts
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx

key-decisions:
  - "PrBadge appends the review word to the aria-label only for an open (ready) PR, as the UI-SPEC table shows; merged/closed read just their state"
  - "The compact Changes requested / CI failing tags show only while the PR is open (ready or draft): on a merged or closed PR they are no longer actionable (UI-SPEC 'only the ones that need action')"
  - "The compact action tags reuse ReviewTag / CiTag compact from 04-13 (one source of GitHub tag colours and icons)"
  - "GitHub actor fallback: `source === 'github'` and nameOf returned the `#id` miss of useUsersById -> 'GitHub'; a miss on any other event keeps '#id'"
  - "STATUS_CHANGE suffix only when payload.source === 'github'; PR wins over branch; a reconcile move with neither gets no suffix"
  - "GIT_LINK covers every server change: linked / revert_linked (PR or branch), unlinked ('unlinked PR #12', not in the spec but sent by the server), review_changed (approved / changes requested / review needed), ci_changed (CI failing / passed / running), linked_manually; anything else, or a missing PR number / ref, reads 'GitHub update'"
  - "The reminder link is accepted when it matches ^/report(?:[?/]|$); anything else (external URL, /reporting, /tickets/…, null) goes to getRouteReport()"
  - "An event-less notification with a reason other than report_reminder is skipped in the drawer rather than shown with the reminder copy"
  - "describeEvent is shared, so the timeline and the dashboard's watched-updates panel get the GitHub copy too, with no change in those widgets"

duration: 8min
completed: 2026-11-08
---

# Phase 4 Plan 15: PR badge, bell report reminder and GitHub event copy Summary

**`PrBadge` (one outlined state tag plus compact Changes requested / CI failing) on board cards and ticket list rows, an event-less `report_reminder` row in the bell that opens `/report`, and plain-words GitHub copy in `describeEvent` credited to the teammate or to "GitHub".**

## Performance

- **Duration:** about 8 min (2026-11-08T05:29:49Z to about 05:38Z, not counting the 1 m 48 s backend suite)
- **Tasks:** 2 (each with a RED test commit then a GREEN feat commit)
- **Files:** 2 created, 12 modified

## Accomplishments

- **Board and list (GH-05, D-25, U8/U9):** a card or row with a `pr` summary shows `Draft PR` / `PR open` / `Merged` / `PR closed`. The aria-label is built from the summary (`Pull request: open, review needed, CI failing`) and so is the tooltip (`2 pull requests. Most advanced: open. Review: approved. CI: passed.`). A card without `pr`, mid-cycle or carry badges has no badge row. The badge has no pointer handlers and no tabindex. The dnd-kit sensor test shows a drag that starts on the badge still activates the card drag, and the same test fails if a `stopPropagation` is added to the badge.
- **Bell (REP-05, D-06, U27):** the `report_reminder` row shows a neutral `Report` tag (`FileTextOutlined`) and the sentence "Your weekly report draft is ready — review and submit it." Clicking it marks it read and opens the server's `/report?cycle=…` link. Any link that isn't a /report path falls back to `/report`. Rows with an event behave as before.
- **History copy (D-17, U28):** the github system user is credited as `GitHub`. A GitHub move reads `status IN_PROGRESS → IN_REVIEW · from PR #12` (or `· from branch …`). Each GIT_LINK `change` has its own short sentence, and `KIND_LABEL.GIT_LINK` is `GitHub update`.

## Task Commits

1. **Task 1 (tracer): PR badge on board cards and list rows.** RED `e955367`, GREEN `7fd8182`. The tracer gate re-ran verify (45/45, build and lint clean) before Task 2.
2. **Task 2: bell reminder and GitHub copy.** RED `d2ffe47`, GREEN `f2bb3c9`.

## Files Created/Modified

- `ui/src/entities/GitHub/ui/PrBadge.tsx` (new): the badge.
- `ui/src/entities/GitHub/GitHub.test.tsx` (new): states, aria-labels, tooltip copy, null, the markup-field guard, not focusable.
- `ui/src/entities/GitHub/index.ts`: exports `PrBadge`.
- `ui/src/entities/Ticket/model/types.ts`: `pr?: PrSummary | null` (the 04-07 handoff).
- `ui/src/widgets/KanbanBoard/KanbanBoard.tsx` + test: the badge row condition and placement, plus the drag backstop.
- `ui/src/widgets/TicketList/TicketList.tsx` + test: the Title cell badge.
- `ui/src/entities/Notification/model/types.ts`, `index.ts`: nullable event, `link`, `report_reminder`, `GIT_LINK`, `GITHUB_ACTOR`.
- `ui/src/entities/Notification/lib/describeEvent.ts` + test: the actor fallback, status suffix, GIT_LINK summaries and the markup-ref test.
- `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx` + test: the reminder row, link validation, mark read, skipping unknown event-less rows, the GitHub actor in the bell.

## Verification

- UI: `npm --prefix ui test`: **75 files, 743 tests passed**. `npm --prefix ui run build`: clean (tsc -b and vite). `npm --prefix ui run lint`: clean.
- Backend (untouched): `cd api && .venv/bin/python -m pytest -q`: **1776 passed**.
- Acceptance greps: `PrBadge` appears in KanbanBoard.tsx and TicketList.tsx, imported from `@/entities/GitHub`. `onPointerDown|tabIndex` has no hits in PrBadge.tsx. `report_reminder` appears in types.ts and NotificationsPanel.tsx. The D-06 sentence is in NotificationsPanel.tsx. `GIT_LINK` appears in describeEvent.ts. No `dangerouslySetInnerHTML` in the touched slices.
- No package added; `package-lock.json` is unchanged (T-04-SC).

## Decisions Made

See `key-decisions` in the frontmatter. These are YOLO-run resolutions of points the spec left open: action tags only while the PR is open, `unlinked` copy, the review/CI words for `review_required` / `pending`, the reminder link regex, and skipping unknown event-less rows.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] ResizeObserver polyfill in the new GitHub.test.tsx**
- **Found during:** Task 1 GREEN
- **Issue:** the AntD Tooltip threw `ResizeObserver is not defined` in jsdom, so the tooltip-copy tests could not find the popup.
- **Fix:** added the same no-op `ResizeObserver` shim that KanbanBoard.test.tsx and NotificationsPanel.test.tsx already use.
- **Files modified:** ui/src/entities/GitHub/GitHub.test.tsx
- **Commit:** 7fd8182

**2. [Rule 2 - Correctness] Unknown event-less notifications are skipped**
- **Found during:** Task 2
- **Issue:** once `event` is nullable, an event-less row with a reason this build doesn't know would either crash or be labelled as the report reminder.
- **Fix:** the drawer filters to rows with an event or `reason === 'report_reminder'` (tested).
- **Files modified:** ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx and its test
- **Commit:** f2bb3c9

Otherwise the plan was executed as written. The plan said "starts with `/report`"; the check is a stricter `^/report(?:[?/]|$)`, so `/reporting` is refused too.

## Issues Encountered

- The unread count from `/notifications/unread-count` still counts an unknown event-less row that the drawer skips. Today the server only sends `report_reminder` event-less rows, so nothing is affected.

## Known Stubs

None.

## Threat Flags

None. No new network surface. T-04-54 is handled: every GitHub string is React text, the badge renders only the summary fields, and markup-ref tests cover describeEvent and the badge.

## Next Phase Readiness

- The drag-from-badge backstop is automated. The UI-SPEC still lists a hand check at verify time.
- The ActivityTimeline and RecentActivityPanel pick up the GitHub copy through the shared `describeEvent`; nothing else to wire.

## Self-Check: PASSED

- FOUND: ui/src/entities/GitHub/ui/PrBadge.tsx, ui/src/entities/GitHub/GitHub.test.tsx
- FOUND commits: e955367, 7fd8182, d2ffe47, f2bb3c9 (all ancestors of HEAD)
