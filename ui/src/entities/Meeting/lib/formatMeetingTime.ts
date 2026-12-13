import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'
import {
  monthName,
  wallParts,
  wallToUtc,
  weekdayName,
  zoneLabel,
  zoneOffsetMinutes,
  type WallParts,
} from '@/shared/lib/timeZone'

/**
 * The meeting time display rule and its date helpers (D-07; Phase 7 UI-SPEC "Time display rule",
 * U3, U5, U6). Pure, `Intl` only (through `shared/lib/timeZone`): every zone goes through
 * `safeZone` there, so a zone this browser does not know falls back to the browser's zone and
 * nothing throws in render. Nothing here reads the host zone on its own: callers pass the viewer's
 * zone (`me.timezone`) and the organizer's (`occurrence.tz`).
 */

const DAY_MS = 86_400_000
const DAY_RE = /^\d{4}-\d{2}-\d{2}$/

type Instant = string | number | Date

const toMs = (at: Instant): number =>
  at instanceof Date ? at.getTime() : typeof at === 'number' ? at : Date.parse(at)

/** The kind tag text (UI-SPEC "Meeting row"): `one_on_one` is `1:1`, the others capitalised. */
export const KIND_LABELS: Readonly<Record<string, string>> = {
  intro: 'Intro',
  sync: 'Sync',
  retro: 'Retro',
  demo: 'Demo',
  rehearsal: 'Rehearsal',
  one_on_one: '1:1',
  other: 'Other',
}

// The worded labels live in the i18n dictionaries (`meetings.kind*`); `KIND_LABELS` stays the
// English table the form iterates for its option values.
const KIND_KEYS: Readonly<Record<string, TranslationKey>> = {
  intro: 'meetings.kindIntro',
  sync: 'meetings.kindSync',
  retro: 'meetings.kindRetro',
  demo: 'meetings.kindDemo',
  rehearsal: 'meetings.kindRehearsal',
  one_on_one: 'meetings.kindOneOnOne',
  other: 'meetings.kindOther',
}

/** The kind's label; an unknown kind from a newer server reads as itself, capitalised. */
export const kindLabel = (kind: string, language: Language = 'en'): string => {
  const key = Object.hasOwn(KIND_KEYS, kind) ? KIND_KEYS[kind] : undefined
  if (key) return translate(language, key)
  return kind ? kind.charAt(0).toUpperCase() + kind.slice(1) : ''
}

/** True for a strict `YYYY-MM-DD` that is a real calendar date. */
export const isDayKey = (value: string | null | undefined): value is string => {
  if (!value || !DAY_RE.test(value)) return false
  const [y, m, d] = value.split('-').map(Number)
  const at = new Date(Date.UTC(y, m - 1, d))
  return at.getUTCFullYear() === y && at.getUTCMonth() === m - 1 && at.getUTCDate() === d
}

const keyParts = (key: string) => {
  const [y, m, d] = key.split('-').map(Number)
  return { y, m, d }
}

const pad = (n: number, width: number) => String(n).padStart(width, '0')

/**
 * `key` plus `days` calendar days (`2026-11-09` + 7 → `2026-11-16`), zone-free. Built from the
 * UTC parts, never `toISOString` (which writes year 10000 as `+010000`).
 */
export const shiftDayKey = (key: string, days: number): string => {
  const { y, m, d } = keyParts(key)
  const at = new Date(Date.UTC(y, m - 1, d) + days * DAY_MS)
  return `${pad(at.getUTCFullYear(), 4)}-${pad(at.getUTCMonth() + 1, 2)}-${pad(at.getUTCDate(), 2)}`
}

/** The weekday of a day key, `0` = Sunday. */
const weekdayOf = (key: string): number => {
  const { y, m, d } = keyParts(key)
  return new Date(Date.UTC(y, m - 1, d)).getUTCDay()
}

/** The viewer's calendar day (`YYYY-MM-DD`) at `at` in `zone`. */
export const dayKeyOf = (at: Instant, zone: string | null | undefined): string =>
  wallParts(toMs(at), zone).date

