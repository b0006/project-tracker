---
phase: 03-friday-report-and-team-dashboard
plan: 04
subsystem: notifications
tags: [mentions, notifications, log_event, antd-mentions, react, fastapi]

requires:
  - phase: 03-01
    provides: notifications.reason column (migration 0011, default watching)
  - phase: 03-03
    provides: wave 3 baseline (team report), MCP surface at 21 tools
provides:
  - services/mentions.py (MENTION_RE, strip_code, mention_tokens, resolve_mentions)
  - log_event(extra_recipients=...) with REASON_RANK precedence; every Notification carries a reason
  - mention hook in comment_service.add_comment and edit_comment (edit pings only added names)
  - COMMENT_ADD payload mentions; COMMENT_EDIT payload excerpt + mentions
  - NotificationResponse.reason (REST) and UI Notification.reason
  - bell row "{Actor} mentioned you" + excerpt, Flex rows instead of AntD List
  - MarkdownEditor mentions prop (AntD Mentions) used by CommentForm and the CommentsFeed edit editor
affects: [03-05 my_work "waiting on you", phase 4 review_requested, phase 6 Telegram delivery]

actuals:
  tokens: 15300
  tasks: 3
  commits: 5
plan_head_before: 0dd6586d8ce242a43e2463cb01c0f4b44dfbfebb
plan_head_after: 4ebeb44f731de9dfab8cd56bcdd194b49ec4d8ad

tech-stack:
  added: []
  patterns:
    - "Fan-out reasons: recipients are dict[user_id, reason]; _put keeps the best REASON_RANK; extras merge before the actor is removed"
    - "Mentions arrive in log_event only as extra_recipients; services never build Notification rows"
    - "AntD Mentions behind an opt-in editor prop; caret insertion through ref.nativeElement.querySelector('textarea')"

key-files:
  created:
    - api/src/services/mentions.py
    - api/src/tests/test_mentions.py
    - api/src/tests/test_mention_parser.py
    - ui/src/features/MarkdownEditor/MarkdownEditor.test.tsx
    - ui/src/features/CommentForm/CommentForm.test.tsx
  modified:
    - api/src/services/event_logger.py
    - api/src/services/comment_service.py
    - api/src/schemas/event.py
    - api/src/api/v1/notifications.py
    - api/openapi.json
    - ui/src/entities/Notification/model/types.ts
    - ui/src/entities/Notification/index.ts
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx
    - ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx
    - ui/src/features/MarkdownEditor/MarkdownEditor.tsx
    - ui/src/features/CommentForm/CommentForm.tsx
    - ui/src/widgets/CommentsFeed/CommentsFeed.tsx
    - docs/ARCHITECTURE.md
    - CHANGELOG.md

key-decisions:
  - "MENTION_RE gains a negative lookahead (?![A-Za-z0-9._-]) so a 33-character token is rejected instead of truncated to 32 (the plan's regex alone would match its first 32 characters)"
  - "Trailing-punctuation retry: an exact stored match wins (a real user named dave. is reached as typed); only an unresolved token ending in . - _ is retried without the tail"
  - "Unknown reasons rank below watching in REASON_RANK (99), so a future reason never outranks a known one by accident"
  - "Popup cap of 8 visible rows is set through the Mentions component token dropdownHeight (8 × controlHeight + padding) in a local ConfigProvider; the list scrolls beyond that"
  - "Mentions filter is a case-insensitive substring match on username or name (the AntD default style), so @iv offers olivia, ivan and a name containing Iv"

requirements-completed: [MENT-01]

