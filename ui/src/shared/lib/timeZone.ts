/**
 * Time zone helpers (Phase 7, UI-SPEC "Time display rule", U3, U4). Pure, `Intl` only: no date or
 * zone library. Every function that takes a zone goes through `safeZone`, so a zone this browser's
 * `Intl` does not know (an old ICU, a name from a newer tzdata) falls back to the browser's zone
 * and nothing throws in render.
 */

/** The browser's resolved IANA zone, `''` when the engine reports none. */
export const browserZone = (): string => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? ''
  } catch {
    return ''
  }
}

/** True when this browser's `Intl` can format times in `tz` (no `RangeError`). */
export const canFormatZone = (tz: string | null | undefined): boolean => {
  if (!tz) return false
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: tz })
    return true
  } catch {
    return false
  }
}

/**
 * `tz` when this browser can format it, else the browser's zone; `undefined` (Intl's own default)
 * when the browser reports none either.
 */
export const safeZone = (tz: string | null | undefined): string | undefined => {
  if (tz && canFormatZone(tz)) return tz
  return browserZone() || undefined
}

const toDate = (at: Date | number): Date => (at instanceof Date ? at : new Date(at))

const zoneNamePart = (
  tz: string | null | undefined,
  at: Date | number,
  style: 'short' | 'shortOffset',
): string => {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: safeZone(tz),
    timeZoneName: style,
  }).formatToParts(toDate(at))
  return parts.find((p) => p.type === 'timeZoneName')?.value ?? ''
}

/**
 * The zone's UTC offset at `at` as `UTC+3`, `UTC+5:30`, `UTC-5` or `UTC+0`, from `Intl`'s
 * `shortOffset` name (`GMT+3`, `GMT+5:30`, `GMT`). The minus is the ASCII hyphen-minus, so a
 * search for `-5` matches.
 */
export const zoneOffsetLabel = (tz: string | null | undefined, at: Date | number = new Date()): string => {
  const raw = zoneNamePart(tz, at, 'shortOffset').replace(/\u2212/g, '-')
  const offset = raw.replace(/^(GMT|UTC)/, '')
  return `UTC${offset === '' ? '+0' : offset}`
}

/** The minutes of a `zoneOffsetLabel` (`UTC+5:30` → 330, `UTC-5` → -300, `UTC+0` → 0). */
export const offsetLabelMinutes = (label: string): number => {
  const match = /^UTC([+-])(\d{1,2})(?::(\d{2}))?$/.exec(label)
  if (!match) return 0
  const minutes = Number(match[2]) * 60 + Number(match[3] ?? 0)
  return match[1] === '-' ? -minutes : minutes
}

/** The zone's UTC offset at `at` in minutes (`Asia/Kolkata` → 330, `America/New_York` in winter → -300). */
export const zoneOffsetMinutes = (tz: string | null | undefined, at: Date | number = new Date()): number =>
  offsetLabelMinutes(zoneOffsetLabel(tz, at))

/**
 * The zone's name for a page header or a time line: the last IANA segment with `_` as a space
 * (`Europe/Moscow` → `Moscow`, `America/New_York` → `New York`); `''` for no zone.
 */
export const teamZoneLabel = (tz?: string): string => {
  if (!tz) return ''
  const last = tz.split('/').pop() ?? ''
  return last.replace(/_/g, ' ')
}

// Abbreviations `Intl` does not produce in `en-US`: every browser renders Moscow as `GMT+3`.
const ZONE_ABBREVIATIONS: Readonly<Record<string, string>> = { 'Europe/Moscow': 'MSK' }

/**
 * The short label of a zone in a time line (U3), first match wins: the fixed abbreviation map,
 * then the `en-US` short name at `at` when it is 3–5 capital letters and not a `GMT…` offset
 * (`EST` / `EDT`, `PST`, `UTC`), then the city (`Berlin`, `Yekaterinburg`, `Buenos Aires`).
 */
