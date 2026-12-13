import { describe, expect, it } from 'vitest'
import { formatTimestamp } from './formatTimestamp'

// 2026-11-13T13:20:00Z is Friday 16:20 in Moscow (UTC+3) and Friday 08:20 in New York (UTC-5).
const AT = '2026-11-13T13:20:00Z'

describe('formatTimestamp', () => {
  it('shows only the 24-hour time on the same local day', () => {
    expect(formatTimestamp(AT, new Date('2026-11-13T18:00:00Z'), 'Europe/Moscow', 'en')).toBe('16:20')
  })

  it('adds the weekday and date on another day', () => {
    expect(formatTimestamp(AT, new Date('2026-11-16T09:00:00Z'), 'Europe/Moscow', 'en')).toBe(
      'Fri, Nov 13, 16:20',
    )
  })

  it('decides "today" in the given time zone, not in UTC', () => {
    // 2026-11-14T02:00Z is still Nov 13 in New York, so 08:20 that day is "today".
    expect(formatTimestamp(AT, new Date('2026-11-14T02:00:00Z'), 'America/New_York', 'en')).toBe('08:20')
    // ...but already Nov 14 in Moscow.
    expect(formatTimestamp(AT, new Date('2026-11-14T02:00:00Z'), 'Europe/Moscow', 'en')).toBe(
      'Fri, Nov 13, 16:20',
    )
  })

  it('pads midnight hours to 00, never 24', () => {
    expect(
      formatTimestamp('2026-11-12T21:05:00Z', new Date('2026-11-13T10:00:00Z'), 'Europe/Moscow', 'en'),
    ).toBe('00:05')
  })

  it('returns an unparseable value unchanged', () => {
    expect(formatTimestamp('not a date')).toBe('not a date')
  })

  it('words the date in Russian under `ru`; the clock stays 24-hour digits', () => {
    expect(formatTimestamp(AT, new Date('2026-11-13T18:00:00Z'), 'Europe/Moscow', 'ru')).toBe('16:20')
    expect(formatTimestamp(AT, new Date('2026-11-16T09:00:00Z'), 'Europe/Moscow', 'ru')).toBe(
      'пт, 13 нояб., 16:20',
    )
  })
})
