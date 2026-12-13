// The planned window and the on-track signal as words (ADR 0031). The server computes the signal
// (`track.state`); this file only names it, so every panel says the same thing. The words come
// from the i18n dictionaries: English stays exactly the old literals, Russian reads Russian.
import type { Language } from '@/shared/const/languages'
import { counted, translate, type TranslationKey } from '@/shared/lib/i18n'
import { parseTeamDay } from '@/shared/lib/formatTeamDay'
import type { PhaseRow, PhaseTrack } from '../model/types'
import { DAY_FORMS } from './countForms'

export type TrackState = PhaseTrack['state']

/** The translation key of each state's word, on the tags and in the legend. */
const TRACK_KEY: Record<TrackState, TranslationKey> = {
  no_dates: 'phase.trackNoDates',
  upcoming: 'phase.trackUpcoming',
  on_track: 'phase.trackOnTrack',
  behind: 'phase.trackBehind',
  overdue: 'phase.trackOverdue',
  done: 'phase.statusDone',
}

/** The English words per state (source of truth: `en`). */
export const TRACK_WORD: Record<TrackState, string> = Object.fromEntries(
  Object.entries(TRACK_KEY).map(([state, key]) => [state, translate('en', key)]),
) as Record<TrackState, string>

/** The word for a state the client does not know yet (a newer server): the raw state. */
export const trackWord = (state: string, language: Language = 'en'): string => {
  const key = Object.hasOwn(TRACK_KEY, state)
    ? (TRACK_KEY as Record<string, TranslationKey>)[state]
    : undefined
  return key ? translate(language, key) : state
}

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
export const trackLine = (
  { track, progress }: TrackParts,
  language: Language = 'en',
): string | null => {
  const { state, expected_done: expected, days_left: left } = track
  if (left === null || left === undefined) return null
  if (state === 'overdue') {
    return translate(language, 'phase.lineDaysLate', { count: counted(-left, language, DAY_FORMS) })
  }
  if (state === 'on_track' || state === 'behind') {
    const due =
      left === 0
        ? translate(language, 'phase.lineDueToday')
        : translate(language, 'phase.lineDaysLeft', { count: counted(left, language, DAY_FORMS) })
    if (progress.total === 0 || expected === null || expected === undefined) return due
    return translate(language, 'phase.linePlan', { expected, total: progress.total, due })
  }
  return null
}
