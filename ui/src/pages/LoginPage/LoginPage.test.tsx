import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, clear, sessionExpired, type LogoutReason } from '@/entities/User'
import { clearAccessToken, rtkApi } from '@/shared/api'
import { LoginPage } from './LoginPage'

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
  let answer: () => Response | Promise<Response> = () => json(500, {})
  let options: () => Response | Promise<Response> = () =>
    json(200, { email_login: false, registration: false, password_login: true })
  const loginCall = () => {
    const call = fetchMock.mock.calls.find(([input]) => urlOf(input).endsWith('/auth/login'))
    return call?.[0] as Request
  }

  beforeEach(() => {
    fetchMock.mockReset()
    answer = () => json(500, {})
    options = () => json(200, { email_login: false, registration: false, password_login: true })
    fetchMock.mockImplementation(async (input: unknown) =>
      urlOf(input).endsWith('/auth/options') ? options() : answer(),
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
      await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Rate limit exceeded/)).not.toBeInTheDocument()
    expect(await loginCall().json()).toEqual({ username: 'Andrey', password: 'whatever' })
  })

  it('a second Enter while the sign-in runs sends no second login', async () => {
    let release: (r: Response) => void = () => {}
    answer = () => new Promise<Response>((resolve) => (release = resolve))
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'pw' } })
    const loginCalls = () =>
      fetchMock.mock.calls.filter(([input]) => urlOf(input).endsWith('/auth/login')).length
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(loginCalls()).toBe(1))
    fireEvent.submit(screen.getByLabelText('Password').closest('form') as HTMLFormElement)
    await new Promise((r) => setTimeout(r, 30))
    expect(loginCalls()).toBe(1)
    release(json(401, { detail: 'raw', code: 'invalid_credentials' }))
    expect(await screen.findByText('Invalid username, email or password.')).toBeInTheDocument()
    expect(loginCalls()).toBe(1)
  })

  it('a wrong password shows the mapped credentials copy', async () => {
    answer = () => json(401, { detail: 'raw', code: 'invalid_credentials' })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'nope' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid username, email or password.')).toBeInTheDocument()
  })

  it('a too-long password 422 shows the credentials copy, not a new-password length rule', async () => {
    answer = () =>
      json(422, {
        detail: [
          { loc: ['body', 'password'], msg: 'too long', type: 'string_too_long', ctx: { max_length: 200 } },
        ],
      })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'andrey' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'x'.repeat(201) } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid username, email or password.')).toBeInTheDocument()
    expect(screen.queryByText('Use at most 200 characters.')).toBeNull()
    expect(screen.queryByText('Use at least 10 characters.')).toBeNull()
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
    expect(await screen.findByText('Invalid username, email or password.')).toBeInTheDocument()
    expect(JSON.stringify(store.getState())).not.toContain('WRONG-SECRET-PW')
  })

  it('the username input does not autocapitalize or autocorrect', () => {
    renderLogin()
    const input = screen.getByLabelText('Username or email')
    expect(input).toHaveAttribute('autocapitalize', 'none')
    expect(input).toHaveAttribute('autocorrect', 'off')
    expect(input).toHaveAttribute('spellcheck', 'false')
  })
  it('a deactivated account shows the warning, and a fetch failure the network line', async () => {
    answer = () => json(401, { detail: 'raw', code: 'account_deactivated' })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), { target: { value: 'ivan' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'right-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Your account is deactivated.')).toBeInTheDocument()
    expect(screen.getByText('Ask your team lead if you think this is a mistake.')).toBeInTheDocument()

    answer = () => {
      throw new TypeError('Failed to fetch')
    }
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(
      await screen.findByText("Couldn't reach the server. Check your connection and try again."),
    ).toBeInTheDocument()
  })

  it('an email is sent as typed, trimmed only', async () => {
    answer = () => json(401, { detail: 'raw', code: 'invalid_credentials' })
    renderLogin()
    fireEvent.change(screen.getByLabelText('Username or email'), {
      target: { value: '  Ivan.Petrov@Example.com ' },
    })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'pw' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await screen.findByText('Invalid username, email or password.')
    expect(await loginCall().json()).toEqual({ username: 'Ivan.Petrov@Example.com', password: 'pw' })
  })

  it('while the options load, the password step is there and the email option is not', async () => {
    let release: (r: Response) => void = () => {}
    options = () => new Promise<Response>((resolve) => (release = resolve))
    renderLogin()
    expect(screen.getByLabelText('Username or email')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Sign in by email link/ })).not.toBeInTheDocument()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([input]) => urlOf(input).endsWith('/auth/options'))).toBe(true),
    )
    expect(screen.queryByRole('button', { name: /Sign in by email link/ })).not.toBeInTheDocument()
    release(json(200, { email_login: true, registration: false, password_login: true }))
    expect(await screen.findByRole('button', { name: /Sign in by email link/ })).toBeInTheDocument()
  })

  it('failed options leave the email option out', async () => {
    options = () => json(500, { detail: 'boom' })
    renderLogin()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([input]) => urlOf(input).endsWith('/auth/options'))).toBe(true),
    )
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.queryByRole('button', { name: /Sign in by email link/ })).not.toBeInTheDocument()
  })

  it('with email sign-in off, Forgot password? points to the team lead and stays on the step', async () => {
    renderLogin()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([input]) => urlOf(input).endsWith('/auth/options'))).toBe(true),
    )
    expect(screen.queryByRole('button', { name: /Sign in by email link/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Forgot password?' }))
    expect(
      await screen.findByText('Ask your team lead for a one-time sign-in link.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toBeInTheDocument()
    expect(screen.queryByText('Reset your password')).not.toBeInTheDocument()
  })

  it('with email sign-in on, Forgot password? opens the reset variant of the email step', async () => {
    options = () => json(200, { email_login: true, registration: false, password_login: true })
    renderLogin()
    await screen.findByRole('button', { name: /Sign in by email link/ })
    fireEvent.change(screen.getByLabelText('Username or email'), {
      target: { value: 'ivan@example.com' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Forgot password?' }))
    expect(await screen.findByText('Reset your password')).toBeInTheDocument()
    expect(
      screen.getByText("We'll email you a sign-in link. Then set a new password in Settings."),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue('ivan@example.com')
    expect(screen.queryByText('Ask your team lead for a one-time sign-in link.')).not.toBeInTheDocument()
  })

  it('a session_revoked banner says Sign in', () => {
    const store = makeStore()
    store.dispatch(sessionExpired({ reason: 'session_revoked' }))
    renderLogin(store)
    expect(screen.getByText(/Sign in with your current password\./)).toBeInTheDocument()
  })

  it('an expired banner says Sign in, not Log in (U4)', () => {
    const store = makeStore()
    store.dispatch(sessionExpired({ reason: 'expired' }))
    renderLogin(store)
    expect(screen.getByText('Sign in again to continue.')).toBeInTheDocument()
    expect(screen.queryByText(/Log in/)).not.toBeInTheDocument()
  })
})
