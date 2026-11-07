/**
 * A cycle's Monday–Friday range for display (UI-SPEC "Date range format", U18): `Nov 9–13` in
 * one month, `Nov 30 – Dec 4` across months and `Dec 28 – Jan 1` across years (W53), never with a
 * year, because the ISO key already carries it.
 *
 * The inputs are the server's local `first_day` / `last_day` date strings (`YYYY-MM-DD`). They are
 * split by hand and formatted in UTC, so the browser's time zone never shifts a day.
 */

const MONTH_DAY = new Intl.DateTimeFormat('en-US', {
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
})

const parseDay = (value: string): Date | null => {
  const parts = value.split('-').map(Number)
  if (parts.length !== 3 || parts.some((n) => !Number.isInteger(n))) return null
  const [y, m, d] = parts
  const date = new Date(Date.UTC(y, m - 1, d))
  return Number.isNaN(date.getTime()) ? null : date
}

export const formatCycleRange = (firstDay: string, lastDay: string): string => {
  const start = parseDay(firstDay)
  const end = parseDay(lastDay)
  if (!start || !end) return `${firstDay} – ${lastDay}`
  const sameMonth =
    start.getUTCFullYear() === end.getUTCFullYear() && start.getUTCMonth() === end.getUTCMonth()
  if (sameMonth) return `${MONTH_DAY.format(start)}–${end.getUTCDate()}`
  return `${MONTH_DAY.format(start)} – ${MONTH_DAY.format(end)}`
}
