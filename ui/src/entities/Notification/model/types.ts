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
  // payload {added, removed}: ticket keys, on the needing ticket only (Phase 9 D-06); mirrors
  // api/src/core/enums.py
  | 'DEPENDENCY_CHANGE'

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
// is the 13:00 weekday nudge to a member who has not posted today's daily. The five meeting
// reasons (Phase 7 D-21) are event-less too: the worker's `meeting_notify` job writes them with a
// `meeting` and a `payload` (07-10..07-12).
export type NotificationReason =
  | 'mention'
  | 'review_requested'
  | 'blocked_on_you'
  | 'assigned'
  | 'watching'
  | 'report_reminder'
  | 'member_joined'
  | 'daily_reminder'
  | 'meeting_created'
  | 'meeting_changed'
  | 'meeting_cancelled'
  | 'meeting_reminder'
  | 'meeting_rsvp'

/** The five meeting reasons (D-21), in the order of the UI-SPEC bell table. */
export const MEETING_REASONS: readonly NotificationReason[] = [
  'meeting_created',
  'meeting_changed',
  'meeting_cancelled',
  'meeting_reminder',
  'meeting_rsvp',
]

// The occurrence a meeting notice names, as it stands now (R1 WR-06, computed on read): a move,
// skip or cancel since the notice shows here. Instants are UTC.
export interface NotificationOccurrence {
  /** `scheduled` | `moved` | `skipped` | `cancelled`. */
  status: string
  start: string
  end: string
}

// The meeting a meeting notice is about (D-21); null when it is gone or the reader may no longer
// see it (D-09). `call_url` is the live, visibility-filtered link; `tz` the organizer's zone.
export interface NotificationMeeting {
  id: number
  title: string
  call_url: string | null
  tz: string
  /** `once` | `weekly` | `biweekly`. */
  recurrence: string
  /** The series' length in minutes. */
  duration_min: number
  /** The series is cancelled (its occurrences held before the cancel keep their own status). */
  cancelled: boolean
  /** The occurrence the payload names, now; null when it names none or the date is gone. */
  occurrence: NotificationOccurrence | null
}

// The meeting notice's details as the worker wrote them for this reader (07-11, 07-12). Instants
// are UTC `YYYY-MM-DDTHH:MM:SSZ`; every key may be missing on an older row, so readers check.
export interface NotificationMeetingPayload {
  /** `occurrence` | `series` | `removed` (taken off the attendees). */
  scope?: string
  /** The occurrence's original date in the organizer's zone, `YYYY-MM-DD`. */
  occurrence_date?: string
  start?: string
  /** The time before a move; null for creates, cancels and restores (back on). */
  old_start?: string | null
  /**
   * `meeting_changed`: `moved` (one occurrence, from `old_start`), `back_on` (a skipped one happens
   * again) or `retimed` (the series' time). Missing on notices written before R1: there an
   * occurrence notice with `old_start: null` is back on.
   */
  change?: string
  /** A snapshot of the title when the notice was written. */
  title?: string
  recurrence?: string
  /** `removed` only: the dates the reader no longer attends. */
  lost_dates?: string[]
  /** `meeting_reminder`: `24h` | `15m`. */
  lead?: string
  /** `meeting_rsvp`: the answer (`cant`) and its reason, if any. */
  response?: string
  reason?: string | null
}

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
  // Set for `member_joined` and `meeting_rsvp` (who answered); null when that account is gone
  // (and for every other reason).
  subject_user?: NotificationSubjectUser | null
  // Set for the five meeting notices (D-21); null when the meeting is gone or hidden from the reader.
  meeting?: NotificationMeeting | null
  payload?: NotificationMeetingPayload | null
}
