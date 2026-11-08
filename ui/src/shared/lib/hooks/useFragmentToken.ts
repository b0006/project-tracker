import { useLayoutEffect, useState } from 'react'
import { getRouteSignInLink, getRouteVerifyEmail } from '@/shared/const/router'

// The only pages whose emailed links carry a token in the fragment.
const FRAGMENT_PAGES: ReadonlySet<string> = new Set([getRouteSignInLink(), getRouteVerifyEmail()])

// The token `captureFragmentToken` took from the URL before React started. Memory only: never
// storage, Redux or a log. The hook takes it once, then the slot is emptied on commit.
let captured: string | null = null

const readFragment = (): string | null => {
  const raw = window.location.hash.replace(/^#/, '')
  return raw === '' ? null : raw
}

// Keep the router's own history state (its entry key and index); only the URL changes.
const clearFragment = (): void => {
  if (!window.location.hash) return
  window.history.replaceState(
    window.history.state,
    '',
    window.location.pathname + window.location.search,
  )
}

/**
 * Takes an auth link's token out of the URL synchronously, before `createRoot`, so no script that
 * runs later (an edge-injected analytics beacon, say) can see it in `location.href`. Only on
 * `/signin/link` and `/verify-email`; any other page keeps its fragment (Settings uses
 * `#password`). Call it once, first thing in `main.tsx`.
 */
export const captureFragmentToken = (): void => {
  // IN-R2-01: React Router also renders `/signin/link/` and `/verify-email/`, so the early
  // capture must cover the trailing-slash variants too.
  const path = window.location.pathname.replace(/\/+$/, '') || '/'
  if (!FRAGMENT_PAGES.has(path)) return
  const token = readFragment()
  if (token === null) return
  captured = token
  clearFragment()
}

/**
 * The token of an emailed link, from the URL fragment, which never stays in the address bar or
 * the session history entry. The token normally comes from `captureFragmentToken`; if that did
 * not run, the state initializer reads the fragment and the layout effect clears it before the
 * first paint and before any request. A reload finds no fragment and gets `null`.
 *
 * Opening another link in the same tab is a same-document fragment navigation: no reload and a
 * new history entry holding the token. The `hashchange` listener takes the new token, clears that
 * entry's URL and returns the new token, so the caller can reset its state (key on the token).
 *
 * The token lives in the caller's component state only: never in Redux, the RTK cache,
 * storage or a log.
 */
export const useFragmentToken = (): string | null => {
  const [token, setToken] = useState(() => captured ?? readFragment())

  useLayoutEffect(() => {
    captured = null
    clearFragment()
    const onHashChange = () => {
      const next = readFragment()
      if (next !== null) setToken(next)
      clearFragment()
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return token
}
