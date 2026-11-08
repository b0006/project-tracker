import type { Dispatch, UnknownAction } from '@reduxjs/toolkit'
import { setAccessToken, type LoginResponse } from '@/shared/api'
import { setUser } from '../model/authSlice'

/**
 * The one session write after any sign-in answer: password, emailed code, email link or
 * registration (UI-SPEC U38, U39). The access token goes to memory only (tokenManager) and the
 * user to the auth slice; the caller has already dropped the mutation result with `req.reset()`.
 */
export const startSession = (dispatch: Dispatch<UnknownAction>, res: LoginResponse) => {
  setAccessToken(res.access_token)
  dispatch(setUser(res.user))
}
