import { formatDayKey, type MeetingOccurrenceDetail } from '@/entities/Meeting'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { canFormatZone, wallParts, wallToUtc, zoneLabel } from '@/shared/lib/timeZone'

/** The occurrence fields the lead actions read. */
export type Occ = Pick<
  MeetingOccurrenceDetail,
  'meeting_id' | 'occurrence_date' | 'start' | 'status' | 'cancelled_at' | 'moved_from'
>

/**
 * A cancelled series: no lead action at all, Create notes included (the server answers 409
 * `meeting_cancelled`, R1). Occurrences held before the cancel keep their own `status`.
 */
export const isCancelledSeries = (occ: Occ): boolean =>
  occ.status === 'cancelled' || occ.cancelled_at !== null

/** Move, Skip and Restore are for an occurrence that has not started, of a live series (U28). */
export const canChangeOccurrence = (occ: Occ, now: number): boolean =>
  !isCancelledSeries(occ) && Date.parse(occ.start) > now

/**
 * Restore is offered only while the time it returns to is still ahead. A moved occurrence goes
 * back to the series' own time, so its original start must be ahead too (409 `occurrence_past`
 * otherwise, R1). A skipped one sits at the time Restore brings back (the moved time when a moved
 * occurrence was skipped, R3 WR-01; its `moved_from` is null), so its own `start` decides.
 */
export const canRestoreOccurrence = (occ: Occ, now: number): boolean =>
  canChangeOccurrence(occ, now) && (occ.moved_from === null || Date.parse(occ.moved_from) > now)

/** The codes that mean the schedule moved under the lead: close, toast and refetch (U29). */
export const REFRESH_CODES: ReadonlySet<string> = new Set([
  'occurrence_past',
  'meeting_cancelled',
  'unknown_occurrence',
])

/**
 * The Move preview (UI-SPEC "Move this occurrence"): the new start in the meeting's zone, then the
 * lead's own time when their wall clock differs. The instant uses the server's wall-time rule
 * (`wallToUtc`, A1), so a spring-forward 02:30 previews the 03:30 the server stores. When this
 * browser does not know the meeting's zone (R3 IN-04) the instant can't be worked out here: the
 * line repeats the date and time as typed, named by the meeting's zone, with no zone label and no
 * "Your time" (the server checks the time). Only the words translate (13-09); dates, times and
 * zone names stay verbatim.
 */
export const movePreview = (
  v: { date: string; time: string },
  tz: string,
  viewerZone: string,
  now: number,
  language: Language = 'en',
): string => {
  const iso = wallToUtc(v.date, v.time, tz)
  if (iso === null) return translate(language, 'meetings.pickDateAndTime')
  if (!canFormatZone(tz)) {
    return translate(language, 'meetings.moveTyped', {
      day: formatDayKey(v.date, wallParts(now, viewerZone, language).year, language),
      time: v.time,
      tz,
    })
  }
  const at = Date.parse(iso)
  const there = wallParts(at, tz, language)
  const line = translate(language, 'meetings.moveNewTime', {
    day: formatDayKey(there.date, wallParts(now, tz, language).year, language),
    time: there.time,
    label: zoneLabel(tz, at),
  })
  const mine = wallParts(at, viewerZone, language)
  if (mine.date === there.date && mine.time === there.time) return line
  return translate(language, 'meetings.moveYourTime', {
    line,
    day: formatDayKey(mine.date, wallParts(now, viewerZone, language).year, language),
    time: mine.time,
  })
}