/**
 * `Thu 12 Nov` for a day key, plus ` 2027` when its year is not `currentYear` (U6); `чт 12 нояб.`
 * in Russian. The weekday and month names are the fixed tables, never ICU's.
 */
export const formatDayKey = (key: string, currentYear?: number, language: Language = 'en'): string => {
  const { y, m, d } = keyParts(key)
  const base = `${weekdayName(weekdayOf(key), language)} ${d} ${monthName(m - 1, language)}`
  return currentYear === undefined || y === currentYear ? base : `${base} ${y}`
}

/**
 * The meeting date of an instant in `zone`: `Thu 12 Nov`, plus ` 2027` when the year differs from
 * the viewer's current year (at `now` in the same zone).
 */
export const formatMeetingDate = (
  at: Instant,
  zone: string | null | undefined,
  now: Instant,
  language: Language = 'en',
): string => formatDayKey(dayKeyOf(at, zone), wallParts(toMs(now), zone).year, language)

/** The lengths the meeting form and the Move modal offer (UI-SPEC "Meeting form"); the rest is Custom. */
export const MEETING_DURATIONS: readonly number[] = [15, 30, 45, 60, 90]

/** `15 min`, `45 min`, `1 h`, `1 h 30 min`, `8 h` — in the reader's language. */
export const formatDuration = (minutes: number, language: Language = 'en'): string => {
  const total = Math.max(0, Math.round(minutes))
  const h = Math.floor(total / 60)
  const m = total % 60
  if (h === 0) return translate(language, 'meetings.durationMinutes', { minutes: m })
  return m === 0
    ? translate(language, 'meetings.durationHours', { hours: h })
    : translate(language, 'meetings.durationHoursMinutes', { hours: h, minutes: m })
}

export interface MeetingTimeOptions {
  /** The viewer's effective zone (`me.timezone`). */
  viewerZone: string | null | undefined
  /** The organizer's zone (`occurrence.tz`). */
  organizerZone: string | null | undefined
  /** The end, for `range`. */
  endIso?: string
  /** Put the end on the viewer side (`22:00–23:00`, `23:30–00:30 +1 day`), rule 7. */
  range?: boolean
  /** Show the viewer's weekday in cases 2 and 3 (default true); case 4 always keeps both, rule 5. */
  weekday?: boolean
  /** `Today` / `Tomorrow` instead of the viewer's weekday when it applies, rule 6. Needs `now`. */
  relative?: boolean
  /** The current instant, for `relative`. */
  now?: Instant
  /**
   * The viewer's day (`YYYY-MM-DD`) a list shows the row under. When it is not the start's day
   * (a call still on from yesterday, listed under today), the start keeps its weekday and the end
   * on that day takes no ` +1 day` (`Sun 23:30–00:30` under Mon, R2 WR-03).
   */
  listedOn?: string
}

export interface MeetingTime {
  /** The viewer side as one string: `Thu 22:00 (your time)`, or `Thu 20:00` with no hint. */
  viewer: string
  /** The viewer's time alone (`22:00–23:00`, `Fri 03:00`), the part a row sets in 600. */
  when: string
  /** The organizer side (`20:00 MSK`, `Thu 20:00 MSK`), `null` when both wall clocks agree. */
  hint: string | null
}

/**
 * The time display rule (D-07, UI-SPEC rules 1-8). Compares the viewer's and the organizer's wall
 * date and time (U5: two zones with the same offset show no hint):
 * - same wall clock: only the viewer side, `Thu 20:00`;
 * - same date, other time: `Thu 22:00 (your time)` with the hint `20:00 MSK`;
 * - other date: the weekday on both sides, `Fri 03:00 (your time)` with `Thu 20:00 MSK`.
 * `weekday: false` drops the viewer's weekday in the first two cases only; `relative` says
 * `Today` / `Tomorrow` (in the viewer's zone) instead of the viewer's weekday; `range` puts the
 * end on the viewer side only, with ` +1 day` when it falls on the viewer's next day. Join
 * `viewer` and `hint` with ` · `.
 *
 * `language` switches the WORDS around the times (`Today`, ` +1 day`, `(your time)`) and the
 * weekday/month names (the fixed tables since 13-16, never ICU's); the wall clocks and the zone
 * labels (`MSK`, `EST`, cities) are data and stay verbatim.
 */
