import { describe, expect, it } from 'vitest'
import {
  GENERIC_ERROR,
  errorMessage,
  getErrorCode,
  getErrorExtra,
  getErrorKeys,
  hasErrorCopy,
} from './getErrorCode'

// Phase 7: meetings (D-35, UI-SPEC "Error code → copy map additions"), one line per code.
const MEETING_COPY: Record<string, string> = {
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
  occurrence_past: "This meeting has started or its time has passed, so it can't be changed.",
  not_an_attendee: "You're not invited to this meeting, so you can't answer for it.",
  notes_template_missing:
    'The notes template (the Docs page meetings/template) is missing. Create it in Docs, then try again.',
}

const COPY: Record<string, string> = {
  username_taken: 'Username already taken, regardless of letter case. Choose a different one.',
  username_invalid: 'Use 2–32 letters, numbers, dots, dashes or underscores.',
  last_lead: 'The team needs at least one lead. Make someone else a lead first.',
  invalid_current_password: 'That password is incorrect.',
  password_too_short: 'Use at least 10 characters.',
  password_too_long: 'Use at most 200 characters.',
  password_matches_username: "Your password can't be the same as your username.",
  password_reused: 'Choose a password different from your current one.',
  cannot_deactivate_self: "You can't deactivate your own account.",
  forbidden: 'Only a lead can do that.',
  invalid_credentials: 'Invalid username, email or password.',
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
  invalid_input: "Some of the values sent aren't valid. Check them and try again.",
  unknown_ticket_keys:
    "Some ticket keys in your report don't exist. Fix or remove them, then submit again.",
  problems_required: 'Write a few words about what got in the way. If nothing did, write «Нет».',
  report_too_long:
    'Your report is too long. Each section can have up to 4,000 characters and the whole report up to 10,000.',
  stale_draft:
    'This draft changed somewhere else, for example in another tab or your AI client. Reload it to get the latest version.',
  github_unavailable: "GitHub didn't answer. Nothing was changed; try again in a minute.",
  github_token_rejected:
    "GitHub refused the server's token. Check the token on the server, or resync without it.",
  github_rate_limited: 'GitHub is rate-limiting the tracker. Try again in a few minutes.',
  invalid_pr_url: "Give a pull request URL from the team's GitHub org.",
  pr_not_found:
    "GitHub has no such pull request, or the server's token can't see that repository. Check the PR number.",
  github_login_invalid:
    'GitHub handles use letters, numbers and single dashes, up to 39 characters.',
  github_login_taken: 'Another account already has this GitHub handle.',
  unmapped_account_not_found: 'That account was already mapped or dismissed.',
  system_user: "The GitHub account is built in and can't be changed.",
  // Phase 5.1: sign-in links, registration and contact details (UI-SPEC "Error code → copy map").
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
  email_missing: 'Add an email in Settings first.',
  // Docs (Phase 5, UI-SPEC U35): one static line per code.
  doc_read_only: 'This page is read-only here: it is maintained in a repository.',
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
  // Telegram (Phase 6, UI-SPEC "Error code → copy map additions").
  telegram_unavailable: "Telegram isn't available on this server right now. Try again later.",
  team_chat_not_bound: 'Connect the team chat first.',
  already_posted: 'This exact report is already in the team chat.',
  nothing_to_post: "Nobody has submitted a report for this week yet, so there's nothing to post.",
  team_chat_broken: "The bot can't post to the team chat anymore. Connect the team chat again first.",
  report_changed: 'The report changed since the preview. Review it again.',
  text_sha256_required: 'Preview the report first, then post it.',
  team_chat_changed: 'The team chat changed since the preview. Review it again.',
  binding_gen_required: 'Preview the report first, then post it.',
  // Roadmap (Phase 5.2, UI-SPEC "Error code → copy map additions"): one static line per code.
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
  invalid_phase: "One of the phase's fields is too long or not allowed. Check it and save again.",
  revision_required: 'Reload the page and save again.',
  invalid_roadmap_file:
    "This file doesn't match the roadmap format. Fix the problems listed and try again.",
  // ТЗ (Phase 5.3, UI-SPEC "Error code → copy map additions").
  invalid_tz_code: 'ТЗ codes look like TZ-CHAT-03.',
  unknown_tz_items: "Some of these ТЗ items aren't in the tracker. Reload the page and try again.",
  invalid_tz_refs: 'A ticket can link up to 30 ТЗ items.',
  invalid_tz_file: "This file doesn't match the ТЗ format. Fix the problems listed and try again.",
  payload_too_large: 'This file is too large to upload.',
  // Runtime WIP limits (Phase 5.4, 05.4-04).
  stale_settings: 'Someone changed the limits. Reload to see the latest.',
  invalid_wip_limit: 'WIP limits are whole numbers within the allowed range.',
  invalid_wip_override: "That person can't get a personal limit. Pick an active teammate.",
  // Async daily (Phase 5.4, 05.4-10). `unknown_ticket_keys` keeps the report's line above; the
  // daily form shows its own local line.
  stale_daily:
    'Your daily changed somewhere else, for example in another tab or your AI client. Reload it to see the latest version.',
  daily_empty: 'Write at least one of Progress, Blocker or Help.',
  daily_too_long: 'Each section of a daily can have up to 2,000 characters.',
  invalid_day: 'Pick a day up to today, like 2026-11-10.',
  // Time zones (Phase 7, 07-03, D-35).
  invalid_timezone: 'Pick a time zone from the list.',
  ...MEETING_COPY,
}

