import type { Language } from '@/shared/const/languages'
import { parseTeamDay } from '@/shared/lib/formatTeamDay'

/**
 * Daily times in team time (D-11, UI-SPEC U12). The server sends the team's IANA zone (`tz`, the
 * `TEAM_TZ` name) with every daily read, and every daily time is shown in it, so a teammate whose
 * browser sits in another zone still reads the due time as "13:00" and a post as "10:42". No date
 * library: `Intl` only.
 */

const TIME_PARTS = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' } as const

/**
 * The `HH:mm` (24-hour) of a server timestamp in the team's zone, e.g. `10:42` for
 * `2026-11-10T07:42:00Z` in `Europe/Moscow`. With no zone the browser's is used (an old server
 * without `tz`), and the same for a zone this browser's `Intl` does not know (a mistyped
 * `TEAM_TZ`, an old ICU): it runs in render on the Daily page, the Team cards and My work, so it
 * never throws. An unparseable value comes back unchanged.
 */
export const formatTeamTime = (iso: string, tz?: string): string => {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return iso
  try {
    return new Intl.DateTimeFormat('en-US', { ...TIME_PARTS, timeZone: tz || undefined }).format(
      at,
    )
  } catch {
    return new Intl.DateTimeFormat('en-US', TIME_PARTS).format(at)
  }
}

const DAY_PARTS = { year: 'numeric', month: '2-digit', day: '2-digit' } as const

/**
 * The team's `YYYY-MM-DD` at `now` in `tz` (the server's `TEAM_TZ`), so the form can tell when the
 * team day has turned without waiting for a refetch (U20). With no zone, or one this browser's
 * `Intl` does not know, the browser's zone is used; it never throws.
 */
export const teamToday = (tz?: string, now: Date = new Date()): string => {
  let format: Intl.DateTimeFormat
  try {
    format = new Intl.DateTimeFormat('en-CA', { ...DAY_PARTS, timeZone: tz || undefined })
  } catch {
    format = new Intl.DateTimeFormat('en-CA', DAY_PARTS)
  }
  const parts = format.formatToParts(now)
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? ''
  return `${part('year')}-${part('month')}-${part('day')}`
}

// The zone's city name moved to shared/lib/timeZone.ts (Phase 7, U4), so entities/Meeting and
// entities/TimeZone use it without an entity → entity import; re-exported here unchanged.
export { teamZoneLabel } from '@/shared/lib/timeZone'

const DAY_FORMAT_PARTS = { weekday: 'short', month: 'short', day: 'numeric' } as const

// The day label's locale per language (13-13): `Wed, Nov 11` under `en`, `ср, 11 нояб.` under
// `ru` — the same Intl-locale rule as the shared date helpers. The day and year digits stay data.
const WEEKDAY_MONTH_DAY: Record<Language, Intl.DateTimeFormat> = {
  en: new Intl.DateTimeFormat('en-US', { ...DAY_FORMAT_PARTS, timeZone: 'UTC' }),
  ru: new Intl.DateTimeFormat('ru-RU', { ...DAY_FORMAT_PARTS, timeZone: 'UTC' }),
}

/**
 * The first day the server answers (`daily_service.MIN_DAY`): an earlier `?day=` or picked day is
 * a typo (a year typed half-way, `0202`), never a day to ask for.
 */
export const MIN_DAY = '2000-01-01'

/** True for a strict `YYYY-MM-DD` that names a real date (`2026-11-10`, never `2026-13-40`). */
export const isDay = (value: string): boolean =>
  /^\d{4}-\d{2}-\d{2}$/.test(value) && parseTeamDay(value) !== null

/** The `YYYY-MM-DD` `days` days after `day` (negative: before), in calendar days; `day` itself
 * when it is malformed. */
export const shiftDay = (day: string, days: number): string => {
  const date = parseTeamDay(day)
  if (!date) return day
  return new Date(date.getTime() + days * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)
}

/**
 * A server day as `Wed, Nov 11` (or `ср, 11 нояб.` under `ru`), plus `, 2025` when `today` (the
 * server's team day) is given and its year differs, as `formatTeamDay` does without the relative
 * words. A malformed day comes back unchanged. The weekday and month words are UI copy; the day
 * and year digits stay data.
 */
export const formatDayShort = (day: string, today?: string, language: Language = 'en'): string => {
  const date = parseTeamDay(day)
  if (!date) return day
  const label = WEEKDAY_MONTH_DAY[language].format(date)
  const now = today === undefined ? null : parseTeamDay(today)
  return now && now.getUTCFullYear() !== date.getUTCFullYear()
    ? `${label}, ${date.getUTCFullYear()}`
    : label
}

/**
 * True when `now` is at or past the server's `dueAt` (false for an unparseable one). `now` is the
 * caller's clock (`useMinuteClock`), never read here, so a line using it turns on the clock's tick.
 */
export const isPastDue = (dueAt: string, now: Date): boolean => {
  const due = new Date(dueAt).getTime()
  return !Number.isNaN(due) && now.getTime() >= due
}

/** True for a server day that falls Monday to Friday (false for a malformed one). */
export const isWeekday = (day: string): boolean => {
  const weekday = parseTeamDay(day)?.getUTCDay()
  return weekday !== undefined && weekday >= 1 && weekday <= 5
}

/**
 * True when `now` is at or past `dueAt` and `day` (the server's team day) is Monday to Friday:
 * the only case the "not posted" line turns warning (D-11). Never a "late" label; at the weekend
 * the line stays secondary.
 */
export const isAfterDueOnWeekday = (
  day: string,
  dueAt: string,
  now: Date = new Date(),
): boolean => {
  return isWeekday(day) && isPastDue(dueAt, now)
}
