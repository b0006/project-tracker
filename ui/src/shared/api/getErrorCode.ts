/**
 * The one place that turns an API error into user-facing copy (UI-SPEC "Error code → copy
 * map", pattern library §3.7). The UI never shows the server's raw `detail`: it reads the
 * stable `code` from the `{detail, code}` body and looks the copy up here. Unknown codes get
 * GENERIC_ERROR.
 *
 * Besides the server codes, getErrorCode() returns three client-side codes so callers need no
 * status checks of their own: `rate_limited` (HTTP 429), `network_error` (the request never
 * got an answer), and a schema-level 422 is folded into the domain code for the same field
 * (`username` → `username_invalid`, `email` → `email_invalid`, …; see VALIDATION_FIELD_CODE). A
 * password field's 422 is `password_too_long` for an over-long value and `password_too_short`
 * otherwise; /login shows either as `invalid_credentials`.
 */

export const GENERIC_ERROR = 'Something went wrong. Try again.'

const ERROR_COPY: Record<string, string> = {
  username_taken: 'Username already taken, regardless of letter case. Choose a different one.',
  username_invalid: 'Use 2–32 letters, numbers, dots, dashes or underscores.',
  last_lead: 'The team needs at least one lead. Make someone else a lead first.',
  invalid_current_password: 'That password is incorrect.',
  password_too_short: 'Use at least 10 characters.',
  // A client-side code: the schema's 200-character cap on a password field (see getErrorCode).
  password_too_long: 'Use at most 200 characters.',
  password_matches_username: "Your password can't be the same as your username.",
  password_reused: 'Choose a password different from your current one.',
  cannot_deactivate_self: "You can't deactivate your own account.",
  cannot_reset_self: 'Change your own password in Settings.',
  forbidden: 'Only a lead can do that.',
  // The identifier can be a username or an email (D-05).
  invalid_credentials: 'Invalid username, email or password.',
  account_deactivated: 'Your account is deactivated.',
  session_revoked: "You've been logged out.",
  // Every rate-limited step: password sign-in, email links, codes, registration (D-12, A11).
  rate_limited: 'Too many attempts. Wait a few minutes and try again.',
  network_error: "Couldn't reach the server. Check your connection and try again.",
  invalid_ticket_key: 'Use a ticket key like UL-42, or just the number.',
  not_found: "We couldn't find that. It may have been deleted.",
  already_taken: 'Someone else already took this ticket. Pick another one.',
  ticket_closed: 'This ticket is already closed.',
  invalid_cycle_key: 'Cycle keys look like 2026-W46.',
  cycle_read_only: "Past cycles can't be changed.",
  cycle_not_active: 'Only the active cycle can be closed.',
  invalid_plan:
    "That plan can't be applied. A ticket can't be both added and removed, and each list takes at most 200 tickets.",
  invalid_labels: 'A ticket can have at most 20 labels, each up to 50 characters long.',
  // Friday report (D-09). The unknown keys themselves come from the body's `keys` field
  // (getErrorKeys), never interpolated into this copy.
  unknown_ticket_keys:
    "Some ticket keys in your report don't exist. Fix or remove them, then submit again.",
  problems_required: 'Write a few words about what got in the way. If nothing did, write «Нет».',
  report_too_long:
    'Your report is too long. Each section can have up to 4,000 characters and the whole report up to 10,000.',
  stale_draft:
    'This draft changed somewhere else, for example in another tab or your AI client. Reload it to get the latest version.',
  // GitHub (Phase 4): a resync or a manual link that reached GitHub and failed. The server's
  // detail never reaches the UI; nothing was changed in all three cases.
  github_unavailable: "GitHub didn't answer. Nothing was changed; try again in a minute.",
  github_token_rejected:
    "GitHub refused the server's token. Check the token on the server, or resync without it.",
  github_rate_limited: 'GitHub is rate-limiting the tracker. Try again in a few minutes.',
  invalid_pr_url: "Give a pull request URL from the team's GitHub org.",
  pr_not_found:
    "GitHub has no such pull request, or the server's token can't see that repository. Check the PR number.",
  // GitHub handles on the Users page (D-19). The two github_login_* codes show as field errors.
  github_login_invalid:
    'GitHub handles use letters, numbers and single dashes, up to 39 characters.',
  github_login_taken: 'Another account already has this GitHub handle.',
  unmapped_account_not_found: 'That account was already mapped or dismissed.',
  system_user: "The GitHub account is built in and can't be changed.",
  // The lead's DB schema Resync on /github (Phase 11, D-16) while DB_SCHEMA_REPO is empty.
  db_schema_off: 'The DB schema page is off on this server (DB_SCHEMA_REPO is empty).',
  // Sign-in links, registration and contact details (Phase 5.1). `invalid_link` is one line for
  // every cause (unknown, used, expired, wrong code), so it never tells which (D-07).
  invalid_link: 'This sign-in link or code is invalid or has expired. Ask for a new one.',
  not_org_member:
    'This GitHub account is not in the ulbi-project-group-12 organization. Ask your team lead to add you, then try again.',
  registration_unavailable:
    'Registration is temporarily unavailable. Try again later or ask your team lead.',
  github_account_taken:
    'This GitHub account already has a tracker account. Sign in instead, or ask your team lead.',
  email_taken: 'Another account already uses this email.',
  email_invalid: 'Enter a valid email address, like ivan@example.com.',
  telegram_taken: 'Another account already uses this Telegram username.',
  telegram_invalid: 'Telegram usernames use 5–32 letters, numbers or underscores.',
  email_already_verified: 'Your email is already confirmed.',
  // The confirmation resend for an account with no email (05.1-08); the UI hides the action then.
  email_missing: 'Add an email in Settings first.',
  // Docs (Phase 5, UI-SPEC U35). The editor puts the path, label, status and title codes on
  // their fields; the others are toasts or alerts.
  doc_read_only: 'This page is maintained in the repo. Change it with a pull request.',
  stale_doc: 'Someone else saved this page. Reload to see their version.',
  invalid_doc_path:
    'Use lowercase letters, numbers and dashes, up to 4 parts separated by /. conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs.',
  doc_path_taken: 'A page already has this path. Open it, or pick another path.',
  invalid_doc_status:
    'ADRs need a status: proposed, accepted or superseded. A superseded ADR needs the ADR that replaces it.',
  invalid_spec_labels: 'Spec labels look like spec:login, up to 10 of them.',
  doc_too_long: 'This page is too long. Split it into smaller pages.',
  invalid_doc_title: 'Give the page a title, under 200 characters.',
  invalid_doc_visibility: 'Pick who can see the page: everyone or leads only.',
  invalid_change_note: 'Keep the change note under 200 characters.',
  // Doc comments (05-11): an empty or over-long body (the server's 1..100,000 after trimming).
  invalid_comment: 'A comment needs some text, up to 100,000 characters.',
  // Telegram (Phase 6, D-25). One line per code; the surfaces add no detail of their own.
  // No bot token, or the bot name is not cached yet: linking and posting wait (503, D-26).
  telegram_unavailable: "Telegram isn't available on this server right now. Try again later.",
  // Posting the team report before the lead bound the team chat (or after it broke).
  team_chat_not_bound: 'Connect the team chat first.',
  // The identical team report text was already posted for this week (D-24).
  already_posted: 'This exact report is already in the team chat.',
  // Posting a team report nobody has submitted to yet.
  nothing_to_post: "Nobody has submitted a report for this week yet, so there's nothing to post.",
  // Posting while the bound team chat is broken (the bot was removed or lost access; review
  // round 1 HI-02).
  team_chat_broken: "The bot can't post to the team chat anymore. Connect the team chat again first.",
  // The confirm's text no longer matches the preview's `text_sha256` (review round 1 WR-03).
  report_changed: 'The report changed since the preview. Review it again.',
  // A confirm without the preview's `text_sha256` (an old client, or a script that skipped the
  // preview).
  text_sha256_required: 'Preview the report first, then post it.',
  // The team chat was connected again (maybe to another chat) since the preview: the confirm's
  // `binding_gen` is not the current one (review round 2 WR-01).
  team_chat_changed: 'The team chat changed since the preview. Review it again.',
  // A confirm without the preview's `binding_gen` (an old client, or a script that skipped the
  // preview).
  binding_gen_required: 'Preview the report first, then post it.',
  // Roadmap (Phase 5.2, UI-SPEC "Error code → copy map additions"). Details the body adds
  // (`path`, `nums`, `count`, `errors`, `revision`) come from getErrorExtra and render beside the
  // line as React text, never interpolated into it (U27).
  invalid_phase_num:
    'Phase numbers are digits separated by dots, like 5, 5.2 or 999.4, with no leading zeros.',
  invalid_phase_title:
    'Write the title as a theme, a dash and the scope, like Files — upload, previews, limits. Backlog items (999.x) can use any title.',
  phase_num_taken: 'Another phase already has this number. Pick another one.',
  phase_cycle: 'That makes phases wait on each other in a loop. Remove one of the dependencies.',
  unknown_phases: "Some phases in Depends on don't exist anymore. Remove them and save again.",
  phase_has_tickets:
    'This phase still has tickets. Move them or set their Phase to None, then delete it.',
  stale_phase: 'Someone else changed this phase. Reload it to see their version.',
  // A phase field over its limit or not allowed; `field` names it (the editor marks that field).
  invalid_phase: "One of the phase's fields is too long or not allowed. Check it and save again.",
  // An edit sent without the revision it was loaded at (PATCH /phases, MCP save_doc).
  revision_required: 'Reload the page and save again.',
  invalid_roadmap_file:
    "This file doesn't match the roadmap format. Fix the problems listed and try again.",
  // ТЗ (Phase 5.3, UI-SPEC "Error code → copy map additions"). Details the body adds (`codes`,
  // `errors`) come from getErrorExtra and render beside the line as React text, never
  // interpolated into it.
  invalid_tz_code: 'ТЗ codes look like TZ-CHAT-03.',
  unknown_tz_items: "Some of these ТЗ items aren't in the tracker. Reload the page and try again.",
  invalid_tz_refs: 'A ticket can link up to 30 ТЗ items.',
  invalid_tz_file: "This file doesn't match the ТЗ format. Fix the problems listed and try again.",
  // The shared PayloadTooLargeError, not a roadmap code: the 2 MB roadmap line lives in
  // features/ImportRoadmap, which branches on this code itself.
  payload_too_large: 'This file is too large to upload.',
  // The server's generic 422 for a request body or parameter it can't read.
  invalid_input: "Some of the values sent aren't valid. Check them and try again.",
  // Runtime WIP limits (Phase 5.4, UI-SPEC "Error code → copy map additions"). `extra.field` and
  // `extra.user_id` only pick where a line shows (the field, the override row); the field shows
  // its range from the client's constants, never the server's `min` / `max` as text.
  stale_settings: 'Someone changed the limits. Reload to see the latest.',
  invalid_wip_limit: 'WIP limits are whole numbers within the allowed range.',
  invalid_wip_override: "That person can't get a personal limit. Pick an active teammate.",
  // Async daily (Phase 5.4, UI-SPEC "Error code → copy map additions"). `extra.field` picks the
  // field `daily_too_long` shows under; `unknown_ticket_keys` keeps the report's line above and
  // the daily form shows its own local line (U33).
  stale_daily:
    'Your daily changed somewhere else, for example in another tab or your AI client. Reload it to see the latest version.',
  daily_empty: 'Write at least one of Progress, Blocker or Help.',
  daily_too_long: 'Each section of a daily can have up to 2,000 characters.',
  invalid_day: 'Pick a day up to today, like 2026-11-10.',
  // Time zones (Phase 7, D-35). Shown under the zone field of the form that sent it.
  invalid_timezone: 'Pick a time zone from the list.',
  // Phase 7: meetings (D-35, U52; UI-SPEC "Error code → copy map additions"). One static line per
  // code; the meeting form shows the field codes under their fields (Contract 6), the rest toast.
  // `revision_required` and `not_found` keep their lines above.
  // The fallback for both causes; the form words `extra.reason` (length | characters) itself.
  invalid_meeting_title: 'Give the meeting a title of up to 120 characters, on one line, with no hidden characters.',
  invalid_meeting_kind: 'Pick a meeting type from the list.',
  invalid_meeting_duration: 'Use a length from 5 minutes to 8 hours.',
  invalid_recurrence:
    'Pick Once, Weekly or Every 2 weeks, with an end date on or after the first meeting.',
  invalid_attendees: "Some of the people picked can't be invited. Pick 1 to 50 active teammates.",
  invalid_call_url: 'Use a call link that starts with https://, up to 500 characters.',
  meeting_too_long: 'The agenda can have up to 10,000 characters.',
  unknown_doc: "That Docs page doesn't exist, or you can't see it. Pick another one.",
  invalid_range: "Couldn't show meetings for those dates. Go back to this week and try again.",
  unknown_occurrence: "That meeting doesn't happen on that date. Reload to see the current schedule.",
  invalid_occurrence_move:
    'Another occurrence of this meeting already starts then. Pick a different time.',
  invalid_rsvp: "Pick Going, Maybe or Can't. A reason can have up to 300 characters.",
  stale_meeting: 'Someone else changed this meeting. Reload it to see their version.',
  meeting_cancelled: "This meeting is cancelled, so it can't be changed.",
  // One line for a started call, an ended one and a Restore past its original start: the server
  // does not tell them apart (R1 IN-04).
  occurrence_past: "This meeting has started or its time has passed, so it can't be changed.",
  not_an_attendee: "You're not invited to this meeting, so you can't answer for it.",
  notes_template_missing:
    'The notes template (the Docs page meetings/template) is missing. Create it in Docs, then try again.',
  // Phase 9: ticket dependencies (UI-SPEC "Error code → copy"). `dependency_cycle`'s `extra.path`
  // renders beside its line as React text (UL-12 → UL-9 → UL-12), never interpolated into it.
  // The Dependencies card overrides `forbidden` and `unknown_ticket_keys` with its own lines
  // (entities/Ticket `dependencyErrorParts`); their global lines above stay as they are.
  dependency_self: "A ticket can't need itself.",
  dependency_cycle: 'That would make tickets wait on each other in a loop:',
  too_many_dependencies: 'A ticket can need up to 30 other tickets.',
}

