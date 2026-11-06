import { useEffect, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Spin } from 'antd'
import {
  selectIsAuthenticated,
  selectIsInitializing,
  setUser,
  useLazyMeQuery,
} from '@/entities/User'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getAccessToken, setAccessToken } from '@/shared/api'
import { api } from '@/shared/api'
import { getRouteLogin } from '@/shared/const/router'

interface Props {
  children: ReactNode
}

/**
 * Guards routes. On mount it tries to establish a session:
 *   1) If there's an access token in memory, validate it via /auth/me.
 *   2) Otherwise, try a silent /auth/refresh (works if the refresh cookie is still valid).
 *   3) If neither works, bounce to /login.
 */
export const AuthGuard = ({ children }: Props) => {
  const dispatch = useAppDispatch()
  const isAuthenticated = useSelector(selectIsAuthenticated)
  const isInitializing = useSelector(selectIsInitializing)
  const location = useLocation()
  const [fetchMe] = useLazyMeQuery()

  useEffect(() => {
    let cancelled = false

    const boot = async () => {
      if (!getAccessToken()) {
        // Try silent refresh via the cookie
        try {
          const r = await fetch(api('/auth/refresh'), {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
          })
          if (r.ok) {
            const data = await r.json()
            if (data.access_token) setAccessToken(data.access_token)
          }
        } catch {
          // noop — will fall through to /login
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

  return <>{children}</>
}
