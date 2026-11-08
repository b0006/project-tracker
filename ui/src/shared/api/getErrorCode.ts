/**
 * The one place that turns an API error into user-facing copy (UI-SPEC "Error code → copy
 * map", pattern library §3.7). The UI never shows the server's raw `detail`: it reads the
 * stable `code` from the `{detail, code}` body and looks the copy up here. Unknown codes get
 * GENERIC_ERROR.
 *
 * Besides the server codes, getErrorCode() returns three client-side codes so callers need no
 * status checks of their own: `rate_limited` (HTTP 429), `network_error` (the request never
 * got an answer), and a schema-level 422 is folded into the domain code for the same field
 * (`username` → `username_invalid`, `new_password` → `password_too_short`).
 */

export const GENERIC_ERROR = 'Something went wrong. Try again.'

const ERROR_COPY: Record<string, string> = {
  username_taken: 'Username already taken, regardless of letter case. Choose a different one.',
  username_invalid: 'Use 2–32 letters, numbers, dots, dashes or underscores.',
  last_lead: 'The team needs at least one lead. Make someone else a lead first.',
  invalid_current_password: 'That password is incorrect.',
  password_too_short: 'Use at least 10 characters.',
  password_matches_username: "Your password can't be the same as your username.",
  password_reused: 'Choose a password different from your current one.',
  cannot_deactivate_self: "You can't deactivate your own account.",
  cannot_reset_self: 'Change your own password in Settings.',
  forbidden: 'Only a lead can do that.',
  invalid_credentials: 'Invalid username or password.',
  account_deactivated: 'Your account is deactivated.',
  session_revoked: "You've been logged out.",
  rate_limited: 'Too many login attempts. Wait a minute and try again.',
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
  // Docs (Phase 5, UI-SPEC U35). The editor puts the path, label, status and title codes on
  // their fields; the others are toasts or alerts.
  doc_read_only: 'This page is maintained in the repo. Change it with a pull request.',
  stale_doc: 'Someone else saved this page. Reload to see their version.',
  invalid_doc_path:
    'Use lowercase letters, numbers and dashes, up to 4 parts separated by /. conventions/, tracker/ and guides/ are kept for the repo docs.',
  doc_path_taken: 'A page already has this path. Open it, or pick another path.',
  invalid_doc_status:
    'ADRs need a status: proposed, accepted or superseded. A superseded ADR needs the ADR that replaces it.',
  invalid_spec_labels: 'Spec labels look like spec:login, up to 10 per page.',
  doc_too_long: 'This page is too long. Split it into smaller pages.',
  invalid_doc_title: 'Give the page a title, under 200 characters.',
  invalid_doc_visibility: 'Pick who can see the page: everyone or leads only.',
  invalid_change_note: 'Keep the change note under 200 characters.',
  // Doc comments (05-11): an empty or over-long body (the server's 1..100,000 after trimming).
  invalid_comment: 'A comment needs some text, up to 100,000 characters.',
  // The server's generic 422 for a request body or parameter it can't read.
  invalid_input: "Some of the values sent aren't valid. Check them and try again.",
}

// Field name in a 422 `loc` → the domain code the service would have returned for it.
const VALIDATION_FIELD_CODE: Record<string, string> = {
  username: 'username_invalid',
  new_password: 'password_too_short',
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null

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
