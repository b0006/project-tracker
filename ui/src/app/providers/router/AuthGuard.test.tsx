import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChangePasswordPage } from '@/pages/ChangePasswordPage'
import {
  authReducer,
  passwordChangeRequired,
  selectCanAssignOthers,
  selectIsLead,
  setUser,
  type User,
} from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { getRouteChangePassword } from '@/shared/const/router'
import { AuthGuard } from './AuthGuard'
import { RequireLead } from './RequireLead'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

const user = (over: Partial<User> = {}): User =>
  ({
    id: 5,
    username: 'masha.ivanova',
    name: 'Masha',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    ...over,
  }) as User

const makeStore = (u: User) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(u))
  return store
}

// The real route shape: the forced page inside AuthGuard, the rest behind a second guard.
const renderAt = (path: string, store: ReturnType<typeof makeStore>) =>
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route
              path={getRouteChangePassword()}
              element={
                <AuthGuard>
                  <ChangePasswordPage />
                </AuthGuard>
              }
            />
            <Route
              path="/board"
              element={
                <AuthGuard>
                  <div>Board page</div>
                </AuthGuard>
              }
            />
            <Route
              path="/"
              element={
                <AuthGuard>
                  <div>Dashboard page</div>
                </AuthGuard>
              }
            />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const fakeJwt = () => `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.s`

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const urlOf = (call: unknown[]) => {
  const input = call[0]
  return input instanceof Request ? input.url : String(input)
}

// A probe endpoint on a non-auth path, standing in for any lead-only request.
const probeApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    probe: build.query<unknown, void>({ query: () => '/tickets' }),
  }),
})

describe('AuthGuard forced password change', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('holds a must_change_password user on /change-password, then returns them to where they were', async () => {
    // The session-long `me` subscription reads /auth/me; change-password answers with a token.
    let changed = false
    fetchMock.mockImplementation(async (...call: unknown[]) => {
      if (urlOf(call).endsWith('/auth/me')) return json(200, user({ must_change_password: !changed }))
      changed = true
      return json(200, { access_token: fakeJwt(), expires_in: 3600, user: user() })
    })
    renderAt('/board', makeStore(user({ must_change_password: true })))

    expect(await screen.findByText('Set your password')).toBeInTheDocument()
    expect(screen.queryByText('Board page')).not.toBeInTheDocument()
    expect(screen.getByText('Logged in as @masha.ivanova')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Temporary password'), { target: { value: 'TEMP-pass-1234' } })
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'my-own-password' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'my-own-password' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Set password' }))

    expect(await screen.findByText('Board page')).toBeInTheDocument()
    expect(screen.queryByText('Dashboard page')).not.toBeInTheDocument()
  })

  it('a password_change_required mid-session sends the user to the forced page', async () => {
    const store = makeStore(user())
    renderAt('/board', store)
    expect(screen.getByText('Board page')).toBeInTheDocument()
    act(() => {
      store.dispatch(passwordChangeRequired())
    })
    expect(await screen.findByText('Set your password')).toBeInTheDocument()
  })

  it('a user without the flag who opens /change-password goes to the dashboard', async () => {
    renderAt('/change-password', makeStore(user()))
    expect(await screen.findByText('Dashboard page')).toBeInTheDocument()
  })
})

