import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChangePasswordPage } from '@/pages/ChangePasswordPage'
import { authReducer, passwordChangeRequired, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi } from '@/shared/api'
import { getRouteChangePassword } from '@/shared/const/router'
import { AuthGuard } from './AuthGuard'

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
              path="/dashboard"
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
    fetchMock.mockImplementation(async () =>
      new Response(
        JSON.stringify({ access_token: fakeJwt(), expires_in: 3600, user: user() }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    )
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
