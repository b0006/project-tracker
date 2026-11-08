import { plural } from './plural'

const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

/**
 * A server age in seconds as text (UI-SPEC U24): `4 s ago`, `3 min ago`, `2 h ago`, `1 day ago`,
 * `3 days ago`. Each unit is rounded down, so 59.9 s is still `59 s ago` and 60 s is `1 min ago`.
 * The age is always the server's number; this never reads the browser's clock.
 * A negative age (a heartbeat a little in the future) reads as `0 s ago`; NaN or Infinity
 * cannot be a real age and comes back as `a while ago`, never a throw.
 */
export const formatAge = (seconds: number): string => {
  if (!Number.isFinite(seconds)) return 'a while ago'
  const s = Math.max(0, Math.floor(seconds))
  if (s < MINUTE) return `${s} s ago`
  if (s < HOUR) return `${Math.floor(s / MINUTE)} min ago`
  if (s < DAY) return `${Math.floor(s / HOUR)} h ago`
  return `${plural(Math.floor(s / DAY), 'day')} ago`
}
