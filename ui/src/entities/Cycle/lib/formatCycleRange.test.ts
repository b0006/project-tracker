import { describe, expect, it } from 'vitest'
import { formatCycleRange } from './formatCycleRange'

describe('formatCycleRange', () => {
  it('joins the days of one month with an en dash and no spaces', () => {
    expect(formatCycleRange('2026-11-09', '2026-11-13')).toBe('Nov 9–13')
  })

  it('spells both months when the week crosses a month', () => {
    expect(formatCycleRange('2026-11-30', '2026-12-04')).toBe('Nov 30 – Dec 4')
  })

  it('crosses the year for 2026-W53 without printing a year', () => {
    expect(formatCycleRange('2026-12-28', '2027-01-01')).toBe('Dec 28 – Jan 1')
  })

  it('does no local time-zone shift on the first of a month', () => {
    // A naive `new Date('2026-06-01')` west of UTC would read May 31.
    expect(formatCycleRange('2026-06-01', '2026-06-05')).toBe('Jun 1–5')
  })

  it('falls back to the raw strings when a date is malformed', () => {
    expect(formatCycleRange('soon', '2026-11-13')).toBe('soon – 2026-11-13')
  })
})
