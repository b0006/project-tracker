// The planned window and the on-track signal as words (ADR 0031). The server computes the signal
// (`track.state`); this file only names it, so every panel says the same thing.
import { plural } from '@/shared/lib/plural'
import { parseTeamDay } from '@/shared/lib/formatTeamDay'
import type { PhaseRow, PhaseTrack } from '../model/types'

export type TrackState = PhaseTrack['state']

/** The word for each state, on the tags and in the legend. */
export const TRACK_WORD: Record<TrackState, string> = {
  no_dates: 'No dates',
  upcoming: 'Not started',
  on_track: 'On track',
  behind: 'Behind',
  overdue: 'Overdue',
  done: 'Done',
}

/** The word for a state the client does not know yet (a newer server): the raw state. */
export const trackWord = (state: string): string =>
  (TRACK_WORD as Record<string, string | undefined>)[state] ?? state

const MONTH_DAY = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
})

/** `Nov 9` for a server `YYYY-MM-DD` day; a malformed day comes back unchanged. */
export const formatPhaseDay = (value: string, withYear = false): string => {
  const day = parseTeamDay(value)
  if (!day) return value
  const label = MONTH_DAY.format(day)
  return withYear ? `${label}, ${day.getUTCFullYear()}` : label
}

/** `Nov 9 – Nov 20`; the years show only when the window crosses a new year. */
export const formatPhaseDates = (start: string, due: string): string => {
  const years = start.slice(0, 4) !== due.slice(0, 4)
  return `${formatPhaseDay(start, years)} – ${formatPhaseDay(due, years)}`
}

type TrackParts = Pick<PhaseRow, 'track' | 'progress'>

/**
 * One short line under a state: what the plan expects by today, or how far the due date is.
 * Counts, never a percentage (a percentage reads like a score). Null when there is nothing to
 * add (no dates, a closed phase).
 */
export const trackLine = ({ track, progress }: TrackParts): string | null => {
  const { state, expected_done: expected, days_left: left } = track
  if (left === null || left === undefined) return null
  if (state === 'overdue') return `${plural(-left, 'day')} late`
  if (state === 'on_track' || state === 'behind') {
    const due = left === 0 ? 'due today' : `${plural(left, 'day')} left`
    if (progress.total === 0 || expected === null || expected === undefined) return due
    return `plan: ${expected} of ${progress.total} done by today · ${due}`
  }
  return null
}
