import { useEffect, useRef, useState } from 'react'

/** How often the daily clocks tick. */
export const MINUTE_MS = 60_000

/**
 * The daily lines' clock (D-11, UI-SPEC U20): `Date.now()`, read once on mount and then once a
 * minute, so a due line turns at the due time with no refetch and render stays pure. `onTick`
 * (the latest one; it never restarts the timer) runs on every tick after the clock moved, for the
 * daily form's check of a team day that turned. While `enabled` is false nothing ticks (a hidden
 * form); the clock resumes on the next minute.
 */
export const useMinuteClock = (enabled = true, onTick?: () => void): number => {
  const [now, setNow] = useState(() => Date.now())
  const tickRef = useRef(onTick)
  useEffect(() => {
    tickRef.current = onTick
  })
  useEffect(() => {
    if (!enabled) return
    const id = setInterval(() => {
      setNow(Date.now())
      tickRef.current?.()
    }, MINUTE_MS)
    return () => clearInterval(id)
  }, [enabled])
  return now
}
