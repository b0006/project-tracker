/**
 * A day label for the team views (UI-SPEC "Day labels", U17): `today`, `yesterday`, otherwise
 * `Tue, Nov 3`, plus `, 2025` only when the year differs from `today`'s.
 *
 * Both inputs are the server's local `YYYY-MM-DD` strings in TEAM_TZ (`last_active_on`, `today`).
 * They are split by hand and formatted in UTC, so the browser's time zone never shifts a day.
 * A malformed `date` comes back unchanged.
 */

const WEEKDAY_MONTH_DAY = new Intl.DateTimeFormat('en-US', {
  weekday: 'short',
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
})

const DAY_MS = 24 * 60 * 60 * 1000

/**
 * A server `YYYY-MM-DD` day (already a TEAM_TZ day) as a UTC midnight `Date`, so the browser's
 * zone never shifts it; null for a malformed or impossible day. The one day parser of the team
 * views: `entities/Daily` builds its day helpers on it (it lives here because `shared` cannot
 * import an entity).
 */
export const parseTeamDay = (value: string): Date | null => {
  const parts = value.split('-')
  if (parts.length !== 3 || parts.some((p) => !/^\d+$/.test(p))) return null
  const [y, m, d] = parts.map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  // Rejects 2026-02-30 and friends, which Date.UTC would roll into the next month.
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) {
    return null
  }
  return date
}

export const formatTeamDay = (date: string, today: string): string => {
  const day = parseTeamDay(date)
  if (!day) return date
  const now = parseTeamDay(today)
  if (now) {
    const diff = Math.round((now.getTime() - day.getTime()) / DAY_MS)
    if (diff === 0) return 'today'
    if (diff === 1) return 'yesterday'
  }
  const label = WEEKDAY_MONTH_DAY.format(day)
  return now && now.getUTCFullYear() === day.getUTCFullYear()
    ? label
    : `${label}, ${day.getUTCFullYear()}`
}