coverage:
  - id: D1
    description: "@username in a comment (REST or MCP add_comment) gives that active user one bell notification with reason mention, even when not watching; no watcher row added; author never notified"
    requirement: MENT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_mention_rings_a_non_watcher_once_with_reason_mention"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_mcp_add_comment_mentions_the_same_way"
        status: pass
    human_judgment: false
  - id: D2
    description: "Reason precedence mention > review_requested > assigned > watching; watcher+mention and assignee+mention get one mention row; notify=False writes nothing with extras; actor removed from extras; existing callers keep assigned/watching"
    requirement: MENT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_watcher_who_is_mentioned_gets_one_mention"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_notify_false_writes_nothing_even_with_extras"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_status_change_reasons_and_silent_auto_add"
        status: pass
    human_judgment: false
  - id: D3
    description: "Parser ignores code (inline, ``` and ~~~ fences, unclosed fences), e-mails, @@name, Cyrillic-glued names and over-long tokens; unknown/inactive/self dropped; @ivan. retried"
    requirement: MENT-01
    verification:
      - kind: unit
        ref: "api/src/tests/test_mention_parser.py"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_resolver_drops_unknown_inactive_and_the_author"
        status: pass
    human_judgment: false
  - id: D4
    description: "Editing a comment pings only newly added names; COMMENT_EDIT payload has excerpt (120 chars) and the added mentions; non-author edit still 403"
    requirement: MENT-01
    verification:
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_edit_notifies_only_added_names"
        status: pass
      - kind: integration
        ref: "api/src/tests/test_mentions.py#test_typo_fix_pings_nobody_new"
        status: pass
    human_judgment: false
  - id: D5
    description: "REST NotificationResponse.reason; bell renders '{Actor} mentioned you' + one-line excerpt for mention, describeEvent summary otherwise; HTML excerpt rendered as text"
    requirement: MENT-01
    verification:
      - kind: automated_ui
        ref: "ui/src/widgets/NotificationsPanel/NotificationsPanel.test.tsx"
        status: pass
    human_judgment: false
  - id: D6
    description: "Comment editors offer @ autocomplete (active users except me, filter, keyboard pick without submit, no-match copy, spinner), paste upload still works, ticket body editor unchanged, new placeholder and helper line"
    requirement: MENT-01
    verification:
      - kind: automated_ui
        ref: "ui/src/features/MarkdownEditor/MarkdownEditor.test.tsx"
        status: pass
      - kind: automated_ui
        ref: "ui/src/features/CommentForm/CommentForm.test.tsx"
        status: pass
    human_judgment: false
  - id: D7
    description: "Look and feel of the mentions popup and the bell's mention row in a real browser (row height, 8-row scroll cap, dark theme)"
    verification: []
    human_judgment: true
    rationale: "jsdom does not lay out the popup; visual fit and the scroll cap need a human glance"

duration: 12 min
completed: 2026-11-07
status: complete
---

# Phase 3 Plan 04: @mentions Summary

**`@username` in a comment now rings that teammate's bell with "mentioned you", even if they don't watch the ticket. Mentions go through `log_event(extra_recipients=…)`, and each notification carries a `reason`. Mentions inside code don't count, and editing a comment pings only the names the edit adds. Comment editors suggest teammates as you type `@`.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-11-07T20:07:26Z
- **Completed:** 2026-11-07T20:19:30Z
- **Tasks:** 3 (1 tracer, 2 TDD)
- **Files modified:** 19

## Accomplishments