describe('getErrorCode', () => {
  it('reads the code from a {detail, code} body', () => {
    expect(getErrorCode({ status: 409, data: { detail: 'x', code: 'username_taken' } })).toBe(
      'username_taken',
    )
  })

  it('reads the ticket-key codes from 422 and 404 bodies', () => {
    expect(getErrorCode({ status: 422, data: { detail: 'x', code: 'invalid_ticket_key' } })).toBe(
      'invalid_ticket_key',
    )
    expect(getErrorCode({ status: 404, data: { detail: 'x', code: 'not_found' } })).toBe('not_found')
  })

  it('reads the cycle codes from 409 and 422 bodies', () => {
    for (const code of ['already_taken', 'ticket_closed', 'cycle_read_only', 'cycle_not_active']) {
      expect(getErrorCode({ status: 409, data: { detail: 'x', code } })).toBe(code)
    }
    expect(getErrorCode({ status: 422, data: { detail: 'x', code: 'invalid_cycle_key' } })).toBe(
      'invalid_cycle_key',
    )
  })

  it('maps 429 and network failures to client codes', () => {
    expect(getErrorCode({ status: 429, data: { detail: 'Rate limit exceeded' } })).toBe('rate_limited')
    expect(getErrorCode({ status: 'FETCH_ERROR', error: 'TypeError: Failed to fetch' })).toBe(
      'network_error',
    )
  })

  it('folds a schema 422 on username or new_password into the domain code', () => {
    const v422 = (field: string) => ({
      status: 422,
      data: { detail: [{ loc: ['body', field], msg: 'too long', type: 'string_too_long' }] },
    })
    expect(getErrorCode(v422('username'))).toBe('username_invalid')
    expect(getErrorCode(v422('name'))).toBeUndefined()
  })

  it('tells a too-long password 422 from a too-short one, by type or ctx', () => {
    const v422 = (field: string, item: Record<string, unknown>) => ({
      status: 422,
      data: { detail: [{ loc: ['body', field], msg: 'x', ...item }] },
    })
    for (const field of ['new_password', 'password']) {
      expect(getErrorCode(v422(field, { type: 'string_too_long', ctx: { max_length: 200 } }))).toBe(
        'password_too_long',
      )
      expect(getErrorCode(v422(field, { type: 'other', ctx: { max_length: 200 } }))).toBe(
        'password_too_long',
      )
      expect(getErrorCode(v422(field, { type: 'string_too_short', ctx: { min_length: 1 } }))).toBe(
        'password_too_short',
      )
      expect(getErrorCode(v422(field, { type: 'missing' }))).toBe('password_too_short')
    }
    expect(errorMessage('password_too_long', 'en')).toBe('Use at most 200 characters.')
  })

  it('folds a schema 422 on the contact and registration fields into their domain codes', () => {
    const v422 = (field: string) => ({
      status: 422,
      data: { detail: [{ loc: ['body', field], msg: 'bad', type: 'value_error' }] },
    })
    expect(getErrorCode(v422('email'))).toBe('email_invalid')
    expect(getErrorCode(v422('telegram_handle'))).toBe('telegram_invalid')
    expect(getErrorCode(v422('github_login'))).toBe('github_login_invalid')
    expect(getErrorCode(v422('password'))).toBe('password_too_short')
  })

  it('reads the Telegram codes from {detail, code} bodies (D-25)', () => {
    for (const [status, code] of [
      [503, 'telegram_unavailable'],
      [409, 'team_chat_not_bound'],
      [409, 'already_posted'],
      [409, 'nothing_to_post'],
      [409, 'team_chat_broken'],
      [409, 'report_changed'],
      [422, 'text_sha256_required'],
      [409, 'team_chat_changed'],
      [422, 'binding_gen_required'],
    ] as const) {
      expect(getErrorCode({ status, data: { detail: 'x', code } })).toBe(code)
    }
  })

  it('reads the phase 5.1 codes from {detail, code} bodies', () => {
    for (const [status, code] of [
      [400, 'invalid_link'],
      [403, 'not_org_member'],
      [503, 'registration_unavailable'],
      [409, 'github_account_taken'],
      [409, 'email_taken'],
      [409, 'telegram_taken'],
      [409, 'email_already_verified'],
    ] as const) {
      expect(getErrorCode({ status, data: { detail: 'x', code } })).toBe(code)
    }
  })

  it('returns undefined for anything without a code', () => {
    expect(getErrorCode(undefined)).toBeUndefined()
    expect(getErrorCode(new Error('boom'))).toBeUndefined()
    expect(getErrorCode({ status: 500, data: 'Internal Server Error' })).toBeUndefined()
  })
})

