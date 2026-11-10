/** Join turns into the primary **Join now** this long before the start (U16). */
export const JOIN_EARLY_MS = 15 * 60_000

/** The call link is used as an `href` only when it starts with `https://` (U18, T-07-54). */
export const isSafeCallUrl = (url: string | null | undefined): url is string =>
  typeof url === 'string' && url.startsWith('https://')

interface Timed {
  start: string
  end: string
}

/** The occurrence is over: its end is at or before `now` (the page's minute clock). */
export const isPastOccurrence = (occ: Timed, now: number): boolean => Date.parse(occ.end) <= now

/** The occurrence is on: start ≤ now < end. */
export const isInProgress = (occ: Timed, now: number): boolean =>
  Date.parse(occ.start) <= now && now < Date.parse(occ.end)

/** The server's statuses that are off: no Join, no counts, a struck title. */
export const isOffStatus = (status: string): boolean =>
  status === 'skipped' || status === 'cancelled'
