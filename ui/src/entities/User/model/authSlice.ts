import { createAction, createSlice, type PayloadAction } from '@reduxjs/toolkit'
import { trackerApi, type LogoutReason } from '@/shared/api'
import type { User } from './types'

export interface AuthState {
  user: User | null
  isAuthenticated: boolean
  isInitializing: boolean
  // Why the last session ended, for the Login banner (UI-SPEC §6). Null after a manual logout
  // or a successful login. Lives here, never in the URL, so a link cannot fake a banner (D17).
  logoutReason: LogoutReason | null
}

// Dispatched by the base query (shared cannot import this slice) when a refresh fails after a
// 401. `reason` comes from the refresh response's code.
export const sessionExpired = createAction<{ reason?: LogoutReason } | undefined>('auth/sessionExpired')

const initialState: AuthState = {
  user: null,
  isAuthenticated: false,
  isInitializing: true,
  logoutReason: null,
}

const slice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setUser(state, action: PayloadAction<User | null>) {
      state.user = action.payload
      state.isAuthenticated = !!action.payload
      state.isInitializing = false
      if (action.payload) state.logoutReason = null
    },
    clear(state) {
      state.user = null
      state.isAuthenticated = false
      state.isInitializing = false
      state.logoutReason = null
    },
    // Dispatched by the base query on a 403 `password_change_required` (D-14): the server says
    // this session must set a password first, so the AuthGuard sends it to /change-password.
    passwordChangeRequired(state) {
      if (state.user) state.user.must_change_password = true
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(sessionExpired, (state, action) => {
        state.user = null
        state.isAuthenticated = false
        state.isInitializing = false
        state.logoutReason = action.payload?.reason ?? 'expired'
      })
      // A refetched /auth/me (the base query invalidates 'auth' on a `forbidden` 403) keeps the
      // signed-in user current, so a role change made by a lead shows up without a reload. Only
      // while signed in: a late response must not resurrect a session that was just cleared.
      .addMatcher(trackerApi.endpoints.me.matchFulfilled, (state, action) => {
        if (state.isAuthenticated) state.user = action.payload
      })
  },
})

export const { setUser, clear, passwordChangeRequired } = slice.actions
export const authReducer = slice.reducer
