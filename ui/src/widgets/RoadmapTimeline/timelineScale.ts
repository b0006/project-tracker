// The timeline's week scale (ADR 0031), pure: server `YYYY-MM-DD` days in, percentages out. Days
// are UTC midnights (`parseTeamDay`), so the browser's zone never shifts a bar.
import { parseTeamDay } from '@/shared/lib/formatTeamDay'

const DAY_MS = 24 * 60 * 60 * 1000
/** Today joins the scale when it is at most this far outside the planned dates. */
export const TODAY_REACH_DAYS = 28

export interface TimelineWeek {
  /** The Monday, `YYYY-MM-DD`. */
  day: string
  /** `Nov 9` on the first week and on each month's first week, else the day of the month. */
  label: string
}

export interface TimelineScale {
  /** UTC ms of the first Monday. */
  start: number
  days: number
  weeks: TimelineWeek[]
}

const MONTH = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)
/** The Monday of the week `ms` falls in. */
const mondayOf = (ms: number) => ms - ((new Date(ms).getUTCDay() + 6) % 7) * DAY_MS

/**
 * Whole weeks, Monday to Sunday, from the earliest start to the latest due date of `windows`;
 * `today` stretches it when it lies within `TODAY_REACH_DAYS` outside them. Null when no window
 * has two real dates.
 */
export const buildScale = (
  windows: readonly { start_date: string | null; due_date: string | null }[],
  today: string,
): TimelineScale | null => {
  let first = Infinity
  let last = -Infinity
  for (const w of windows) {
    const start = w.start_date ? parseTeamDay(w.start_date) : null
    const due = w.due_date ? parseTeamDay(w.due_date) : null
    if (!start || !due) continue
    first = Math.min(first, start.getTime())
    last = Math.max(last, due.getTime())
  }
  if (!Number.isFinite(first) || last < first) return null
  const now = parseTeamDay(today)?.getTime()
  if (now !== undefined) {
    const reach = TODAY_REACH_DAYS * DAY_MS
    if (now < first && first - now <= reach) first = now
    if (now > last && now - last <= reach) last = now
  }
  const start = mondayOf(first)
  const count = Math.floor((mondayOf(last) - start) / (7 * DAY_MS)) + 1
  const weeks: TimelineWeek[] = []
  let month = -1
  for (let i = 0; i < count; i += 1) {
    const date = new Date(start + i * 7 * DAY_MS)
    const dayOfMonth = String(date.getUTCDate())
    const newMonth = date.getUTCMonth() !== month
    month = date.getUTCMonth()
    weeks.push({
      day: iso(date.getTime()),
      label: newMonth ? `${MONTH.format(date)} ${dayOfMonth}` : dayOfMonth,
    })
  }
  return { start, days: count * 7, weeks }
}

const clamp = (n: number) => Math.min(100, Math.max(0, n))

/** Where a day starts on the scale, in percent; null for a malformed day. */
export const dayOffset = (scale: TimelineScale, day: string): number | null => {
  const date = parseTeamDay(day)
  if (!date) return null
  return ((date.getTime() - scale.start) / DAY_MS / scale.days) * 100
}

/** A bar from the start of `start` to the end of `due`: `left` and `width` in percent. */
export const barSpan = (
  scale: TimelineScale,
  start: string,
  due: string,
): { left: number; width: number } | null => {
  const from = dayOffset(scale, start)
  const to = dayOffset(scale, due)
  if (from === null || to === null) return null
  const left = clamp(from)
  const right = clamp(to + 100 / scale.days)
  return { left, width: Math.max(0, right - left) }
}

/**
 * The today line: the middle of today's day, in percent, or null when today is off the scale (the
 * plan is far in the future or long past).
 */
export const todayOffset = (scale: TimelineScale, today: string): number | null => {
  const from = dayOffset(scale, today)
  if (from === null) return null
  const mid = from + 50 / scale.days
  return mid < 0 || mid > 100 ? null : mid
}
