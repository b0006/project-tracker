import { describe, expect, it } from 'vitest'
import { formatTeamDay } from './formatTeamDay'

describe('formatTeamDay', () => {
  it('says today for the same day', () => {
    expect(formatTeamDay('2026-11-12', '2026-11-12', 'en')).toBe('today')
  })

  it('says yesterday for the day before', () => {
    expect(formatTeamDay('2026-11-11', '2026-11-12', 'en')).toBe('yesterday')
  })

  it('says yesterday across a month boundary', () => {
    expect(formatTeamDay('2026-10-31', '2026-11-01', 'en')).toBe('yesterday')
  })

  it('says yesterday across a year boundary', () => {
    expect(formatTeamDay('2025-12-31', '2026-01-01', 'en')).toBe('yesterday')
  })

  it('spells an older day of this year without a year', () => {
    expect(formatTeamDay('2026-11-03', '2026-11-12', 'en')).toBe('Tue, Nov 3')
  })

  it('adds the year when it differs from today', () => {
    expect(formatTeamDay('2025-11-03', '2026-11-12', 'en')).toBe('Mon, Nov 3, 2025')
  })

  it('does no local time-zone shift on the first of a month', () => {
    // A naive `new Date('2026-06-01')` west of UTC would read May 31.
    expect(formatTeamDay('2026-06-01', '2026-11-12', 'en')).toBe('Mon, Jun 1')
  })

  it('returns a malformed date unchanged', () => {
    expect(formatTeamDay('soon', '2026-11-12', 'en')).toBe('soon')
    expect(formatTeamDay('2026-02-30', '2026-11-12', 'en')).toBe('2026-02-30')
  })

  it('reads Russian words under `ru`; the digits and the year stay verbatim', () => {
    expect(formatTeamDay('2026-11-12', '2026-11-12', 'ru')).toBe('сегодня')
    expect(formatTeamDay('2026-11-11', '2026-11-12', 'ru')).toBe('вчера')
    expect(formatTeamDay('2026-11-03', '2026-11-12', 'ru')).toBe('вт, 3 нояб.')
    expect(formatTeamDay('2025-11-03', '2026-11-12', 'ru')).toBe('пн, 3 нояб., 2025')
    expect(formatTeamDay('soon', '2026-11-12', 'ru')).toBe('soon')
  })
})
