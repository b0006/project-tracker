import { describe, expect, it } from 'vitest'
import { GENERIC_ERROR, errorMessage, getErrorCode } from './getErrorCode'

const COPY: Record<string, string> = {
  username_taken: 'Username already taken, regardless of letter case. Choose a different one.',
  username_invalid: 'Use 2–32 letters, numbers, dots, dashes or underscores.',
  last_lead: 'The team needs at least one lead. Make someone else a lead first.',
  invalid_current_password: 'That password is incorrect.',
  password_too_short: 'Use at least 10 characters.',
  password_matches_username: "Your password can't be the same as your username.",
  password_reused: 'Choose a password different from your current one.',
  cannot_deactivate_self: "You can't deactivate your own account.",
  forbidden: 'Only a lead can do that.',
  invalid_credentials: 'Invalid username or password.',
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
  invalid_input: "Some of the values sent aren't valid. Check them and try again.",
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
    expect(getErrorCode(v422('new_password'))).toBe('password_too_short')
    expect(getErrorCode(v422('name'))).toBeUndefined()
  })

  it('returns undefined for anything without a code', () => {
    expect(getErrorCode(undefined)).toBeUndefined()
    expect(getErrorCode(new Error('boom'))).toBeUndefined()
    expect(getErrorCode({ status: 500, data: 'Internal Server Error' })).toBeUndefined()
  })
})

describe('errorMessage', () => {
  it.each(Object.entries(COPY))('maps %s to the UI-SPEC copy', (code, copy) => {
    expect(errorMessage(code)).toBe(copy)
  })

  it('gives the generic copy for an unknown or missing code', () => {
    expect(GENERIC_ERROR).toBe('Something went wrong. Try again.')
    expect(errorMessage('no_such_code')).toBe(GENERIC_ERROR)
    expect(errorMessage('constructor')).toBe(GENERIC_ERROR)
    expect(errorMessage(undefined)).toBe(GENERIC_ERROR)
  })

  it('never passes the raw server detail through', () => {
    const err = { status: 400, data: { detail: 'Traceback: secret internals', code: 'weird' } }
    expect(errorMessage(getErrorCode(err))).toBe(GENERIC_ERROR)
  })
})
