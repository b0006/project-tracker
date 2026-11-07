import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { clear, useLogoutMutation } from '@/entities/User'
import { clearAccessToken, getRefreshPromise, rtkApi } from '@/shared/api'
import { getRouteLogin } from '@/shared/const/router'
import { useAppDispatch } from '@/shared/lib/hooks'

/**
 * Manual logout, shared by the Header menu and the forced "Set your password" page. A manual
 * logout shows no banner on Login (`clear`, not `sessionExpired`). It also drops the whole RTK
 * Query cache, the same as the session-expired path, so the next person to log in on this tab
 * is never served the previous user's tokens, notifications or lists.
 */
export const useLogout = () => {
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [logout] = useLogoutMutation()

  return useCallback(async () => {
    // WR-33: let a refresh that is already on the wire settle first. It rotates the refresh
    // cookie, and the logout must present (and so revoke) the newest one, not the spent one.
    await getRefreshPromise()?.catch(() => undefined)
    // Drop the access token, so nothing (such as the `me` refetch that the logout mutation's
    // `auth` invalidation triggers) runs as this user after they clicked Log out. This also
    // bumps the session epoch, so a refresh landing later cannot re-arm the token.
    clearAccessToken()
    try {
      // Clears the refresh cookie; public, needs no access token. Best effort.
      await logout().unwrap()
    } catch {
      // noop
    }
    clearAccessToken()
    dispatch(clear())
    dispatch(rtkApi.util.resetApiState())
    navigate(getRouteLogin(), { replace: true })
  }, [dispatch, logout, navigate])
}
