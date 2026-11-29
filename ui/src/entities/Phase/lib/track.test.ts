import { describe, expect, it } from 'vitest'
import { formatPhaseDates, formatPhaseDay, trackLine, trackWord } from './track'

const track = (state: string, expected_done: number | null, days_left: number | null) =>
  ({ state, expected_pct: null, expected_done, days_left }) as never
const progress = (done: number, total: number) => ({
  done,
  total,
  open_tickets: total - done,
  by_status: {},
})

describe('phase dates', () => {
  it('formats a day and a window without the browser zone shifting it', () => {
    expect(formatPhaseDay('2026-11-09')).toBe('Nov 9')
    expect(formatPhaseDates('2026-11-09', '2026-11-20')).toBe('Nov 9 – Nov 20')
  })

  it('shows the years only across a new year', () => {
    expect(formatPhaseDates('2026-12-21', '2027-01-08')).toBe('Dec 21, 2026 – Jan 8, 2027')
    expect(formatPhaseDates('2027-01-11', '2027-02-12')).toBe('Jan 11 – Feb 12')
  })

  it('returns a malformed day unchanged', () => {
    expect(formatPhaseDay('soon')).toBe('soon')
  })
})

describe('track words', () => {
  it('names every state and falls back to the raw one', () => {
    expect(trackWord('on_track')).toBe('On track')
    expect(trackWord('behind')).toBe('Behind')
    expect(trackWord('overdue')).toBe('Overdue')
    expect(trackWord('upcoming')).toBe('Not started')
    expect(trackWord('no_dates')).toBe('No dates')
    expect(trackWord('done')).toBe('Done')
    expect(trackWord('paused')).toBe('paused')
  })

  it('says what the plan expects, in counts', () => {
    expect(trackLine({ track: track('behind', 7, 2), progress: progress(5, 10) })).toBe(
      'plan: 7 of 10 done by today · 2 days left',
    )
    expect(trackLine({ track: track('on_track', 9, 0), progress: progress(9, 10) })).toBe(
      'plan: 9 of 10 done by today · due today',
    )
    expect(trackLine({ track: track('on_track', 0, 1), progress: progress(0, 0) })).toBe(
      '1 day left',
    )
    expect(trackLine({ track: track('overdue', 10, -3), progress: progress(9, 10) })).toBe(
      '3 days late',
    )
  })

  it('adds nothing for a phase without dates, not started or closed', () => {
    expect(trackLine({ track: track('no_dates', null, null), progress: progress(0, 3) })).toBeNull()
    expect(trackLine({ track: track('upcoming', 0, 14), progress: progress(0, 3) })).toBeNull()
    expect(trackLine({ track: track('done', 3, -2), progress: progress(3, 3) })).toBeNull()
  })
})