// Field name in a 422 `loc` → the domain code the service would have returned for it.
const VALIDATION_FIELD_CODE: Record<string, string> = {
  username: 'username_invalid',
  email: 'email_invalid',
  telegram_handle: 'telegram_invalid',
  github_login: 'github_login_invalid',
  // A schema 422 on the registration or profile body's zone reads like the service's code.
  timezone: 'invalid_timezone',
}

// The new-password fields (change password, registration and login bodies): a length 422 says
// which way it failed, by pydantic's error `type` or its `ctx.max_length`.
const PASSWORD_FIELDS: ReadonlySet<string> = new Set(['new_password', 'password'])

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null

const isTooLong = (item: Record<string, unknown>): boolean =>
  item.type === 'string_too_long' || (isRecord(item.ctx) && typeof item.ctx.max_length === 'number')

export const getErrorCode = (error: unknown): string | undefined => {
  if (!isRecord(error)) return undefined
  const { status, data } = error

  if (status === 'FETCH_ERROR' || status === 'TIMEOUT_ERROR') return 'network_error'
  if (status === 429) return 'rate_limited'

  if (isRecord(data) && typeof data.code === 'string') return data.code

  if (status === 422 && isRecord(data) && Array.isArray(data.detail)) {
    for (const item of data.detail) {
      if (!isRecord(item) || !Array.isArray(item.loc)) continue
      const field = item.loc[item.loc.length - 1]
      if (typeof field === 'string' && PASSWORD_FIELDS.has(field)) {
        return isTooLong(item) ? 'password_too_long' : 'password_too_short'
      }
      if (typeof field === 'string' && Object.hasOwn(VALIDATION_FIELD_CODE, field)) {
        return VALIDATION_FIELD_CODE[field]
      }
    }
  }
  return undefined
}