describe('AuthGuard keeps me current for the whole session (CR-UI-02)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('a lead signed in through Login (no boot) and demoted mid-session loses the lead UI after a 403 forbidden', async () => {
    let role: 'lead' | 'member' = 'lead'
    fetchMock.mockImplementation(async (...call: unknown[]) => {
      const url = urlOf(call)
      if (url.endsWith('/auth/me')) return json(200, user({ role }))
      if (url.endsWith('/tickets')) return json(403, { detail: 'Only a lead can do that.', code: 'forbidden' })
      return json(404, { detail: 'unexpected', code: 'not_found' })
    })
    setAccessToken(fakeJwt())
    // Exactly what LoginForm does: setUser, so isInitializing is false and AuthGuard never boots.
    const store = makeStore(user({ role: 'lead' }))
    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/users']}>
          <App>
            <Routes>
              <Route
                path="/users"
                element={
                  <AuthGuard>
                    <RequireLead>
                      <div>Users page</div>
                    </RequireLead>
                  </AuthGuard>
                }
              />
            </Routes>
          </App>
        </MemoryRouter>
      </Provider>,
    )
    expect(screen.getByText('Users page')).toBeInTheDocument()
    const meCalls = () => fetchMock.mock.calls.filter((c) => urlOf(c).endsWith('/auth/me')).length
    await waitFor(() => expect(meCalls()).toBe(1))

    // Another lead demotes this user; the next lead-only request answers 403 `forbidden`.
    role = 'member'
    await act(async () => {
      await store.dispatch(probeApi.endpoints.probe.initiate())
    })

    await waitFor(() => expect(meCalls()).toBe(2))
    await waitFor(() => expect(selectIsLead(store.getState())).toBe(false))
    expect(await screen.findByText('Leads only')).toBeInTheDocument()
    expect(screen.queryByText('Users page')).not.toBeInTheDocument()
  })
})

describe('AuthGuard refetches me on focus and reconnect (08 IN-06)', () => {
  const fetchMock = vi.fn()
  let unsubscribe: (() => void) | undefined

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    unsubscribe?.()
    unsubscribe = undefined
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('a member made a sub-lead while the tab was away gets the sub-lead controls back on focus, with no polling', async () => {
    let canAssign = false
    fetchMock.mockImplementation(async (...call: unknown[]) => {
      if (urlOf(call).endsWith('/auth/me')) return json(200, user({ can_assign: canAssign }))
      return json(404, { detail: 'unexpected', code: 'not_found' })
    })
    setAccessToken(fakeJwt())
    const store = makeStore(user())
    // The app's store sets up the focus and reconnect listeners the same way.
    unsubscribe = setupListeners(store.dispatch)
    renderAt('/board', store)
    const meCalls = () => fetchMock.mock.calls.filter((c) => urlOf(c).endsWith('/auth/me')).length
    await waitFor(() => expect(meCalls()).toBe(1))
    expect(selectCanAssignOthers(store.getState())).toBe(false)

    // The lead turns the flag on; nothing refused this member, so only a focus can tell them.
    canAssign = true
    act(() => {
      window.dispatchEvent(new Event('focus'))
    })
    await waitFor(() => expect(meCalls()).toBe(2))
    await waitFor(() => expect(selectCanAssignOthers(store.getState())).toBe(true))

    // And back off after a dropped connection comes back.
    canAssign = false
    act(() => {
      window.dispatchEvent(new Event('online'))
    })
    await waitFor(() => expect(meCalls()).toBe(3))
    await waitFor(() => expect(selectCanAssignOthers(store.getState())).toBe(false))
  })
})

describe('AuthGuard boot keeps the logout reason (WR-UI-02)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const bootAt = () => {
    // No setUser: a hard reload, so AuthGuard boots through /auth/refresh.
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter initialEntries={['/board']}>
          <Routes>
            <Route
              path="/board"
              element={
                <AuthGuard>
                  <div>Board page</div>
                </AuthGuard>
              }
            />
            <Route path="/login" element={<div>Login page</div>} />
          </Routes>
        </MemoryRouter>
      </Provider>,
    )
    return store
  }

  it.each([
    ['session_revoked', 'session_revoked'],
    ['account_deactivated', 'account_deactivated'],
    ['invalid_token', null],
  ])('a refresh refused with %s on reload lands on Login with reason %s', async (code, reason) => {
    fetchMock.mockResolvedValue(json(401, { detail: 'raw', code }))
    const store = bootAt()
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    expect(store.getState().auth.logoutReason).toBe(reason)
    expect(store.getState().auth.isInitializing).toBe(false)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('a valid refresh cookie boots into the session through /auth/me', async () => {
    fetchMock.mockImplementation(async (...call: unknown[]) =>
      urlOf(call).endsWith('/auth/refresh')
        ? json(200, { access_token: fakeJwt(), expires_in: 3600 })
        : json(200, user()),
    )
    const store = bootAt()
    expect(await screen.findByText('Board page')).toBeInTheDocument()
    expect(store.getState().auth.user?.username).toBe('masha.ivanova')
  })
})
