import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, clear, sessionExpired, type LogoutReason } from '@/entities/User'
import { clearAccessToken, rtkApi } from '@/shared/api'
import { LoginPage } from './LoginPage'

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

const renderLogin = (store = makeStore()) => {
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <LoginPage />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const TITLES = ["You've been logged out.", 'Your account is deactivated.', 'Your session expired.']

describe('LoginPage', () => {
  const fetchMock = vi.fn()

  // `GET /auth/options` loads on mount; every other call gets `answer`, built fresh per call.
  let answer: () => Response = () => json(500, {})
  const loginCall = () => {
    const call = fetchMock.mock.calls.find(([input]) => urlOf(input).endsWith('/auth/login'))
    return call?.[0] as Request
  }

  beforeEach(() => {
    fetchMock.mockReset()
    answer = () => json(500, {})
    fetchMock.mockImplementation(async (input: unknown) =>
      urlOf(input).endsWith('/auth/options')
        ? json(200, { email_login: false, registration: false, password_login: true })
        : answer(),
    )
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it.each<[LogoutReason, string]>([
    ['session_revoked', "You've been logged out."],
    ['account_deactivated', 'Your account is deactivated.'],
    ['expired', 'Your session expired.'],
  ])('a %s logout shows its banner', (reason, title) => {
    const store = makeStore()
    store.dispatch(sessionExpired({ reason }))
    renderLogin(store)
    expect(screen.getByText(title)).toBeInTheDocument()
    for (const other of TITLES.filter((t) => t !== title)) {
      expect(screen.queryByText(other)).not.toBeInTheDocument()
    }
  })

  it('a session end without a reason reads as expired', () => {
    const store = makeStore()
    store.dispatch({ type: 'auth/sessionExpired' })
    renderLogin(store)
    expect(screen.getByText('Your session expired.')).toBeInTheDocument()
  })

  it('a manual logout (or a first visit) shows no banner', () => {
    const store = makeStore()
    store.dispatch(sessionExpired({ reason: 'session_revoked' }))
    store.dispatch(clear())
    renderLogin(store)
    for (const t of TITLES) expect(screen.queryByText(t)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('a 429 from login shows the rate-limit copy, and the username is sent trimmed', async () => {
    answer = () => json(429, { detail: 'Rate limit exceeded: 5 per 1 minute' })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: '  Andrey ' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'whatever' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(
      await screen.findByText('Too many login attempts. Wait a minute and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Rate limit exceeded/)).not.toBeInTheDocument()
    expect(await loginCall().json()).toEqual({ username: 'Andrey', password: 'whatever' })
  })

  it('a wrong password shows the mapped credentials copy', async () => {
    answer = () => json(401, { detail: 'raw', code: 'invalid_credentials' })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'nope' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid username or password.')).toBeInTheDocument()
  })

  it('neither the password nor the access token stays in the store after a login (WR-UI-05)', async () => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    const token = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'AT-MARKER' })}.sig`
    answer = () =>
      json(200, {
        access_token: token,
        expires_in: 3600,
        user: { id: 1, username: 'andrey', name: 'Andrey', role: 'member', is_active: true, must_change_password: false, avatar_color: null },
      })
    const store = renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'LOGIN-SECRET-PW' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(store.getState().auth.isAuthenticated).toBe(true))
    const dump = JSON.stringify(store.getState())
    expect(dump).not.toContain('LOGIN-SECRET-PW')
    expect(dump).not.toContain(token)
    clearAccessToken()
  })

  it('a refused login leaves no password in the store (WR-UI-05)', async () => {
    answer = () => json(401, { detail: 'raw', code: 'invalid_credentials' })
    const store = renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'WRONG-SECRET-PW' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid username or password.')).toBeInTheDocument()
    expect(JSON.stringify(store.getState())).not.toContain('WRONG-SECRET-PW')
  })

  it('the username input does not autocapitalize or autocorrect', () => {
    renderLogin()
    const input = screen.getByLabelText('Username or email')
    expect(input).toHaveAttribute('autocapitalize', 'none')
    expect(input).toHaveAttribute('autocorrect', 'off')
    expect(input).toHaveAttribute('spellcheck', 'false')
  })
})