/** The UI-SPEC copy for a code; GENERIC_ERROR for a missing or unknown one. */
export const errorMessage = (code: string | undefined): string =>
  code !== undefined && Object.hasOwn(ERROR_COPY, code) ? ERROR_COPY[code] : GENERIC_ERROR

/**
 * The ticket keys a 422 `unknown_ticket_keys` body lists in its additive `keys` field (ADR 0015),
 * e.g. `['UL-9', 'UL-7']`; `[]` for any other error or a malformed field.
 */
export const getErrorKeys = (error: unknown): string[] => {
  if (!isRecord(error) || error.status !== 422 || !isRecord(error.data)) return []
  const { keys } = error.data
  return Array.isArray(keys) && keys.every((k) => typeof k === 'string') ? keys : []
}

/**
 * The extra fields of an error body besides `detail` and `code` (ADR 0015's additive fields:
 * `count`, `path`, `nums`, `errors`, `revision`), e.g. `{ count: 2 }` for `phase_has_tickets`;
 * `{}` for anything without a record body. The values are untrusted: callers check their types
 * and render them as React text beside the static line.
 */
export const getErrorExtra = (error: unknown): Record<string, unknown> => {
  if (!isRecord(error) || !isRecord(error.data) || Array.isArray(error.data)) return {}
  return Object.fromEntries(
    Object.entries(error.data).filter(([key]) => key !== 'detail' && key !== 'code'),
  )
}
