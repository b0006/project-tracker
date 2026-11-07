import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { useLogout } from './useLogout'

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

// Stands in for any cached per-user query (tokens, notifications, `assignee=me` lists).
const probeApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    probe: build.query<unknown, void>({ query: () => '/api-tokens' }),
  }),
})

const LogoutButton = () => {
  const logout = useLogout()
  return <button onClick={() => void logout()}>Log out</button>
}

describe('useLogout (WR-UI-01)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('clears the token, the auth slice and the whole RTK cache, then goes to Login', async () => {
    fetchMock.mockImplementation(async () => json(200, [{ id: 1, name: 'previous user token' }]))
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    store.dispatch(setUser({ id: 1, username: 'lena', name: 'Lena', role: 'lead' } as User))
    await store.dispatch(probeApi.endpoints.probe.initiate())
    expect(JSON.stringify(store.getState().api.queries)).toContain('previous user token')

    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/settings']}>
          <Routes>
            <Route path="/settings" element={<LogoutButton />} />
            <Route path="/login" element={<div>Login page</div>} />
          </Routes>
        </MemoryRouter>
      </Provider>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Log out' }))

    expect(await screen.findByText('Login page')).toBeInTheDocument()
    await waitFor(() => expect(store.getState().api.queries).toEqual({}))
    expect(store.getState().api.mutations).toEqual({})
    expect(store.getState().auth).toMatchObject({ user: null, isAuthenticated: false, logoutReason: null })
    expect(getAccessToken()).toBeNull()
    expect(fetchMock.mock.calls.some(([req]) => String((req as Request).url).endsWith('/auth/logout'))).toBe(true)
  })
})
