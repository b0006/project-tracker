import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Spin } from 'antd'
import {
  selectIsAuthenticated,
  selectIsInitializing,
  selectUser,
  sessionExpired,
  setUser,
  useLazyMeQuery,
  useMeQuery,
} from '@/entities/User'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getAccessToken, refreshAccessToken } from '@/shared/api'
import { getRouteChangePassword, getRouteRoot, getRouteLogin } from '@/shared/const/router'

interface Props {
  children: ReactNode
}

interface LocationState {
  from?: { pathname?: string; search?: string }
}

/**
 * Guards routes. On mount it tries to establish a session:
 *   1) If there's an access token in memory, validate it via /auth/me.
 *   2) Otherwise, try a silent /auth/refresh (works if the refresh cookie is still valid).
 *   3) If neither works, bounce to /login.
 * Once signed in, a user who must change their password (D-14) is held on /change-password:
 * every other route redirects there, keeping the original location in `from`. The server
 * enforces the same rule; this only keeps the UI in step with it.
 */
export const AuthGuard = ({ children }: Props) => {
  const dispatch = useAppDispatch()
  const isAuthenticated = useSelector(selectIsAuthenticated)
  const isInitializing = useSelector(selectIsInitializing)
  const user = useSelector(selectUser)
  const location = useLocation()
  const [fetchMe] = useLazyMeQuery()

  useEffect(() => {
    let cancelled = false

    const boot = async () => {
      if (!getAccessToken()) {
        // Silent refresh via the cookie, through the base query's single-flight refresh. A
        // session killed by a lead reset or a deactivation keeps its reason for the Login
        // banner (UI-SPEC §6); a plain miss (first visit, expired cookie) shows no banner.
        const { token, reason } = await refreshAccessToken()
        if (!token) {
          if (!cancelled) dispatch(reason === 'expired' ? setUser(null) : sessionExpired({ reason }))
          return
        }
      }

      if (getAccessToken()) {
        const res = await fetchMe().unwrap().catch(() => null)
        if (!cancelled) dispatch(setUser(res ?? null))
      } else if (!cancelled) {
        dispatch(setUser(null))
      }
    }

    // Only boot once — if we're already initialized (post-login), skip.
    if (isInitializing) void boot()

    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Keep one `me` subscription alive for the whole signed-in session, however it began (boot,
  // login, forced change). Tag invalidation only refetches subscribed queries, so without this
  // the base query's `auth` invalidation on a 403 `forbidden` would refetch nothing, and a user
  // demoted mid-session would keep the lead nav until a reload (UI-SPEC §1). The slice picks up
  // the result through `me.matchFulfilled`. It also refetches on window focus and on reconnect
  // (the store's `setupListeners`), so a member the lead made a sub-lead, or a sub-lead whose flag
  // was removed, gets the right controls on coming back to the tab, without a reload or polling
  // (08 IN-06).
  useMeQuery(undefined, {
    skip: !isAuthenticated || isInitializing,
    refetchOnFocus: true,
    refetchOnReconnect: true,
  })

  if (isInitializing) {
    return (
      <div style={{ display: 'grid', placeItems: 'center', height: '100vh' }}>
        <Spin size="large" />
      </div>
    )
  }

  if (!isAuthenticated) {
    return <Navigate to={getRouteLogin()} state={{ from: location }} replace />
  }

  const onChangePasswordPage = location.pathname === getRouteChangePassword()
  if (user?.must_change_password && !onChangePasswordPage) {
    return <Navigate to={getRouteChangePassword()} state={{ from: location }} replace />
  }
  if (!user?.must_change_password && onChangePasswordPage) {
    // Same target as the page's own success navigation, so whichever runs first wins cleanly.
    const from = (location.state as LocationState | null)?.from
    const target = from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteRoot()
    return <Navigate to={target} replace />
  }

  return <>{children}</>
}
