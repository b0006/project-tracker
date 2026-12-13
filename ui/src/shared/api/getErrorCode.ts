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
 *
 * The codes are machine-facing and stay English everywhere (L10N-05); only errorMessage()'s
 * human copy moves with the UI language, through the `error.<code>` keys.
 */

import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

/** The English generic line — the `error.generic` copy under `en`. Exported for tests. */
export const GENERIC_ERROR = 'Something went wrong. Try again.'

/**
 * Stable API code → `error.<code>` dictionary key (L10N-05). The codes are the contract:
 * they stay English identifiers in the API, MCP and here; only the human copy moves with
 * the UI language, so this map never changes when copy is reworded.
 */
const ERROR_KEYS: Record<string, TranslationKey> = {
  username_taken: 'error.username_taken',
  username_invalid: 'error.username_invalid',
  last_lead: 'error.last_lead',
  invalid_current_password: 'error.invalid_current_password',
  password_too_short: 'error.password_too_short',
  // A client-side code: the schema's 200-character cap on a password field (see getErrorCode).
  password_too_long: 'error.password_too_long',
  password_matches_username: 'error.password_matches_username',
  password_reused: 'error.password_reused',
  cannot_deactivate_self: 'error.cannot_deactivate_self',
  cannot_reset_self: 'error.cannot_reset_self',
  forbidden: 'error.forbidden',
  // The identifier can be a username or an email (D-05).
  invalid_credentials: 'error.invalid_credentials',
  account_deactivated: 'error.account_deactivated',
  session_revoked: 'error.session_revoked',
  // Every rate-limited step: password sign-in, email links, codes, registration (D-12, A11).
  rate_limited: 'error.rate_limited',
  network_error: 'error.network_error',
  invalid_ticket_key: 'error.invalid_ticket_key',
  not_found: 'error.not_found',
  already_taken: 'error.already_taken',
  ticket_closed: 'error.ticket_closed',
  invalid_cycle_key: 'error.invalid_cycle_key',
  cycle_read_only: 'error.cycle_read_only',
  cycle_not_active: 'error.cycle_not_active',
  invalid_plan: 'error.invalid_plan',
  invalid_labels: 'error.invalid_labels',
  // Friday report (D-09). The unknown keys themselves come from the body's `keys` field
  // (getErrorKeys), never interpolated into this copy.
  unknown_ticket_keys: 'error.unknown_ticket_keys',
  problems_required: 'error.problems_required',
  report_too_long: 'error.report_too_long',
  stale_draft: 'error.stale_draft',
  // GitHub (Phase 4): a resync or a manual link that reached GitHub and failed. The server's
  // detail never reaches the UI; nothing was changed in all three cases.
  github_unavailable: 'error.github_unavailable',
  github_token_rejected: 'error.github_token_rejected',
  github_rate_limited: 'error.github_rate_limited',
  invalid_pr_url: 'error.invalid_pr_url',
  pr_not_found: 'error.pr_not_found',
  // GitHub handles on the Users page (D-19). The two github_login_* codes show as field errors.
  github_login_invalid: 'error.github_login_invalid',
  github_login_taken: 'error.github_login_taken',
  unmapped_account_not_found: 'error.unmapped_account_not_found',
  system_user: 'error.system_user',
  // The lead's DB schema Resync on /github (Phase 11, D-16) while DB_SCHEMA_REPO is empty.
  db_schema_off: 'error.db_schema_off',
  // Sign-in links, registration and contact details (Phase 5.1). `invalid_link` is one line for
  // every cause (unknown, used, expired, wrong code), so it never tells which (D-07).
  invalid_link: 'error.invalid_link',
  not_org_member: 'error.not_org_member',
  registration_unavailable: 'error.registration_unavailable',
  github_account_taken: 'error.github_account_taken',
  email_taken: 'error.email_taken',
  email_invalid: 'error.email_invalid',
  telegram_taken: 'error.telegram_taken',
  telegram_invalid: 'error.telegram_invalid',
  email_already_verified: 'error.email_already_verified',
  // The confirmation resend for an account with no email (05.1-08); the UI hides the action then.
  email_missing: 'error.email_missing',
  // Docs (Phase 5, UI-SPEC U35). The editor puts the path, label, status and title codes on
  // their fields; the others are toasts or alerts.
  doc_read_only: 'error.doc_read_only',
  stale_doc: 'error.stale_doc',
  invalid_doc_path: 'error.invalid_doc_path',
  doc_path_taken: 'error.doc_path_taken',
  invalid_doc_status: 'error.invalid_doc_status',
  invalid_spec_labels: 'error.invalid_spec_labels',
  doc_too_long: 'error.doc_too_long',
  invalid_doc_title: 'error.invalid_doc_title',
  invalid_doc_visibility: 'error.invalid_doc_visibility',
  invalid_change_note: 'error.invalid_change_note',
  // Doc comments (05-11): an empty or over-long body (the server's 1..100,000 after trimming).
  invalid_comment: 'error.invalid_comment',
  // Telegram (Phase 6, D-25). One line per code; the surfaces add no detail of their own.
  // No bot token, or the bot name is not cached yet: linking and posting wait (503, D-26).
  telegram_unavailable: 'error.telegram_unavailable',
  // Posting the team report before the lead bound the team chat (or after it broke).
  team_chat_not_bound: 'error.team_chat_not_bound',
  // The identical team report text was already posted for this week (D-24).
  already_posted: 'error.already_posted',
  // Posting a team report nobody has submitted to yet.
  nothing_to_post: 'error.nothing_to_post',
  // Posting while the bound team chat is broken (the bot was removed or lost access; review
  // round 1 HI-02).
  team_chat_broken: 'error.team_chat_broken',
  // The confirm's text no longer matches the preview's `text_sha256` (review round 1 WR-03).
  report_changed: 'error.report_changed',
  // A confirm without the preview's `text_sha256` (an old client, or a script that skipped the
  // preview).
  text_sha256_required: 'error.text_sha256_required',
  // The team chat was connected again (maybe to another chat) since the preview: the confirm's
  // `binding_gen` is not the current one (review round 2 WR-01).
  team_chat_changed: 'error.team_chat_changed',
  // A confirm without the preview's `binding_gen` (an old client, or a script that skipped the
  // preview).
  binding_gen_required: 'error.binding_gen_required',
  // Roadmap (Phase 5.2, UI-SPEC "Error code → copy map additions"). Details the body adds
  // (`path`, `nums`, `count`, `errors`, `revision`) come from getErrorExtra and render beside the
  // line as React text, never interpolated into it (U27).
  invalid_phase_num: 'error.invalid_phase_num',
  invalid_phase_title: 'error.invalid_phase_title',
  phase_num_taken: 'error.phase_num_taken',
  phase_cycle: 'error.phase_cycle',
  unknown_phases: 'error.unknown_phases',
  phase_has_tickets: 'error.phase_has_tickets',
  stale_phase: 'error.stale_phase',
  // A phase field over its limit or not allowed; `field` names it (the editor marks that field).
  invalid_phase: 'error.invalid_phase',
  // An edit sent without the revision it was loaded at (PATCH /phases, MCP save_doc).
  revision_required: 'error.revision_required',
  invalid_roadmap_file: 'error.invalid_roadmap_file',
  // ТЗ (Phase 5.3, UI-SPEC "Error code → copy map additions"). Details the body adds (`codes`,
  // `errors`) come from getErrorExtra and render beside the line as React text, never
  // interpolated into it.
  invalid_tz_code: 'error.invalid_tz_code',
  unknown_tz_items: 'error.unknown_tz_items',
  invalid_tz_refs: 'error.invalid_tz_refs',
  invalid_tz_file: 'error.invalid_tz_file',
  // The shared PayloadTooLargeError, not a roadmap code: the 2 MB roadmap line lives in
  // features/ImportRoadmap, which branches on this code itself.
  payload_too_large: 'error.payload_too_large',
  // The server's generic 422 for a request body or parameter it can't read.
  invalid_input: 'error.invalid_input',
  // Runtime WIP limits (Phase 5.4, UI-SPEC "Error code → copy map additions"). `extra.field` and
  // `extra.user_id` only pick where a line shows (the field, the override row); the field shows
  // its range from the client's constants, never the server's `min` / `max` as text.
  stale_settings: 'error.stale_settings',
  invalid_wip_limit: 'error.invalid_wip_limit',
  invalid_wip_override: 'error.invalid_wip_override',
  // Async daily (Phase 5.4, UI-SPEC "Error code → copy map additions"). `extra.field` picks the
  // field `daily_too_long` shows under; `unknown_ticket_keys` keeps the report's line above and
  // the daily form shows its own local line (U33).
  stale_daily: 'error.stale_daily',
  daily_empty: 'error.daily_empty',
  daily_too_long: 'error.daily_too_long',
  invalid_day: 'error.invalid_day',
  // Time zones (Phase 7, D-35). Shown under the zone field of the form that sent it.
  invalid_timezone: 'error.invalid_timezone',
  // Phase 7: meetings (D-35, U52; UI-SPEC "Error code → copy map additions"). One static line per
  // code; the meeting form shows the field codes under their fields (Contract 6), the rest toast.
  // `revision_required` and `not_found` keep their lines above.
  // The fallback for both causes; the form words `extra.reason` (length | characters) itself.
  invalid_meeting_title: 'error.invalid_meeting_title',
  invalid_meeting_kind: 'error.invalid_meeting_kind',
  invalid_meeting_duration: 'error.invalid_meeting_duration',
  invalid_recurrence: 'error.invalid_recurrence',
  invalid_attendees: 'error.invalid_attendees',
  invalid_call_url: 'error.invalid_call_url',
  meeting_too_long: 'error.meeting_too_long',
  unknown_doc: 'error.unknown_doc',
  invalid_range: 'error.invalid_range',
  unknown_occurrence: 'error.unknown_occurrence',
  invalid_occurrence_move: 'error.invalid_occurrence_move',
  invalid_rsvp: 'error.invalid_rsvp',
  stale_meeting: 'error.stale_meeting',
  meeting_cancelled: 'error.meeting_cancelled',
  // One line for a started call, an ended one and a Restore past its original start: the server
  // does not tell them apart (R1 IN-04).
  occurrence_past: 'error.occurrence_past',
  not_an_attendee: 'error.not_an_attendee',
  notes_template_missing: 'error.notes_template_missing',
  // Phase 9: ticket dependencies (UI-SPEC "Error code → copy"). `dependency_cycle`'s `extra.path`
  // renders beside its line as React text (UL-12 → UL-9 → UL-12), never interpolated into it.
  // The Dependencies card overrides `forbidden` and `unknown_ticket_keys` with its own lines
  // (entities/Ticket `dependencyErrorParts`); their global lines above stay as they are.
  dependency_self: 'error.dependency_self',
  dependency_cycle: 'error.dependency_cycle',
  too_many_dependencies: 'error.too_many_dependencies',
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

/**
 * The UI-SPEC copy for a code in `language`; the generic line for a missing or unknown one.
 * The `en` copy is byte-identical to the old map (L10N-05: codes English, copy translated).
 */
export const errorMessage = (code: string | undefined, language: Language = 'en'): string =>
  code !== undefined && Object.hasOwn(ERROR_KEYS, code)
    ? translate(language, ERROR_KEYS[code])
    : translate(language, 'error.generic')

/**
 * True when a code has a line of its own, i.e. errorMessage(code, language) is not the generic
 * one. Callers use it to branch to a contextual fallback in any language (text comparison
 * against GENERIC_ERROR only worked while the UI was English-only).
 */
export const hasErrorCopy = (code: string | undefined): boolean =>
  code !== undefined && Object.hasOwn(ERROR_KEYS, code)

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