export const formatMeetingTime = (
  startIso: string,
  opts: MeetingTimeOptions,
  language: Language = 'en',
): MeetingTime => {
  const start = toMs(startIso)
  const v = wallParts(start, opts.viewerZone, language)
  const o = wallParts(start, opts.organizerZone, language)
  const sameDate = v.date === o.date
  const sameClock = sameDate && v.time === o.time

  const carried = opts.listedOn !== undefined && opts.listedOn !== v.date
  let time = v.time
  if (opts.range && opts.endIso) {
    const end = toMs(opts.endIso)
    time = `${v.time}–${wallParts(end, opts.viewerZone, language).time}`
    // Ends on the viewer's next day (an end at 00:00 sharp does not count): ` +1 day` (R1 IN-02),
    // unless the row is listed under the end's day with its start's weekday (R2 WR-03).
    const endDate = wallParts(end - 60_000, opts.viewerZone).date
    if (endDate !== v.date && !(carried && endDate === opts.listedOn)) {
      time = `${time}${translate(language, 'meetings.nextDay')}`
    }
  }

  const word = dayWord(v, opts, language)
  const showWord =
    carried || !sameDate || opts.weekday !== false || (opts.relative && word !== v.weekday)
  const when = showWord ? `${word} ${time}` : time

  if (sameClock) return { viewer: when, when, hint: null }
  const label = zoneLabel(opts.organizerZone, start)
  const hint = sameDate ? `${o.time} ${label}` : `${o.weekday} ${o.time} ${label}`
  const viewer = translate(language, 'meetings.viewerYourTime', { when })
  return { viewer, when, hint }
}

/** The viewer's day word: `Today` / `Tomorrow` under `relative`, else the weekday. */
const dayWord = (v: WallParts, opts: MeetingTimeOptions, language: Language): string => {
  if (!opts.relative || opts.now === undefined) return v.weekday
  const today = dayKeyOf(opts.now, opts.viewerZone)
  if (v.date === today) return translate(language, 'meetings.today')
  if (v.date === shiftDayKey(today, 1)) return translate(language, 'meetings.tomorrow')
  return v.weekday
}

/** `viewer · hint`, or `viewer` alone: the plain-text form of a time line (aria labels, tests). */
export const meetingTimeText = (t: MeetingTime): string => (t.hint ? `${t.viewer} · ${t.hint}` : t.viewer)

/**
 * The UTC instant of 00:00 on the day `key` in `zone`, by the one wall-time rule (`wallToUtc`,
 * the server's `fold=0`): when a DST gap swallows midnight (Santiago, Havana) it is the first
 * valid minute of that day, 01:00, never 23:00 of the day before. `NaN` for a malformed key.
 */
export const zonedMidnight = (key: string, zone: string | null | undefined): number => {
  const iso = wallToUtc(key, '00:00', zone)
  return iso === null ? Number.NaN : Date.parse(iso)
}

/**
 * The Monday (`YYYY-MM-DD`) of the week holding `date`: a day key as is, an instant as its day in
 * `zone` (the viewer's). ISO weeks: Monday first, Sunday last.
 */
export const mondayOf = (date: Instant, zone: string | null | undefined): string => {
  const key = typeof date === 'string' && DAY_RE.test(date) ? date : dayKeyOf(date, zone)
  const back = (weekdayOf(key) + 6) % 7
  return shiftDayKey(key, -back)
}

/**
 * The weeks `/meetings` can show (R1 WR-01): the server answers dates from 2000-01-01 to
 * 2100-01-01 only, so the first week is the one starting Mon 3 Jan 2000 and the last is the one
 * starting Mon 21 Dec 2099 (the week after it would end past 2100-01-01). A `?week` outside them
 * is dropped, and Previous / Next stop there.
 */
export const FIRST_WEEK = '2000-01-03'
export const LAST_WEEK = '2099-12-21'

/** True for a Monday key the week view can ask the server for. */
export const isShownWeek = (monday: string): boolean => monday >= FIRST_WEEK && monday <= LAST_WEEK

export interface IsoRange {
  from: string
  to: string
}