export const zoneLabel = (tz: string | null | undefined, at: Date | number = new Date()): string => {
  const zone = safeZone(tz)
  if (zone && Object.hasOwn(ZONE_ABBREVIATIONS, zone)) return ZONE_ABBREVIATIONS[zone]
  const short = zoneNamePart(zone, at, 'short')
  if (/^[A-Z]{3,5}$/.test(short) && !short.startsWith('GMT')) return short
  return teamZoneLabel(zone ?? browserZone())
}

/**
 * Fixed English names, so a label never depends on the ICU version (`Sept` in newer en-GB data).
 * The one table for every meeting surface (U6): `entities/Meeting` imports it from here.
 */
export const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const

export interface WallParts {
  /** `YYYY-MM-DD` */
  date: string
  /** `HH:mm`, 24-hour */
  time: string
  /** `Mon` … `Sun` */
  weekday: string
  day: number
  /** `Jan` … `Dec` */
  month: string
  year: number
}

/** The wall clock at `at` in `tz`: date, `HH:mm`, weekday, day, month and year. */
export const wallParts = (at: Date | number, tz: string | null | undefined): WallParts => {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: safeZone(tz),
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(toDate(at))
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((p) => p.type === type)?.value ?? ''
  const year = Number(part('year'))
  const monthNum = Number(part('month'))
  const day = Number(part('day'))
  // An engine that still says `24` for midnight under h23.
  const hour = part('hour') === '24' ? '00' : part('hour')
  const weekday = WEEKDAYS[new Date(Date.UTC(year, monthNum - 1, day)).getUTCDay()]
  return {
    date: `${part('year')}-${part('month')}-${part('day')}`,
    time: `${hour}:${part('minute')}`,
    weekday,
    day,
    month: MONTHS[monthNum - 1],
    year,
  }
}

/** The `HH:mm` (24-hour) at `at` in `tz`. */
export const formatClock = (at: Date | number, tz: string | null | undefined): string =>
  wallParts(at, tz).time

const HOUR_MS = 3_600_000

/**
 * The UTC instant (ISO) of the wall time `date` (`YYYY-MM-DD`) `time` (`HH:mm`) in `tz`, by the
 * server's rule (`zoneinfo` with `fold=0`, RESEARCH A1): an ambiguous fall-back time is its first
 * instant; a time inside a spring-forward gap takes the offset from before the gap, so 02:30 in
 * Berlin on 2027-03-28 is 01:30Z, which the zone shows as 03:30. Only previews use this: a write
 * sends the wall time and the zone as typed. `null` for a malformed date or time; an unknown zone
 * falls back to the browser's (through `safeZone`), never throws.
 */
export const wallToUtc = (date: string, time: string, tz: string | null | undefined): string | null => {
  const d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date)
  const t = /^(\d{2}):(\d{2})$/.exec(time)
  if (!d || !t) return null
  const [y, m, day, h, min] = [d[1], d[2], d[3], t[1], t[2]].map(Number)
  const wall = Date.UTC(y, m - 1, day, h, min)
  const check = new Date(wall)
  if (
    check.getUTCFullYear() !== y ||
    check.getUTCMonth() !== m - 1 ||
    check.getUTCDate() !== day ||
    check.getUTCHours() !== h ||
    check.getUTCMinutes() !== min
  ) {
    return null
  }
  // The offsets a day either side: at most one change sits between them (tzdata has no zone
  // with two changes within 48 hours since 2000).
  const before = zoneOffsetMinutes(tz, wall - 24 * HOUR_MS)
  const after = zoneOffsetMinutes(tz, wall + 24 * HOUR_MS)
  const candidates = [...new Set([before, after])]
    .map((offset) => wall - offset * 60_000)
    .filter((at) => wall - zoneOffsetMinutes(tz, at) * 60_000 === at)
  // Two valid instants: the wall time repeats (fall back), take the first. None: a gap (spring
  // forward), take the offset from before it.
  const at = candidates.length > 0 ? Math.min(...candidates) : wall - before * 60_000
  return new Date(at).toISOString()
}
