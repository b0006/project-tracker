import { createSlice, type PayloadAction } from '@reduxjs/toolkit'
import type { User } from './types'

export interface AuthState {
  user: User | null
  isAuthenticated: boolean
  isInitializing: boolean
}

const initialState: AuthState = {
  user: null,
  isAuthenticated: false,
  isInitializing: true,
}

const slice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setUser(state, action: PayloadAction<User | null>) {
      state.user = action.payload
      state.isAuthenticated = !!action.payload
      state.isInitializing = false
    },
    clear(state) {
      state.user = null
      state.isAuthenticated = false
      state.isInitializing = false
    },
  },
  extraReducers: (builder) => {
    builder.addCase('auth/sessionExpired', (state) => {
      state.user = null
      state.isAuthenticated = false
      state.isInitializing = false
    })
  },
})

export const { setUser, clear } = slice.actions
export const authReducer = slice.reducer
