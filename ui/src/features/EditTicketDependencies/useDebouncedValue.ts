import { useEffect, useState } from 'react'

/** The pickers' search delay, the Quick open one (UI-SPEC Contract 1 "Search"). */
export const SEARCH_DEBOUNCE_MS = 250

/**
 * `value`, once it has stayed the same for `ms`. The `QuickOpen` behaviour, kept here because a
 * feature cannot import a widget.
 */
export const useDebouncedValue = <T>(value: T, ms = SEARCH_DEBOUNCE_MS): T => {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return debounced
}