describe('errorMessage', () => {
  it.each(Object.entries(COPY))('maps %s to the UI-SPEC copy', (code, copy) => {
    expect(errorMessage(code, 'en')).toBe(copy)
  })

  it('gives the generic copy for an unknown or missing code', () => {
    expect(GENERIC_ERROR).toBe('Something went wrong. Try again.')
    expect(errorMessage('no_such_code', 'en')).toBe(GENERIC_ERROR)
    expect(errorMessage('constructor', 'en')).toBe(GENERIC_ERROR)
    expect(errorMessage(undefined, 'en')).toBe(GENERIC_ERROR)
  })

  it('reads the same code in Russian under `ru` and keeps the code English (L10N-05)', () => {
    expect(errorMessage('not_found', 'ru')).toBe('Не удалось это найти. Возможно, его удалили.')
    expect(errorMessage('last_lead', 'ru')).toBe(
      'Команде нужен хотя бы один лид. Сначала сделайте лидом кого-нибудь другого.',
    )
    expect(errorMessage('no_such_code', 'ru')).toBe('Что-то пошло не так. Попробуйте ещё раз.')
    expect(errorMessage('not_found', 'ru')).not.toContain('not_found')
  })

  it('hasErrorCopy names the codes with a line of their own in any language', () => {
    expect(hasErrorCopy('not_found')).toBe(true)
    expect(hasErrorCopy('constructor')).toBe(false)
    expect(hasErrorCopy(undefined)).toBe(false)
    // The generic comparison these replaced worked only while the UI was English-only.
    expect(errorMessage('no_such_code', 'ru') === GENERIC_ERROR).toBe(false)
  })

  it('never passes the raw server detail through', () => {
    const err = { status: 400, data: { detail: 'Traceback: secret internals', code: 'weird' } }
    expect(errorMessage(getErrorCode(err))).toBe(GENERIC_ERROR)
  })
})

describe('report codes and getErrorKeys', () => {
  it('reads the four report codes from {detail, code} bodies', () => {
    for (const [status, code] of [
      [422, 'unknown_ticket_keys'],
      [422, 'problems_required'],
      [422, 'report_too_long'],
      [409, 'stale_draft'],
    ] as const) {
      expect(getErrorCode({ status, data: { detail: 'x', code } })).toBe(code)
    }
  })

  it('returns the keys of a 422 unknown_ticket_keys body', () => {
    const error = {
      status: 422,
      data: { detail: 'x', code: 'unknown_ticket_keys', keys: ['UL-9', 'UL-7'] },
    }
    expect(getErrorKeys(error)).toEqual(['UL-9', 'UL-7'])
  })

  it('returns [] for any other error or keys that are not a list of strings', () => {
    expect(getErrorKeys(undefined)).toEqual([])
    expect(getErrorKeys({ status: 'FETCH_ERROR', error: 'x' })).toEqual([])
    expect(getErrorKeys({ status: 409, data: { code: 'stale_draft', keys: ['UL-1'] } })).toEqual([])
    expect(getErrorKeys({ status: 422, data: { code: 'unknown_ticket_keys', keys: 'UL-9' } })).toEqual([])
    expect(getErrorKeys({ status: 422, data: { code: 'unknown_ticket_keys', keys: [9] } })).toEqual([])
  })
})

describe('getErrorExtra', () => {
  it('returns the body fields besides detail and code', () => {
    expect(
      getErrorExtra({ status: 409, data: { detail: 'x', code: 'phase_has_tickets', count: 2 } }),
    ).toEqual({ count: 2 })
    expect(
      getErrorExtra({
        status: 422,
        data: { detail: 'x', code: 'phase_cycle', path: ['5', '6', '5'] },
      }),
    ).toEqual({ path: ['5', '6', '5'] })
    expect(
      getErrorExtra({
        status: 422,
        data: {
          detail: 'x',
          code: 'invalid_roadmap_file',
          errors: [{ path: 'phases[0].num', message: 'bad' }],
          nums: ['7'],
          revision: 3,
        },
      }),
    ).toEqual({ errors: [{ path: 'phases[0].num', message: 'bad' }], nums: ['7'], revision: 3 })
  })

  it('returns {} for anything without a record body', () => {
    expect(getErrorExtra(undefined)).toEqual({})
    expect(getErrorExtra(new Error('boom'))).toEqual({})
    expect(getErrorExtra({ status: 'FETCH_ERROR', error: 'x' })).toEqual({})
    expect(getErrorExtra({ status: 500, data: 'Internal Server Error' })).toEqual({})
    expect(getErrorExtra({ status: 409, data: ['count', 2] })).toEqual({})
    expect(getErrorExtra({ status: 409, data: { detail: 'x', code: 'stale_phase' } })).toEqual({})
  })
})

