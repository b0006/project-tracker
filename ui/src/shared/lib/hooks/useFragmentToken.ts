import { useLayoutEffect, useState } from 'react'

const readFragment = (): string | null => {
  const raw = window.location.hash.replace(/^#/, '')
  return raw === '' ? null : raw
}

/**
 * The token of an emailed link, read once from the URL fragment and cleared from the address
 * bar at once (UI-SPEC A12, Interaction Contract 3). The state initializer reads the fragment
 * on the first render. The layout effect then replaces the history entry without the fragment.
 * That happens before the first paint and before any request, so the token never stays in the
 * address bar, the history entry or a screenshot. A reload finds no fragment and gets `null`.
 *
 * The token lives in the caller's component state only: never in Redux, the RTK cache,
 * storage or a log.
 */
export const useFragmentToken = (): string | null => {
  const [token] = useState(readFragment)

  useLayoutEffect(() => {
    if (!window.location.hash) return
    // Keep the router's own history state (its entry key and index); only the URL changes.
    window.history.replaceState(
      window.history.state,
      '',
      window.location.pathname + window.location.search,
    )
  }, [])

  return token
}
