import { useEffect, useRef, useState } from 'react'

/** How often the daily clocks tick. */
export const MINUTE_MS = 60_000

/**
 * The daily lines' clock (D-11, UI-SPEC U20): `Date.now()`, read on mount, again right when the
 * clock (re)activates and then once a minute, so a due line turns at the due time with no refetch
 * and render stays pure. `onTick` (the latest one; it never restarts the timer) runs on every
 * tick, including the one on (re)activation, for the daily form's check of a team day that
 * changed. While `enabled` is false nothing ticks (a hidden form).
 */
export const useMinuteClock = (enabled = true, onTick?: () => void): number => {
  const [now, setNow] = useState(() => Date.now())
  const tickRef = useRef(onTick)
  useEffect(() => {
    tickRef.current = onTick
  })
  useEffect(() => {
    if (!enabled) return
    const tick = () => {
      setNow(Date.now())
      tickRef.current?.()
    }
    // A clock that was stopped (a hidden form) is stale at once: refresh it now, not in a minute.
    // A timer rather than a setState in the effect body.
    const first = setTimeout(tick, 0)
    const id = setInterval(tick, MINUTE_MS)
    return () => {
      clearTimeout(first)
      clearInterval(id)
    }
  }, [enabled])
  return now
}