- `log_event` builds recipients as `{user_id: reason}` using `REASON_RANK` (`mention > review_requested > assigned > watching`). It merges `extra_recipients`, drops the actor and writes `Notification(..., reason=reason)`. Existing callers are unchanged, and `notify=False` still writes nothing.
- `services/mentions.py`: a pure parser (`MENTION_RE` with lookbehind and lookahead, `strip_code` for inline code and ```/~~~ fences, case-insensitive dedupe) plus one resolver query (active users only, author dropped, `.`/`-`/`_` tail retry).
- `comment_service`: `add_comment` notifies the mentioned people. `edit_comment` compares the old and new bodies and notifies only the added names. Payloads: `COMMENT_ADD {comment_id, excerpt, mentions}` and `COMMENT_EDIT {comment_id, excerpt, mentions}`. Nobody is subscribed as a watcher by a mention.
- REST `GET /notifications` returns `reason`. In the bell, a mention row shows **{Actor}** mentioned you plus a one-line secondary excerpt (React text). The drawer's rows are now `Flex` instead of AntD `List`.
- `MarkdownEditor mentions` (AntD `Mentions`) is used in the new-comment form and the comment edit editor. The ticket body editor still uses the plain textarea. The comment form has the new placeholder and a helper line linked with `aria-describedby`.

## Task Commits

1. **Task 1 (tracer): @bob rings Bob's bell with "mentioned you"**: `b7a031c` (feat)
2. **Task 2: mentions ping the right people exactly once**: RED `f1ec85e` (test), GREEN `5bf6cc0` (feat)
3. **Task 3: @ autocomplete in comment editors**: RED `890920c` (test), GREEN `4ebeb44` (feat)

**Plan metadata:** see the docs(03-04) commit that adds this file.

## Files Created/Modified

- `api/src/services/mentions.py`: parser and resolver
- `api/src/services/event_logger.py`: `REASON_RANK`, `_put`, `extra_recipients`, reason on every row
- `api/src/services/comment_service.py`: mention hook on add and edit (`old_body` diff)
- `api/src/schemas/event.py`, `api/src/api/v1/notifications.py`, `api/openapi.json`: `NotificationResponse.reason` (codegen leaves the generated client unchanged, since notifications use hand-written RTK endpoints)
- `api/src/tests/test_mentions.py` (18 tests), `api/src/tests/test_mention_parser.py` (25 cases)
- `ui/src/entities/Notification/model/types.ts`, `index.ts`: `NotificationReason`, `Notification.reason?`
- `ui/src/widgets/NotificationsPanel/NotificationsPanel.tsx` and `.test.tsx`: mention row, unknown/missing reason rows, XSS backstop
- `ui/src/features/MarkdownEditor/MarkdownEditor.tsx` and `.test.tsx`: `mentions` prop, 7 tests
- `ui/src/features/CommentForm/CommentForm.tsx` and `.test.tsx`, `ui/src/widgets/CommentsFeed/CommentsFeed.tsx`: call sites, placeholder, helper line
- `docs/ARCHITECTURE.md` (request flow 2: reasons, extra_recipients, mentions), `CHANGELOG.md` (@mentions bullet under 0.9.0)

## Decisions Made

See `key-decisions` in the frontmatter. In short: a lookahead so over-long tokens are rejected, not cut. The exact username is tried first, then the punctuation retry. Unknown reasons rank last. The popup cap comes from the `dropdownHeight` component token. The filter is a substring match on username or name.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] The plan's `MENTION_RE` would truncate a 33-character token instead of rejecting it**
- **Found during:** Task 2 (RED parser case `"@" + "x" * 33`)
- **Issue:** `(?<![\w@])@([A-Za-z0-9._-]{2,32})` matches the first 32 characters of a longer run, so it could notify someone whose username is a 32-character prefix.
- **Fix:** Added a negative lookahead `(?![A-Za-z0-9._-])`. `MENTION_RE` is still the exported name.
- **Files modified:** api/src/services/mentions.py
- **Verification:** `test_mention_parser.py` length cases
- **Committed in:** 5bf6cc0

**2. [Rule 2 - Missing test] Added `ui/src/features/CommentForm/CommentForm.test.tsx`, which is not in the plan's file list**
- **Found during:** Task 3
- **Issue:** The behaviour "The comment form shows the new placeholder and the helper line" had no test home. Putting it in `MarkdownEditor.test.tsx` would mean one feature importing another (FSD).
- **Fix:** A small co-located CommentForm test. It also checks that the helper line is linked with `aria-describedby` (`MarkdownEditor` gained a `describedBy` prop for that).
- **Committed in:** 890920c (RED), 4ebeb44 (GREEN)

**3. [Process] For the Task 3 TDD gate, the implementation was drafted before the tests**
- The RED state was proven honestly. The implementation was copied to the scratchpad, the three source files were restored with `git checkout -- <file>`, and the new tests ran against the old code: 6 of 8 failed. The 2 that passed (paste upload, plain mode) are regression guards. The test-only commit `890920c` was made, then the implementation was restored and committed as GREEN `4ebeb44`.

---

**Total deviations:** 2 auto-fixed (1 bug, 1 missing test) plus 1 process note. **Impact:** the regex change tightens T-03-17; no scope creep.

## Issues Encountered

- rc-mentions starts its popup only on the `@` keyup, or when the typed text already matches an option. The no-match test therefore types `@`, `@z`, `@zz` key by key, as a person would.

## Verification (final)

- Backend: `pytest -q`: **933 passed**. `ruff check` and `ruff format --check`: clean (129 files).
- UI: `npm test`: **61 files, 504 tests passed**. `npm run build`: clean. `npm run lint`: 0 problems.
- Contract: re-exporting `openapi.json` and running codegen gives no diff.
- Acceptance greps for all three tasks pass. For example, `comment_service` contains no `Notification(` or `Watcher(` and no `_add_watcher`, and `NotificationsPanel` has no AntD `List`.

## Threat Flags

None. The new surface matches the plan's threat model: T-03-16/17 (parser and resolver), T-03-18 (React text excerpt plus the backstop test), T-03-20 (`extra_recipients` only).

## User Setup Required

None. No external service configuration is required.

## Next Phase Readiness

- 03-05 can read unread `reason = 'mention'` notifications for "waiting on you". The `COMMENT_ADD`/`COMMENT_EDIT` payloads carry `excerpt` for its one-line preview.
- Phase 4 can pass `extra_recipients={uid: "review_requested"}`. The rank is already defined, and the bell falls back to the `describeEvent` summary until that phase adds copy for it.

## Self-Check: PASSED

- Files: mentions.py, test_mentions.py, test_mention_parser.py, MarkdownEditor.test.tsx and CommentForm.test.tsx all exist.
- Commits: b7a031c, f1ec85e, 5bf6cc0, 890920c and 4ebeb44 are all ancestors of HEAD.