describe('daily codes', () => {
  it('reads the daily codes and their details from {detail, code} bodies', () => {
    const stale = { status: 409, data: { detail: 'x', code: 'stale_daily', revision: 5 } }
    expect(getErrorCode(stale)).toBe('stale_daily')
    expect(getErrorExtra(stale)).toEqual({ revision: 5 })
    const tooLong = { status: 422, data: { detail: 'x', code: 'daily_too_long', field: 'blocker' } }
    expect(getErrorCode(tooLong)).toBe('daily_too_long')
    expect(getErrorExtra(tooLong)).toEqual({ field: 'blocker' })
    for (const code of ['daily_empty', 'invalid_day', 'revision_required']) {
      expect(getErrorCode({ status: 422, data: { detail: 'x', code } })).toBe(code)
    }
    const keys = {
      status: 422,
      data: { detail: 'x', code: 'unknown_ticket_keys', keys: ['UL-999'] },
    }
    expect(getErrorKeys(keys)).toEqual(['UL-999'])
  })

  it('never puts the field or the keys into the copy', () => {
    expect(errorMessage('daily_too_long', 'en')).not.toContain('blocker')
    expect(errorMessage('unknown_ticket_keys', 'en')).not.toContain('UL-')
  })
})

describe('time zone codes (Phase 7, D-35)', () => {
  it('reads invalid_timezone from a {detail, code} body and gives its copy', () => {
    const body = { status: 422, data: { detail: 'x', code: 'invalid_timezone', field: 'timezone' } }
    expect(getErrorCode(body)).toBe('invalid_timezone')
    expect(errorMessage('invalid_timezone', 'en')).toBe('Pick a time zone from the list.')
  })

  it('folds a schema 422 whose loc ends in timezone into invalid_timezone', () => {
    const v422 = {
      status: 422,
      data: { detail: [{ loc: ['body', 'timezone'], msg: 'too long', type: 'string_too_long' }] },
    }
    expect(getErrorCode(v422)).toBe('invalid_timezone')
  })
})

describe('meeting codes (Phase 7, D-35, U52)', () => {
  it('has exactly the 17 meeting codes that reach the UI', () => {
    expect(Object.keys(MEETING_COPY)).toHaveLength(17)
  })

  it.each(Object.entries(MEETING_COPY))('reads %s from a {detail, code} body and gives its line', (code, copy) => {
    const body = { status: code === 'stale_meeting' ? 409 : 422, data: { detail: 'raw detail', code, revision: 3 } }
    expect(getErrorCode(body)).toBe(code)
    expect(errorMessage(code, 'en')).toBe(copy)
    expect(errorMessage(code, 'en')).not.toContain('raw detail')
  })

  it('keeps the existing lines of revision_required and not_found', () => {
    expect(errorMessage('revision_required', 'en')).toBe('Reload the page and save again.')
    expect(errorMessage('not_found', 'en')).toBe("We couldn't find that. It may have been deleted.")
  })
})


describe('dependency codes (Phase 9, UI-SPEC "Error code → copy")', () => {
  it.each([
    ['dependency_self', "A ticket can't need itself."],
    ['dependency_cycle', 'That would make tickets wait on each other in a loop:'],
    ['too_many_dependencies', 'A ticket can need up to 30 other tickets.'],
  ])('reads %s from a {detail, code} body and gives its line', (code, copy) => {
    const body = { status: 422, data: { detail: 'raw detail', code, path: ['UL-1', 'UL-2'] } }
    expect(getErrorCode(body)).toBe(code)
    expect(errorMessage(code, 'en')).toBe(copy)
    expect(errorMessage(code, 'en')).not.toContain('raw detail')
    expect(errorMessage(code, 'en')).not.toContain('UL-1')
  })

  it('keeps the global forbidden and unknown_ticket_keys lines (the card overrides them)', () => {
    expect(errorMessage('forbidden', 'en')).toBe('Only a lead can do that.')
    expect(errorMessage('unknown_ticket_keys', 'en')).toBe(
      "Some ticket keys in your report don't exist. Fix or remove them, then submit again.",
    )
  })
})
