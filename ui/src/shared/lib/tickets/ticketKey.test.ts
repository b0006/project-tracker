import { describe, expect, it } from 'vitest'
import { TICKET_KEY_PREFIX, formatTicketKey, parseTicketRef } from './ticketKey'

// The same accept/reject list as api/src/tests/test_ticket_keys.py, so the two parsers agree.
describe('ticketKey', () => {
  it('formats UL-n', () => {
    expect(TICKET_KEY_PREFIX).toBe('UL')
    expect(formatTicketKey(42)).toBe('UL-42')
  })

  it.each(['UL-42', 'ul-42', ' UL-42 ', '42', '#42', 42, 'Ul-42', '\t42\n'])('accepts %j', (value) => {
    expect(parseTicketRef(value)).toBe(42)
  })

  it.each([
    '',
    '   ',
    'UL-',
    'UL-0',
    '0',
    'UL-−1', // U+2212 minus sign
    'UL--1',
    '-1',
    'UL-4.2',
    'UL-42x',
    'XX-42',
    'UL 42',
    'UL-99999999999999999999',
    '1234567890',
    'abc',
    '٤٢', // Arabic-Indic 42
    'UL-٤٢',
    '#',
    0,
    -1,
    4.2,
    1_000_000_000,
    Number.NaN,
  ])('rejects %j', (value) => {
    expect(parseTicketRef(value)).toBeNull()
  })

  it('accepts the largest 9-digit id', () => {
    expect(parseTicketRef('UL-999999999')).toBe(999_999_999)
  })
})
