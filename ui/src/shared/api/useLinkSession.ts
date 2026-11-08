import { useEffect, useMemo, useReducer, useSyncExternalStore } from 'react'
import { getAccessToken, getLinkSession, subscribeAccessToken, type LinkSession } from './tokenManager'

/**
 * The open fresh-link window, or null (D-10, U10; UI-SPEC Interaction Contract 4). Re-renders when
 * the access token changes (a sign-in, a password change, a refresh) and once more when the
 * window ends: one timer, no polling. Display only; the server stays the authority.
 */
export function useLinkSession(): LinkSession | null {
  // The token is the snapshot: a stable string, so React re-renders only when it changes.
  const token = useSyncExternalStore(subscribeAccessToken, getAccessToken)
  // Fired by the timer at the window's end: the next render reads the clock again.
  const [, rerender] = useReducer((n: number) => n + 1, 0)
  // Read on every render (cheap): the clock, not only the token, can close the window.
  const untilMs = token ? (getLinkSession()?.until.getTime() ?? null) : null

  useEffect(() => {
    if (untilMs === null) return
    // One millisecond past `until`, so a timer that fires a little early still finds it closed.
    const timer = setTimeout(rerender, Math.max(0, untilMs - Date.now() + 1))
    return () => clearTimeout(timer)
  }, [untilMs])

  return useMemo(() => (untilMs === null ? null : { until: new Date(untilMs) }), [untilMs])
}
