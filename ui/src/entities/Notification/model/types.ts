export type EventKind =
  | 'CREATE' | 'EDIT' | 'STATUS_CHANGE' | 'ASSIGNEE_CHANGE' | 'LABEL_CHANGE' | 'AREA_CHANGE'
  | 'PRIORITY_CHANGE' | 'TYPE_CHANGE' | 'COMMENT_ADD' | 'COMMENT_EDIT' | 'COMMENT_DELETE'
  | 'ATTACHMENT_ADD' | 'ATTACHMENT_DELETE' | 'CLOSE' | 'REOPEN' | 'WATCH' | 'UNWATCH'
  | 'CYCLE_CHANGE'   // payload {from, to, reason: plan | auto_add | carry_over} (D-13)
  // payload {change: linked | revert_linked | unlinked | review_changed | ci_changed |
  // linked_manually | review_requested, kind: pr | branch, repo, pr, ref, title, review, ci,
  // source} (D-17; review_requested: Phase 6 D-07)
  | 'GIT_LINK'
  | 'PHASE_CHANGE'   // payload {from, to}: the phase numbers at the time ('5.2'), null for none (D-05)
  | 'TZ_CHANGE'   // payload {added, removed}: ТЗ codes (D-10)

export interface ActivityEvent {
  id: number
  ticket_id: number
  ticket_key: string   // UL-42, computed by the server (D-01)
  actor_id: number | null
  kind: EventKind
  payload_json: Record<string, unknown>
  created_at: string
}

// Why this user got the notification (D-21): mention > review_requested > blocked_on_you >
// assigned > watching. `blocked_on_you` (Phase 6 D-07) is a GitHub notice to the assignees (CI
// failing, changes requested); `review_requested` is a PR review request to the mapped reviewer.
// `report_reminder` (D-06) is the Friday notice with no ticket event behind it; `member_joined`
// (D-21, D-32) is the leads' notice that someone registered themselves; `daily_reminder` (D-16)
// is the 13:00 weekday nudge to a member who has not posted today's daily.
export type NotificationReason =
  | 'mention'
  | 'review_requested'
  | 'blocked_on_you'
  | 'assigned'
  | 'watching'
  | 'report_reminder'
  | 'member_joined'
  | 'daily_reminder'

// The account an event-less notice is about (`member_joined`: who registered).
export interface NotificationSubjectUser {
  id: number
  username: string
  name: string
  github_login: string | null
}

export interface Notification {
  id: number
  user_id: number
  event_id: number | null   // null for an event-less notice (`report_reminder`, `member_joined`)
  reason?: NotificationReason
  read_at: string | null
  created_at: string
  event: ActivityEvent | null
  link?: string | null      // in-app path of an event-less notice (`/report?cycle=2026-W46`)
  // Set for `member_joined`; null when that account is gone (and for every other reason).
  subject_user?: NotificationSubjectUser | null
}
