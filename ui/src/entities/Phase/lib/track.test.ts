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
    // The helpers read the dictionaries: the tests pin the English source of truth (`'en'`).
    expect(trackWord('on_track', 'en')).toBe('On track')
    expect(trackWord('behind', 'en')).toBe('Behind')
    expect(trackWord('overdue', 'en')).toBe('Overdue')
    expect(trackWord('upcoming', 'en')).toBe('Not started')
    expect(trackWord('no_dates', 'en')).toBe('No dates')
    expect(trackWord('done', 'en')).toBe('Done')
    expect(trackWord('paused', 'en')).toBe('paused')
  })

  it('says what the plan expects, in counts', () => {
    expect(trackLine({ track: track('behind', 7, 2), progress: progress(5, 10) }, 'en')).toBe(
      'plan: 7 of 10 done by today · 2 days left',
    )
    expect(trackLine({ track: track('on_track', 9, 0), progress: progress(9, 10) }, 'en')).toBe(
      'plan: 9 of 10 done by today · due today',
    )
    expect(trackLine({ track: track('on_track', 0, 1), progress: progress(0, 0) }, 'en')).toBe(
      '1 day left',
    )
    expect(trackLine({ track: track('overdue', 10, -3), progress: progress(9, 10) }, 'en')).toBe(
      '3 days late',
    )
  })

  it('adds nothing for a phase without dates, not started or closed', () => {
    expect(trackLine({ track: track('no_dates', null, null), progress: progress(0, 3) }, 'en')).toBeNull()
    expect(trackLine({ track: track('upcoming', 0, 14), progress: progress(0, 3) }, 'en')).toBeNull()
    expect(trackLine({ track: track('done', 3, -2), progress: progress(3, 3) }, 'en')).toBeNull()
  })
})
