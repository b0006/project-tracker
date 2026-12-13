import { describe, expect, it } from 'vitest'
import { formatCycleRange } from './formatCycleRange'

describe('formatCycleRange', () => {
  it('joins the days of one month with an en dash and no spaces', () => {
    expect(formatCycleRange('2026-11-09', '2026-11-13', 'en')).toBe('Nov 9–13')
  })

  it('spells both months when the week crosses a month', () => {
    expect(formatCycleRange('2026-11-30', '2026-12-04', 'en')).toBe('Nov 30 – Dec 4')
  })

  it('crosses the year for 2026-W53 without printing a year', () => {
    expect(formatCycleRange('2026-12-28', '2027-01-01', 'en')).toBe('Dec 28 – Jan 1')
  })

  it('does no local time-zone shift on the first of a month', () => {
    // A naive `new Date('2026-06-01')` west of UTC would read May 31.
    expect(formatCycleRange('2026-06-01', '2026-06-05', 'en')).toBe('Jun 1–5')
  })

  it('falls back to the raw strings when a date is malformed', () => {
    expect(formatCycleRange('soon', '2026-11-13', 'en')).toBe('soon – 2026-11-13')
  })

  it('reads the month after the day under ru, naming the same days', () => {
    expect(formatCycleRange('2026-11-09', '2026-11-13', 'ru')).toBe('9–13 нояб.')
    expect(formatCycleRange('2026-11-30', '2026-12-04', 'ru')).toBe('30 нояб. – 4 дек.')
    expect(formatCycleRange('2026-12-28', '2027-01-01', 'ru')).toBe('28 дек. – 1 янв.')
  })

  it('defaults to English', () => {
    expect(formatCycleRange('2026-11-09', '2026-11-13')).toBe('Nov 9–13')
  })
})