/** The week query (Contract 2): Monday 00:00 → next Monday 00:00 in `zone`, as UTC ISO. */
export const weekRange = (monday: string, zone: string | null | undefined): IsoRange => ({
  from: new Date(zonedMidnight(monday, zone)).toISOString(),
  to: new Date(zonedMidnight(shiftDayKey(monday, 7), zone)).toISOString(),
})

/** The number of days the Agenda covers from today (U20). */
export const AGENDA_DAYS = 30

/** The Agenda query (Contract 2): today 00:00 in `zone` → 30 days later, as UTC ISO. */
export const agendaRange = (now: Instant, zone: string | null | undefined): IsoRange => {
  const today = dayKeyOf(now, zone)
  return {
    from: new Date(zonedMidnight(today, zone)).toISOString(),
    to: new Date(zonedMidnight(shiftDayKey(today, AGENDA_DAYS), zone)).toISOString(),
  }
}

/**
 * The week label (UI-SPEC "Week tab"): `9–15 Nov`, `30 Nov – 6 Dec`, and the year on both ends
 * when the week spans years or is not in `currentYear` (`28 Dec 2026 – 3 Jan 2027`).
 */
export const formatWeekLabel = (monday: string, currentYear: number, language: Language = 'en'): string => {
  const sunday = shiftDayKey(monday, 6)
  const a = keyParts(monday)
  const b = keyParts(sunday)
  const withYear = a.y !== b.y || a.y !== currentYear
  if (a.m === b.m && a.y === b.y) {
    return `${a.d}–${b.d} ${monthName(b.m - 1, language)}${withYear ? ` ${b.y}` : ''}`
  }
  const end = (p: { y: number; m: number; d: number }) =>
    `${p.d} ${monthName(p.m - 1, language)}${withYear ? ` ${p.y}` : ''}`
  return `${end(a)} – ${end(b)}`
}

export interface RepeatSource {
  /** The organizer's wall time of the first occurrence, `YYYY-MM-DDTHH:MM` in `tz`. */
  start_local: string
  tz: string
  /** `once` | `weekly` | `biweekly`. */
  recurrence: string
  duration_min: number
  /** The last day of a repeat (`YYYY-MM-DD`, inclusive), if any. */
  until_date?: string | null
}

/**
 * The repeat line of the Drawer (UI-SPEC "Occurrence Drawer"), in the organizer's zone:
 * `Every Thu at 20:00 MSK · 1 h`, `Every 2 weeks on Thu at 20:00 MSK · 1 h 30 min` or
 * `One-off · 15 min`, plus ` · until Thu 17 Dec` (with the year when it is not the current one in
 * that zone at `now`) for a repeat with an end. The zone label is taken at the series' start.
 * Only the words translate; the weekday, times and zone label stay verbatim (13-09).
 */
export const describeRepeat = (
  series: RepeatSource,
  now: Instant = Date.now(),
  language: Language = 'en',
): string => {
  const duration = formatDuration(series.duration_min, language)
  if (series.recurrence !== 'weekly' && series.recurrence !== 'biweekly') {
    return translate(language, 'meetings.repeatOnce', { duration })
  }
  const day = series.start_local.slice(0, 10)
  const time = series.start_local.slice(11, 16)
  const weekday = isDayKey(day) ? weekdayName(weekdayOf(day), language) : ''
  // The start's instant, near enough for the label (EST vs EDT): the wall time read as UTC, moved
  // by the zone's offset there.
  const wall = Date.parse(`${series.start_local}:00Z`)
  const at = Number.isNaN(wall) ? toMs(now) : wall - zoneOffsetMinutes(series.tz, wall) * 60_000
  const where = `${time} ${zoneLabel(series.tz, at)}`
  const line =
    series.recurrence === 'weekly'
      ? translate(language, 'meetings.repeatWeekly', { weekday, where, duration })
      : translate(language, 'meetings.repeatBiweekly', { weekday, where, duration })
  if (!series.until_date || !isDayKey(series.until_date)) return line
  const until = formatDayKey(series.until_date, wallParts(toMs(now), series.tz).year, language)
  return `${line}${translate(language, 'meetings.repeatUntil', { day: until })}`
}
