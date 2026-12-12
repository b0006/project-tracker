import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi } from '@/shared/api'
import { RegisterForm } from './RegisterForm'

// The zone list (GET /meta/timezones): a fixture, never the host's ICU list (Pitfall 10).
const ZONE_FIXTURE = {
  team_timezone: 'Europe/Moscow',
  zones: ['America/New_York', 'Asia/Kolkata', 'Asia/Yekaterinburg', 'Europe/Berlin', 'Europe/Moscow', 'UTC'].map(
    (name) => ({ name, utc_offset_minutes: 0 }),
  ),
}
let zoneList: { data?: typeof ZONE_FIXTURE; isLoading: boolean; isError: boolean } = {
  data: ZONE_FIXTURE,
  isLoading: false,
  isError: false,
}
vi.mock('@/shared/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/shared/api')>()),
  useListTimezonesQuery: () => zoneList,
}))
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
// This browser's Intl list (no UTC, as Node and Chrome) and its own zone, both explicit.
const INTL_ZONES = ZONE_FIXTURE.zones.map((z) => z.name).filter((n) => n !== 'UTC')
const realResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
const mockBrowser = (timeZone: string) => {
  vi.spyOn(Intl, 'supportedValuesOf').mockReturnValue(INTL_ZONES)
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
    this: Intl.DateTimeFormat,
  ) {
    return { ...realResolvedOptions.call(this), timeZone }
  })
}

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
const ACCESS = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, m: 'REG-AT' })}.sig`
const PASSWORD = 'correct horse battery'
const NEW_USER = {
  id: 12,
  username: 'ivan',
  name: 'Ivan Petrov',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
  email: 'ivan@example.com',
  email_verified_at: null,
  telegram_handle: 'ivan_petrov',
  github_login: 'ivan-dev',
}

const NOT_MEMBER =
  'This GitHub account is not in the ulbi-project-group-12 organization. Ask your team lead to add you, then try again.'
const TAKEN =
  'This GitHub account already has a tracker account. Sign in instead, or ask your team lead.'
const UNAVAILABLE =
  'Registration is temporarily unavailable. Try again later or ask your team lead.'
const RATE_LIMITED = 'Too many attempts. Wait a few minutes and try again.'

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

const onRegistered = vi.fn()

const renderForm = (store = makeStore()) => {
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/group12']}>
        <App>
          <Routes>
            <Route path="/group12" element={<RegisterForm onRegistered={onRegistered} />} />
            <Route path="/login" element={<div>LOGIN PAGE</div>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

let registerReply: () => Response
const fetchMock = vi.fn()
const bodies: unknown[] = []

beforeEach(() => {
  fetchMock.mockReset()
  onRegistered.mockReset()
  bodies.length = 0
  registerReply = () => json(201, { access_token: ACCESS, expires_in: 3600, user: NEW_USER })
  fetchMock.mockImplementation(async (req: Request) => {
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (path !== '/auth/register') return json(404, { code: 'not_found' })
    bodies.push(await req.clone().json())
    return registerReply()
  })
  vi.stubGlobal('fetch', fetchMock)
  localStorage.clear()
  sessionStorage.clear()
  zoneList = { data: ZONE_FIXTURE, isLoading: false, isError: false }
  mockBrowser('Europe/Moscow')
})

afterEach(() => {
  clearAccessToken()
  localStorage.clear()
  sessionStorage.clear()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const field = (label: string) => screen.getByLabelText(label)
const type = (label: string, value: string) => fireEvent.change(field(label), { target: { value } })
const submit = () => fireEvent.click(screen.getByRole('button', { name: 'Create account' }))

const fillValid = () => {
  type('GitHub username', '@ivan-dev')
  type('Username', 'ivan')
  type('Your name', 'Ivan Petrov')
  type('Email', 'ivan@example.com')
  type('Password', PASSWORD)
  type('Confirm password', PASSWORD)
  type('Telegram', '@ivan_petrov')
}

/** The Form.Item around a field, where its help line renders. */
const itemOf = (label: string) => field(label).closest('.ant-form-item') as HTMLElement

const refuseWith = (status: number, code?: string) => {
  registerReply = () => json(status, code ? { detail: 'refused', code } : { detail: 'boom' })
}

describe('RegisterForm: server refusals (D-29, U15, U19)', () => {
  it('not_org_member shows the D-29 line under GitHub username and focuses that field', async () => {
    refuseWith(403, 'not_org_member')
    renderForm()
    fillValid()
    submit()
    expect(await within(itemOf('GitHub username')).findByText(NOT_MEMBER)).toBeInTheDocument()
    expect(field('GitHub username')).toHaveFocus()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(onRegistered).not.toHaveBeenCalled()
  })

  it('github_account_taken shows the D-29 line with a Sign in link that typing in the field clears', async () => {
    refuseWith(409, 'github_account_taken')
    renderForm()
    fillValid()
    submit()
    const item = itemOf('GitHub username')
    expect(await within(item).findByText(TAKEN, { exact: false })).toBeInTheDocument()
    const link = within(item).getByRole('link', { name: 'Sign in' })
    expect(link).toHaveAttribute('href', '/login')
    expect(item.querySelector('.ant-form-item-has-error, .ant-form-item-explain-error')).not.toBeNull()
    expect(field('GitHub username')).toHaveFocus()

    type('GitHub username', 'ivan-dev2')
    await waitFor(() => expect(within(item).queryByText(TAKEN, { exact: false })).toBeNull())
    expect(within(item).queryByRole('link', { name: 'Sign in' })).toBeNull()
  })

  it('the Sign in link under the GitHub field opens /login', async () => {
    refuseWith(409, 'github_account_taken')
    renderForm()
    fillValid()
    submit()
    fireEvent.click(await within(itemOf('GitHub username')).findByRole('link', { name: 'Sign in' }))
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
  })

  it('registration_unavailable (503) is a form-level Alert at the top, focused, with every value kept', async () => {
    refuseWith(503, 'registration_unavailable')
    renderForm()
    fillValid()
    submit()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(UNAVAILABLE)
    expect(alert.closest('[tabindex="-1"]')).toHaveFocus()
    // At the top: before the first field.
    expect(
      alert.compareDocumentPosition(field('GitHub username')) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(field('GitHub username')).toHaveValue('@ivan-dev')
    expect(field('Username')).toHaveValue('ivan')
    expect(field('Your name')).toHaveValue('Ivan Petrov')
    expect(field('Email')).toHaveValue('ivan@example.com')
    expect(field('Password')).toHaveValue(PASSWORD)
    expect(field('Confirm password')).toHaveValue(PASSWORD)
    expect(field('Telegram')).toHaveValue('@ivan_petrov')

    // A retry sends the same values again and clears the Alert on success.
    registerReply = () => json(201, { access_token: ACCESS, expires_in: 3600, user: NEW_USER })
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(bodies).toHaveLength(2)
    expect(bodies[1]).toEqual(bodies[0])
  })

  it('a rate-limited submit shows the rate_limited line as the form-level Alert', async () => {
    registerReply = () => json(429, { detail: 'slow down', code: 'rate_limited' })
    renderForm()
    fillValid()
    submit()
    expect(await screen.findByRole('alert')).toHaveTextContent(RATE_LIMITED)
  })

  it('an unknown server error shows errorMessage(code) in the form-level Alert', async () => {
    refuseWith(500)
    renderForm()
    fillValid()
    submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong. Try again.')
  })

  const FIELD_CASES: [code: string, label: string, copy: string][] = [
    ['username_taken', 'Username', 'Username already taken, regardless of letter case. Choose a different one.'],
    ['username_invalid', 'Username', 'Use 2–32 letters, numbers, dots, dashes or underscores.'],
    ['email_taken', 'Email', 'Another account already uses this email.'],
    ['email_invalid', 'Email', 'Enter a valid email address, like ivan@example.com.'],
    ['telegram_taken', 'Telegram', 'Another account already uses this Telegram username.'],
    ['telegram_invalid', 'Telegram', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ['github_login_invalid', 'GitHub username', 'GitHub handles use letters, numbers and single dashes, up to 39 characters.'],
    ['password_too_short', 'Password', 'Use at least 10 characters.'],
    ['password_too_long', 'Password', 'Use at most 200 characters.'],
    ['password_matches_username', 'Password', "Your password can't be the same as your username."],
  ]

  for (const [code, label, copy] of FIELD_CASES) {
    it(`${code} lands under ${label}, focused, and a fix clears it`, async () => {
      refuseWith(code.endsWith('_taken') ? 409 : 400, code)
      renderForm()
      fillValid()
      submit()
      expect(await within(itemOf(label)).findByText(copy)).toBeInTheDocument()
      expect(field(label)).toHaveFocus()
      expect(screen.queryByRole('alert')).toBeNull()
      // Any change after the first submit revalidates, which clears the server's line.
      const value = (field(label) as HTMLInputElement).value
      type(label, `${value}x`)
      await waitFor(() => expect(within(itemOf(label)).queryByText(copy)).toBeNull())
    })
  }

  it('a 422 on a body field maps to that field (the generated FastAPI detail)', async () => {
    registerReply = () =>
      json(422, { detail: [{ loc: ['body', 'telegram_handle'], msg: 'too long', type: 'x' }] })
    renderForm()
    fillValid()
    submit()
    expect(
      await within(itemOf('Telegram')).findByText(
        'Telegram usernames use 5–32 letters, numbers or underscores.',
      ),
    ).toBeInTheDocument()
  })

  it('a too-long password 422 says at most 200 characters, not at least 10', async () => {
    registerReply = () =>
      json(422, {
        detail: [
          { loc: ['body', 'password'], msg: 'too long', type: 'string_too_long', ctx: { max_length: 200 } },
        ],
      })
    renderForm()
    fillValid()
    submit()
    expect(await within(itemOf('Password')).findByText('Use at most 200 characters.')).toBeInTheDocument()
    expect(screen.queryByText('Use at least 10 characters.')).toBeNull()
  })

  it('the password inputs stop at the schema limit of 200 characters', () => {
    renderForm()
    expect(field('Password')).toHaveAttribute('maxlength', '200')
    expect(field('Confirm password')).toHaveAttribute('maxlength', '200')
  })
})

describe('RegisterForm: client rules (Interaction Contract 5, U14)', () => {
  it('an empty submit shows each required line and sends nothing', async () => {
    renderForm()
    submit()
    for (const copy of [
      'Enter your GitHub username.',
      'Enter a username.',
      'Enter your name.',
      'Enter your email address.',
      'Enter a password.',
      'Enter your Telegram username.',
    ]) {
      expect(await screen.findByText(copy)).toBeInTheDocument()
    }
    await waitFor(() => expect(field('GitHub username')).toHaveFocus())
    expect(fetchMock).not.toHaveBeenCalled()
  })

  const INVALID: [label: string, value: string, copy: string][] = [
    ['GitHub username', '-bad-', 'GitHub handles use letters, numbers and single dashes, up to 39 characters.'],
    ['Username', 'a', 'Use 2–32 letters, numbers, dots, dashes or underscores.'],
    ['Your name', 'x'.repeat(201), 'Use at most 200 characters.'],
    ['Email', 'nope', 'Enter a valid email address, like ivan@example.com.'],
    ['Password', 'short', 'Use at least 10 characters.'],
    ['Telegram', 'abc', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
  ]

  it('refuses each invalid value with its UI-SPEC line, one line per field, without a request', async () => {
    renderForm()
    fillValid()
    for (const [label, value] of INVALID) type(label, value)
    type('Confirm password', 'short')
    submit()
    for (const [label, , copy] of INVALID) {
      const item = itemOf(label)
      expect(await within(item).findByText(copy)).toBeInTheDocument()
      // validateFirst: one message per field.
      expect(item.querySelectorAll('.ant-form-item-explain-error')).toHaveLength(1)
    }
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('refuses a password equal to the username in another letter case', async () => {
    renderForm()
    fillValid()
    type('Username', 'IvanTheGreat')
    type('Password', 'ivanthegreat')
    type('Confirm password', 'ivanthegreat')
    submit()
    expect(
      await within(itemOf('Password')).findByText("Your password can't be the same as your username."),
    ).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('editing the username after the password re-checks the password rule', async () => {
    const SAME = "Your password can't be the same as your username."
    renderForm()
    fillValid()
    type('Username', 'IvanTheGreat')
    type('Password', 'ivanthegreat')
    type('Confirm password', 'ivanthegreat')
    submit()
    expect(await within(itemOf('Password')).findByText(SAME)).toBeInTheDocument()
    // A different username clears the stale failure without touching the password.
    type('Username', 'IvanTheSecond')
    await waitFor(() => expect(within(itemOf('Password')).queryByText(SAME)).toBeNull())
    // And back: the password fails again.
    type('Username', 'ivanthegreat')
    expect(await within(itemOf('Password')).findByText(SAME)).toBeInTheDocument()
  })

  it('refuses a confirmation that does not match', async () => {
    renderForm()
    fillValid()
    type('Confirm password', `${PASSWORD}!`)
    submit()
    expect(
      await within(itemOf('Confirm password')).findByText("Passwords don't match."),
    ).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('validates on blur until the first submit, then also on change', async () => {
    const USERNAME_LINE = 'Use 2–32 letters, numbers, dots, dashes or underscores.'
    // Polls (inside act) long enough for an on-change validation to show; it must not.
    const staysHidden = (line: string) =>
      expect(screen.findByText(line, {}, { timeout: 600 })).rejects.toThrow()
    renderForm()
    type('Username', 'a')
    await staysHidden(USERNAME_LINE)
    fireEvent.blur(field('Username'))
    expect(await screen.findByText(USERNAME_LINE)).toBeInTheDocument()
    // Before the first submit a fix on change leaves the shown line until the next blur.
    type('Username', 'ivan')
    await expect(
      waitFor(() => expect(screen.queryByText(USERNAME_LINE)).toBeNull(), { timeout: 600 }),
    ).rejects.toThrow()
    fireEvent.blur(field('Username'))
    await waitFor(() => expect(screen.queryByText(USERNAME_LINE)).toBeNull())

    submit()
    expect(await screen.findByText('Enter your GitHub username.')).toBeInTheDocument()
    // After the first submit, fixing a value clears its error on change, with no blur.
    type('GitHub username', 'ivan-dev')
    await waitFor(() => expect(screen.queryByText('Enter your GitHub username.')).toBeNull())
    type('Username', 'a')
    expect(await screen.findByText(USERNAME_LINE)).toBeInTheDocument()
  })
})

describe('RegisterForm: success', () => {
  it('writes the session, toasts, and keeps the password out of Redux, the RTK cache and storage', async () => {
    const store = renderForm()
    fillValid()
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Welcome to the team, Ivan Petrov.')).toBeInTheDocument()
    expect(getAccessToken()).toBe(ACCESS)
    expect(store.getState().auth.user).toMatchObject({ id: 12 })

    const state = JSON.stringify(store.getState())
    expect(state).not.toContain(PASSWORD)
    expect(state).not.toContain(ACCESS)
    expect(store.getState()[rtkApi.reducerPath].mutations).toEqual({})
    for (const storage of [localStorage, sessionStorage]) {
      const dump = JSON.stringify({ ...storage })
      expect(dump).not.toContain(PASSWORD)
      expect(dump).not.toContain(ACCESS)
    }
  })
})

describe('RegisterForm: time zone (D-03, U44)', () => {
  const zoneItem = () => itemOf('Time zone')
  // The Select's shown value (its selection's title); the live region repeats it for screen readers.
  const shownZone = () => zoneItem().querySelector('.ant-select-content')?.getAttribute('title') ?? null

  it('tracer: a browser on Asia/Yekaterinburg prefills the field, and Create account sends it', async () => {
    mockBrowser('Asia/Yekaterinburg')
    renderForm()
    await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
    fillValid()
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(bodies).toHaveLength(1)
    expect(bodies[0]).toMatchObject({ timezone: 'Asia/Yekaterinburg' })
  })

  it('the field sits after Telegram and before Create account, large, with a clear button', async () => {
    mockBrowser('Asia/Yekaterinburg')
    renderForm()
    await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
    const zone = field('Time zone')
    expect(field('Telegram').compareDocumentPosition(zone) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(
      zone.compareDocumentPosition(screen.getByRole('button', { name: 'Create account' })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(zoneItem().querySelector('.ant-select-lg')).not.toBeNull()
    expect(zoneItem().querySelector('.ant-select-clear')).not.toBeNull()
  })

  it('a browser zone the server does not list leaves the field on the team default and sends null', async () => {
    mockBrowser('Mars/Olympus')
    renderForm()
    expect(within(zoneItem()).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
    expect(shownZone()).toBeNull()
    fillValid()
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(bodies[0]).toMatchObject({ timezone: null })
  })

  it('clearing the prefilled zone sends null (the team default)', async () => {
    mockBrowser('Asia/Yekaterinburg')
    renderForm()
    await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
    fireEvent.mouseDown(zoneItem().querySelector('.ant-select-clear') as HTMLElement)
    await waitFor(() => expect(shownZone()).toBeNull())
    expect(within(zoneItem()).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
    fillValid()
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(bodies[0]).toMatchObject({ timezone: null })
  })

  it('says what the zone is for, names the team zone from the server, and the time there now', async () => {
    zoneList = { data: { ...ZONE_FIXTURE, team_timezone: 'Asia/Yekaterinburg' }, isLoading: false, isError: false }
    mockBrowser('Mars/Olympus')
    renderForm()
    expect(
      within(zoneItem()).getByText(
        'Meeting times and reminders use this zone. Team deadlines stay on Yekaterinburg time.',
      ),
    ).toBeInTheDocument()
    expect(within(zoneItem()).getByText('Team default: Asia/Yekaterinburg (UTC+5)')).toBeInTheDocument()
    expect(within(zoneItem()).getByText(/^It's \d{2}:\d{2} there now\.$/)).toBeInTheDocument()
  })

  it('a 422 invalid_timezone shows its line under the field, not in the form-level Alert', async () => {
    mockBrowser('Asia/Yekaterinburg')
    refuseWith(422, 'invalid_timezone')
    renderForm()
    await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
    fillValid()
    submit()
    expect(await within(zoneItem()).findByText('Pick a time zone from the list.')).toBeInTheDocument()
    expect(zoneItem().querySelector('.ant-form-item-explain-error')).toHaveTextContent(
      'Pick a time zone from the list.',
    )
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('when the zone list fails the field is disabled with its line, and the account is still created', async () => {
    zoneList = { isLoading: false, isError: true }
    mockBrowser('Asia/Yekaterinburg')
    renderForm()
    expect(
      within(zoneItem()).getByText("Couldn't load the time zones. Reload the page to pick one."),
    ).toBeInTheDocument()
    expect(zoneItem().querySelector('.ant-select-disabled')).not.toBeNull()
    fillValid()
    submit()
    await waitFor(() => expect(onRegistered).toHaveBeenCalledTimes(1))
    expect(bodies[0]).toMatchObject({ timezone: null })
  })
})
