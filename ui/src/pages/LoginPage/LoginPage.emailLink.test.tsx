import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
// The page owns the step state, so the email-link flow is driven through it and lives with the
// page (a feature test never imports a page).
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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const TOKEN = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'CODE-AT' })}.sig`
const USER = {
  id: 7,
  username: 'ivan',
  name: 'Ivan',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
}

const renderAt = (store = makeStore()) => {
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/login']}>
        <App>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<div>HOME PAGE</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { store, view }
}

type Handler = (req: Request) => Response | Promise<Response>

describe('Sign in by email link and code', () => {
  const fetchMock = vi.fn()
  let handlers: Record<string, Handler>
  const bodies: Record<string, unknown[]> = {}

  beforeEach(() => {
    fetchMock.mockReset()
    for (const k of Object.keys(bodies)) delete bodies[k]
    handlers = {
      '/auth/options': () => json(200, { email_login: true, registration: false, password_login: true }),
      '/auth/email-link': () => json(202, { message: 'If an account uses this address, we sent a link.' }),
      '/auth/email-link/code': () => json(200, { access_token: TOKEN, expires_in: 3600, user: USER }),
    }
    fetchMock.mockImplementation(async (req: Request) => {
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'POST') {
        ;(bodies[path] ??= []).push(await req.clone().json())
      }
      const handler = handlers[path]
      return handler ? handler(req) : json(404, { code: 'not_found' })
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.useRealTimers()
    clearAccessToken()
    localStorage.clear()
    sessionStorage.clear()
    vi.unstubAllGlobals()
  })

  const toCodeStep = async (email = 'ivan@example.com') => {
    fireEvent.click(await screen.findByRole('button', { name: /Sign in by email link/ }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: email } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))
    await screen.findByText('Check your email')
  }
  const digit = (n: number) => screen.getByLabelText(`Digit ${n} of 6`) as HTMLInputElement
  const digits = () => [1, 2, 3, 4, 5, 6].map((n) => digit(n).value).join('')

  it('a person types their email, then the 6-digit code, and lands on / signed in', async () => {
    const { store } = renderAt()
    fireEvent.click(await screen.findByRole('button', { name: /Sign in by email link/ }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: ' ivan@example.com ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))

    expect(await screen.findByText('Check your email')).toBeInTheDocument()
    expect(bodies['/auth/email-link']).toEqual([{ email: 'ivan@example.com' }])

    fireEvent.input(screen.getByLabelText('Digit 1 of 6'), { target: { value: '123456' } })

    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    expect(bodies['/auth/email-link/code']).toEqual([{ email: 'ivan@example.com', code: '123456' }])
    expect(store.getState().auth.user).toMatchObject({ id: 7, username: 'ivan' })
    expect(getAccessToken()).toBe(TOKEN)
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(TOKEN))
  })
  it('the code step says the same hedged line after any 202, whatever the body', async () => {
    const texts: string[] = []
    for (const message of ['Sent.', 'No such account, but we will not tell you.']) {
      handlers['/auth/email-link'] = () => json(202, { message, exists: message.length })
      const { view } = renderAt()
      await toCodeStep('a.very.long.local.part.of.sixty.four.characters.exactly.abcdefghi@example.com')
      expect(
        screen.getByText(
          (_, el) =>
            el?.tagName === 'DIV' &&
            el.textContent ===
              'If an account uses a.very.long.local.part.of.sixty.four.characters.exactly.abcdefghi@example.com, we sent it a sign-in link and a 6-digit code. Both work for 15 minutes.',
        ),
      ).toBeInTheDocument()
      expect(screen.queryByText(message)).not.toBeInTheDocument()
      texts.push(view.container.textContent ?? '')
      view.unmount()
    }
    expect(texts[0]).toBe(texts[1])
  })

  it('a wrong code shows the invalid_link Alert, clears the boxes and refocuses the first', async () => {
    handlers['/auth/email-link/code'] = () => json(400, { detail: 'raw', code: 'invalid_link' })
    renderAt()
    await toCodeStep()
    fireEvent.input(digit(1), { target: { value: '123456' } })
    expect(
      await screen.findByText(
        'This code is invalid or has expired. Open the link in the newest email, or ask for a new one.',
      ),
    ).toBeInTheDocument()
    // R2-WR-01: the code step points at the emailed link (which still works once the day's
    // wrong-code budget is spent); "Ask for a new one" alone would loop.
    expect(
      screen.queryByText('This sign-in link or code is invalid or has expired. Ask for a new one.'),
    ).not.toBeInTheDocument()
    await waitFor(() => expect(digits()).toBe(''))
    expect(digit(1)).toHaveClass('ant-input-status-error')
    expect(document.activeElement).toBe(digit(1))
    // The name may still carry AntD's leaving "loading" icon (jsdom never ends the motion).
    expect(screen.getByRole('button', { name: /Sign in with code/ })).toBeDisabled()
    // A fifth wrong code (the server then refuses this link's code; the emailed token still
    // works) ends the same way.
    fireEvent.input(digit(1), { target: { value: '654321' } })
    await waitFor(() => expect(bodies['/auth/email-link/code']).toHaveLength(2))
    await waitFor(() => expect(digits()).toBe(''))
    expect(screen.getAllByRole('alert')).toHaveLength(1)
  })

  it('pasting 123456 into the first box sends exactly one code request', async () => {
    handlers['/auth/email-link/code'] = () => json(400, { detail: 'raw', code: 'invalid_link' })
    renderAt()
    await toCodeStep()
    fireEvent.input(digit(1), { target: { value: '123456' } })
    await screen.findByText(
      'This code is invalid or has expired. Open the link in the newest email, or ask for a new one.',
    )
    await new Promise((r) => setTimeout(r, 20))
    expect(bodies['/auth/email-link/code']).toEqual([{ email: 'ivan@example.com', code: '123456' }])
  })

  it('Sign in with code waits for six digits and submits the same value', async () => {
    handlers['/auth/email-link/code'] = () => json(429, { detail: 'Rate limit exceeded' })
    renderAt()
    await toCodeStep()
    const button = screen.getByRole('button', { name: 'Sign in with code' })
    fireEvent.input(digit(1), { target: { value: '12345' } })
    expect(button).toBeDisabled()
    fireEvent.input(digit(6), { target: { value: '6' } })
    expect(
      await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
    ).toBeInTheDocument()
    // A rate limit keeps the typed code, so the button can send it again.
    expect(digits()).toBe('123456')
    await waitFor(() => expect(button).toBeEnabled())
    fireEvent.click(button)
    await waitFor(() => expect(bodies['/auth/email-link/code']).toHaveLength(2))
    expect(bodies['/auth/email-link/code']).toEqual([
      { email: 'ivan@example.com', code: '123456' },
      { email: 'ivan@example.com', code: '123456' },
    ])
  })

  it('Send another link waits 60 s, then re-posts the same email and says to use the newest', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    renderAt()
    await toCodeStep()
    const resend = screen.getByRole('button', { name: 'Send another link' })
    expect(resend).toBeDisabled()
    expect(resend).toHaveTextContent('Send another link in 60 s')

    act(() => vi.advanceTimersByTime(15_000))
    expect(resend).toHaveTextContent('Send another link in 45 s')
    expect(resend).toHaveAccessibleName('Send another link')

    act(() => vi.advanceTimersByTime(45_000))
    await waitFor(() => expect(resend).toBeEnabled())
    expect(resend).toHaveTextContent(/^Send another link$/)

    fireEvent.click(resend)
    expect(
      await screen.findByText(
        /^Sent again at \d{2}:\d{2}\. A new email replaces the earlier link and code, so use the newest one\.$/,
      ),
    ).toBeInTheDocument()
    expect(bodies['/auth/email-link']).toEqual([
      { email: 'ivan@example.com' },
      { email: 'ivan@example.com' },
    ])
    expect(screen.getByRole('button', { name: 'Send another link' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Send another link' })).toHaveTextContent(
      'Send another link in 60 s',
    )
  })

  it('Use a different email goes back with the email filled in; Back to password focuses the identifier', async () => {
    renderAt()
    await toCodeStep('petr@example.com')
    fireEvent.click(screen.getByRole('button', { name: 'Use a different email' }))
    expect(await screen.findByLabelText('Email')).toHaveValue('petr@example.com')
    expect(screen.getByText('Sign in by email link')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Back to password/ }))
    const identifier = await screen.findByLabelText('Username or email')
    expect(document.activeElement).toBe(identifier)
  })

  it('Back to password while the link is being sent stays on the password step when the answer lands', async () => {
    let release: (r: Response) => void = () => {}
    handlers['/auth/email-link'] = () => new Promise<Response>((resolve) => (release = resolve))
    renderAt()
    fireEvent.click(await screen.findByRole('button', { name: /Sign in by email link/ }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))
    await waitFor(() => expect(bodies['/auth/email-link']).toHaveLength(1))

    fireEvent.click(screen.getByRole('button', { name: /Back to password/ }))
    await screen.findByLabelText('Username or email')
    await act(async () => {
      release(json(202, { message: 'sent' }))
      await new Promise((r) => setTimeout(r, 20))
    })
    expect(screen.queryByText('Check your email')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Username or email')).toBeInTheDocument()
  })

  it('a rate-limited send stays on the email step with the Alert', async () => {
    handlers['/auth/email-link'] = () => json(429, { detail: 'Rate limit exceeded' })
    renderAt()
    fireEvent.click(await screen.findByRole('button', { name: /Sign in by email link/ }))
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    fireEvent.click(screen.getByRole('button', { name: 'Email me a link' }))
    expect(
      await screen.findByText('Too many attempts. Wait a few minutes and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Check your email')).not.toBeInTheDocument()
  })

  it('after a code sign-in no token or code is in storage, and no mutation result is in the cache', async () => {
    const { store } = renderAt()
    await toCodeStep()
    fireEvent.input(digit(1), { target: { value: '123456' } })
    await screen.findByText('HOME PAGE')
    const dump = JSON.stringify({
      state: store.getState(),
      local: { ...localStorage },
      session: { ...sessionStorage },
    })
    expect(dump).not.toContain(TOKEN)
    expect(dump).not.toContain('123456')
    expect(store.getState().api.mutations).toEqual({})
  })
})
