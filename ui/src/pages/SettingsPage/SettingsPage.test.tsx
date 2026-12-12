import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, setAccessToken } from '@/shared/api'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import { SettingsPage } from './SettingsPage'

const patchUser = vi.fn()
const changePassword = vi.fn()
// The request handle's reset: the form drops the result from the mutation cache once read.
const forgetResult = vi.fn()
const resendVerification = vi.fn()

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

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  usePatchUserMutation: () => [patchUser, { isLoading: false }],
  useChangePasswordMutation: () => [changePassword, { isLoading: false }],
  useResendVerificationMutation: () => [resendVerification, { isLoading: false }],
}))

// The zone list (GET /meta/timezones): a fixture, never the host's ICU list (Pitfall 10).
const ZONE_FIXTURE = {
  team_timezone: 'Europe/Moscow',
  zones: [
    'America/New_York',
    'Asia/Kolkata',
    'Asia/Yekaterinburg',
    'Europe/Berlin',
    'Europe/Kiev',
    'Europe/Kyiv',
    'Europe/Minsk',
    'Europe/Moscow',
    'UTC',
  ].map((name) => ({ name, utc_offset_minutes: 0 })),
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
// This browser's Intl list (no Europe/Kyiv, no UTC, as Node and Chrome) and its own zone.
const INTL_ZONES = ZONE_FIXTURE.zones.map((z) => z.name).filter((n) => n !== 'Europe/Kyiv' && n !== 'UTC')
const realResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
const mockBrowser = (timeZone: string) => {
  vi.spyOn(Intl, 'supportedValuesOf').mockReturnValue(INTL_ZONES)
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
    this: Intl.DateTimeFormat,
  ) {
    return { ...realResolvedOptions.call(this), timeZone }
  })
}

vi.mock('@/entities/ApiToken', () => ({
  useListApiTokensQuery: () => ({ data: [], isLoading: false }),
  useRevokeApiTokenMutation: () => [vi.fn()],
}))

vi.mock('@/features/ApiTokens', () => ({ IssueApiTokenModal: () => null }))
vi.mock('@/features/ThemeSwitcher', () => ({ ThemeSwitcher: () => null }))
// The Telegram card's content has its own tests (features/ConnectTelegram); here only its place.
vi.mock('@/features/ConnectTelegram', () => ({
  ConnectTelegram: () => <div data-testid="connect-telegram" />,
}))
// The calendar subscription has its own tests (features/SubscribeCalendar); here only its place.
vi.mock('@/features/SubscribeCalendar', () => ({
  SubscribeCalendar: () => <div data-testid="subscribe-calendar" />,
}))

// The reminder switches (07-19, D-23, U33, U40, U41): `GET /meetings/prefs` and the PUT, stubbed.
type Prefs = { remind_24h: boolean; remind_15m: boolean; quiet_bypass: boolean; quiet_hours: string | null }
const PREFS: Prefs = { remind_24h: true, remind_15m: true, quiet_bypass: false, quiet_hours: '22-09' }
let prefsState: { data?: Prefs; isError: boolean; isFetching: boolean; refetch: () => void } = {
  data: PREFS,
  isError: false,
  isFetching: false,
  refetch: () => {},
}
const refetchPrefs = vi.fn()
const putPrefs = vi.fn()
vi.mock('@/entities/Meeting', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/Meeting')>()),
  useGetMeetingPrefsQuery: () => prefsState,
  usePutMeetingPrefsMutation: () => [putPrefs, { isLoading: false }],
}))
/** A PUT whose answer the test settles. */
const deferPut = () => {
  let resolve!: (v: unknown) => void
  let reject!: (e: unknown) => void
  const done = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  putPrefs.mockReturnValue({ unwrap: () => done })
  return { resolve, reject }
}

const baseUser: User = {
  id: 3,
  username: 'andrey',
  name: 'Andrey',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const renderSettings = (over: Partial<User> = {}, path = '/settings') => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(setUser({ ...baseUser, ...over }))
  render(
    <Provider store={store}>
      <App>
        <MemoryRouter initialEntries={[path]}>
          <SettingsPage />
        </MemoryRouter>
      </App>
    </Provider>,
  )
  return store
}

// AntD's Table and ColorPicker measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const tagOf = (text: string) => screen.getByText(text).closest('.ant-tag')

// An unsigned test access JWT (base64url payload). `amr: 'link'` plus `auth_time` is what a
// sign-in by email link yields (D-10); a refreshed token has neither.
const b64url = (o: object) =>
  btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
const accessJwt = (claims: object = {}) => {
  const now = Math.floor(Date.now() / 1000)
  return `${b64url({ alg: 'none' })}.${b64url({ sub: '3', exp: now + 3600, iat: now, ...claims })}.sig`
}
const linkJwt = (secondsAgo = 60) =>
  accessJwt({ amr: 'link', auth_time: Math.floor(Date.now() / 1000) - secondsAgo })
const NOTE_START = 'You signed in with an email link, so you can set a new password without the current one until'
const profileCard = () => within(screen.getByText('Profile').closest('.ant-card') as HTMLElement)

describe('SettingsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    clearAccessToken()
    prefsState = { data: PREFS, isError: false, isFetching: false, refetch: refetchPrefs }
    zoneList = { data: ZONE_FIXTURE, isLoading: false, isError: false }
    mockBrowser('Europe/Moscow')
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('shows a lead as a purple lead tag', () => {
    renderSettings({ role: 'lead' })
    expect(tagOf('lead')).toHaveClass('ant-tag-purple')
    expect(screen.getByText('Roles are managed by a lead on the Users page.')).toBeInTheDocument()
  })

  it('every card is default size, so its body padding is 24px (UI audit fix 3)', () => {
    renderSettings()
    const cards = Array.from(document.querySelectorAll('.ant-card'))
    expect(cards.map((c) => c.querySelector('.ant-card-head-title')?.textContent)).toEqual([
      'Appearance',
      'Avatar color',
      'Profile',
      'Telegram',
      'Meetings',
      'Change password',
      'API tokens',
    ])
    for (const card of cards) expect(card).not.toHaveClass('ant-card-small')
  })

  it('shows a member as a neutral member tag', () => {
    renderSettings({ role: 'member' })
    expect(tagOf('member')).not.toHaveClass('ant-tag-purple')
    expect(screen.queryByText('lead')).not.toBeInTheDocument()
  })

  it('shows a member with can_assign as one outlined purple sub-lead tag, no tooltip (08 UI-SPEC §2)', () => {
    renderSettings({ role: 'member', can_assign: true })
    expect(tagOf('sub-lead')).toHaveClass('ant-tag-purple')
    expect(tagOf('sub-lead')).toHaveClass('ant-tag-outlined')
    expect(screen.queryByText('member')).not.toBeInTheDocument()
  })

  it('saves a display-name change for an unchanged legacy username without a username error', async () => {
    patchUser.mockReturnValue({
      unwrap: () => Promise.resolve({ ...baseUser, username: 'john doe', name: 'John D' }),
    })
    renderSettings({ username: 'john doe', name: 'John' })
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'John D' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
    expect(patchUser).toHaveBeenCalledWith({ userId: 3, userPatchRequest: { name: 'John D' } })
    expect(
      screen.queryByText('Use 2–32 letters, numbers, dots, dashes or underscores.'),
    ).not.toBeInTheDocument()
  })

  it('rejects a changed username "a" with the charset copy', async () => {
    renderSettings()
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'a' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(
      await screen.findByText('Use 2–32 letters, numbers, dots, dashes or underscores.'),
    ).toBeInTheDocument()
    expect(patchUser).not.toHaveBeenCalled()
  })

  it('sends a changed username trimmed and shows username_taken under the field', async () => {
    patchUser.mockReturnValue({
      unwrap: () =>
        Promise.reject({ status: 409, data: { detail: 'raw text', code: 'username_taken' } }),
    })
    renderSettings()
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: '  Boris ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(
      await screen.findByText('Username already taken, regardless of letter case. Choose a different one.'),
    ).toBeInTheDocument()
    expect(patchUser).toHaveBeenCalledWith({ userId: 3, userPatchRequest: { username: 'Boris' } })
  })

  it('the change-password card requires the current password', async () => {
    renderSettings()
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('Enter your current password.')).toBeInTheDocument()
    expect(changePassword).not.toHaveBeenCalled()
  })

  it('a successful change swaps the session in place and shows the toast', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.resolve({ access_token: 'x.e30.y', expires_in: 3600, user: baseUser }),
    })
    renderSettings()
    fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'old-password-1' } })
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new-password-22' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'new-password-22' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(
      await screen.findByText('Password changed. Other devices have been logged out.'),
    ).toBeInTheDocument()
  })

  it('a new me object (avatar save, refetch) keeps unsaved profile edits (WR-UI-08)', async () => {
    const store = renderSettings()
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Typed, not saved' } })
    act(() => {
      store.dispatch(setUser({ ...baseUser, username: 'renamed', avatar_color: '#ff0000' }))
    })
    await waitFor(() => expect(screen.getByLabelText('Username')).toHaveValue('renamed'))
    expect(screen.getByLabelText('Display name')).toHaveValue('Typed, not saved')
  })

  it('after a profile save, a later change to me updates the saved fields again', async () => {
    patchUser.mockReturnValue({
      unwrap: () => Promise.resolve({ ...baseUser, name: 'Saved Name' }),
    })
    const store = renderSettings()
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Saved Name' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Profile updated')).toBeInTheDocument()
    act(() => {
      store.dispatch(setUser({ ...baseUser, name: 'Renamed by a refetch' }))
    })
    await waitFor(() => expect(screen.getByLabelText('Display name')).toHaveValue('Renamed by a refetch'))
  })

  it('inside the fresh-link window the password card skips the current password (D-10, U32)', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.resolve({ access_token: accessJwt(), expires_in: 3600, user: baseUser }),
    })
    setAccessToken(linkJwt())
    renderSettings()
    expect(screen.getByText((text) => text.startsWith(NOTE_START))).toBeInTheDocument()
    expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()
    expect(screen.getByText("At least 10 characters. It can't be your username.")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new-password-22' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'new-password-22' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    await waitFor(() => expect(changePassword).toHaveBeenCalledTimes(1))
    const body = changePassword.mock.calls[0][0].changePasswordRequest
    expect(body).toEqual({ new_password: 'new-password-22' })
    expect(Object.hasOwn(body, 'current_password')).toBe(false)
  })

  it('the note and the hidden field go away when the window ends, on one timer (U10)', () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    vi.setSystemTime(new Date('2026-11-13T13:20:00Z'))
    setAccessToken(linkJwt(60))
    renderSettings()
    expect(screen.getByText((text) => text.startsWith(NOTE_START))).toBeInTheDocument()
    expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()

    act(() => vi.advanceTimersByTime(14 * 60 * 1000 - 1000))
    expect(screen.getByText((text) => text.startsWith(NOTE_START))).toBeInTheDocument()

    // Just past `until`: the hook's single timer fires and the window reads closed.
    act(() => vi.advanceTimersByTime(1001))
    expect(screen.queryByText((text) => text.startsWith(NOTE_START))).not.toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toBeInTheDocument()
  })

  it('a token without amr (what a reload yields) shows no note and asks for the current password', () => {
    setAccessToken(accessJwt())
    renderSettings()
    expect(screen.queryByText((text) => text.startsWith(NOTE_START))).not.toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toBeInTheDocument()
  })

  it('after a successful change the new token has no amr, so the note goes at once (D-10)', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.resolve({ access_token: accessJwt(), expires_in: 3600, user: baseUser }),
    })
    setAccessToken(linkJwt())
    renderSettings()
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'new-password-22' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'new-password-22' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(
      await screen.findByText('Password changed. Other devices have been logged out.'),
    ).toBeInTheDocument()
    expect(screen.queryByText((text) => text.startsWith(NOTE_START))).not.toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toBeInTheDocument()
  })

  it('/settings#password scrolls the card below the header and focuses New password (U32)', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    setAccessToken(linkJwt())
    renderSettings({}, '/settings#password')
    const card = document.getElementById('password')
    expect(card).toHaveTextContent('Change password')
    await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: 'start' }))
    expect(scroll.mock.contexts).toContain(card)
    expect(card?.style.scrollMarginTop).toBe(`${HEADER_HEIGHT + 16}px`)
    await waitFor(() => expect(screen.getByLabelText('New password')).toHaveFocus())
  })

  it('the Telegram card sits after Profile and before Change password, holding ConnectTelegram (T3)', () => {
    renderSettings()
    const card = document.getElementById('telegram')
    expect(card).toHaveTextContent('Telegram')
    expect(within(card as HTMLElement).getByTestId('connect-telegram')).toBeInTheDocument()
    const profile = screen.getByText('Profile').closest('.ant-card') as HTMLElement
    const password = document.getElementById('password') as HTMLElement
    expect(profile.compareDocumentPosition(card as HTMLElement)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
    expect((card as HTMLElement).compareDocumentPosition(password)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  })

  it('/settings#telegram scrolls the Telegram card in below the header, once (UI-SPEC Contract 2)', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderSettings({}, '/settings#telegram')
    const card = document.getElementById('telegram')
    await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: 'start' }))
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll.mock.contexts).toEqual([card])
    expect(card?.style.scrollMarginTop).toBe(`${HEADER_HEIGHT + 16}px`)
    expect(screen.getByLabelText('New password')).not.toHaveFocus()
  })

  describe('Meetings card (07-19, D-23, D-26, U33, U40, U41)', () => {
    const meetingsCard = () => document.getElementById('meetings') as HTMLElement
    const switchOf = (label: string) => screen.getByRole('switch', { name: label })
    const toasts = () => document.querySelector('.ant-message')?.textContent ?? ''

    it('sits after Telegram and before Change password with the reminders and the subscription', () => {
      renderSettings()
      const card = meetingsCard()
      expect(card.querySelector('.ant-card-head-title')?.textContent).toBe('Meetings')
      const telegram = document.getElementById('telegram') as HTMLElement
      const password = document.getElementById('password') as HTMLElement
      expect(telegram.compareDocumentPosition(card)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
      expect(card.compareDocumentPosition(password)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
      expect(card.style.scrollMarginTop).toBe(`${HEADER_HEIGHT + 16}px`)
      const inCard = within(card)
      expect(inCard.getByText('Reminders')).toBeInTheDocument()
      expect(
        inCard.getByText(
          "Reminders arrive in the bell, and in Telegram when it's connected. Notices about new, moved and cancelled meetings always arrive.",
        ),
      ).toBeInTheDocument()
      expect(switchOf('Remind me a day before')).toBeChecked()
      expect(switchOf('Remind me 15 minutes before')).toBeChecked()
      expect(switchOf('Send the 15-minute reminder during quiet hours')).not.toBeChecked()
      expect(inCard.getByTestId('subscribe-calendar')).toBeInTheDocument()
    })

    it('/settings#meetings scrolls the Meetings card in below the header, once', async () => {
      const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
      renderSettings({}, '/settings#meetings')
      await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: 'start' }))
      expect(scroll).toHaveBeenCalledTimes(1)
      expect(scroll.mock.contexts).toEqual([meetingsCard()])
    })

    it('turning the day-before reminder off sends only that key, loads, then toasts; never optimistic', async () => {
      const put = deferPut()
      renderSettings()
      const day = switchOf('Remind me a day before')
      fireEvent.click(day)
      expect(putPrefs).toHaveBeenCalledTimes(1)
      expect(putPrefs).toHaveBeenCalledWith({ meetingPrefsPut: { remind_24h: false } })
      // Still the saved value while the PUT runs, with the loading state.
      expect(day).toBeChecked()
      expect(day).toHaveClass('ant-switch-loading')
      await act(async () => put.resolve({ ...PREFS, remind_24h: false }))
      await waitFor(() => expect(toasts()).toContain('Day-before reminders off'))
      expect(day).not.toHaveClass('ant-switch-loading')
    })

    it.each([
      ['Remind me 15 minutes before', { remind_15m: false }, '15-minute reminders off'],
      ['Send the 15-minute reminder during quiet hours', { quiet_bypass: true }, 'Quiet-hours bypass on'],
    ])('%s saves %o and toasts %s', async (label, body, toast) => {
      const put = deferPut()
      renderSettings()
      fireEvent.click(switchOf(label))
      expect(putPrefs).toHaveBeenCalledWith({ meetingPrefsPut: body })
      await act(async () => put.resolve({ ...PREFS, ...body }))
      await waitFor(() => expect(toasts()).toContain(toast))
    })

    it("a saved switch shows the server's answer at once and never flips back before the refetch (R1 IN-06)", async () => {
      const put = deferPut()
      renderSettings()
      const day = switchOf('Remind me a day before')
      fireEvent.click(day)
      // The GET cache (`prefsState`) still says on: the refetch has not landed.
      await act(async () => put.resolve({ ...PREFS, remind_24h: false }))
      await waitFor(() => expect(toasts()).toContain('Day-before reminders off'))
      expect(day).not.toBeChecked()
      expect(day).not.toHaveClass('ant-switch-loading')
    })

    it('two switches saved quickly: the first one\'s late answer never undoes the second (R2 IN-02)', async () => {
      const deferred = () => {
        let resolve!: (v: unknown) => void
        const done = new Promise((res) => {
          resolve = res
        })
        return { resolve, done }
      }
      const first = deferred()
      const second = deferred()
      putPrefs
        .mockReturnValueOnce({ unwrap: () => first.done })
        .mockReturnValueOnce({ unwrap: () => second.done })
      renderSettings()
      const day = switchOf('Remind me a day before')
      const quarter = switchOf('Remind me 15 minutes before')
      fireEvent.click(day)
      fireEvent.click(quarter)
      // The second save answers first; the first answer, written before it, still says 15m on.
      await act(async () => second.resolve({ ...PREFS, remind_15m: false }))
      await act(async () => first.resolve({ ...PREFS, remind_24h: false }))
      await waitFor(() => expect(toasts()).toContain('Day-before reminders off'))
      expect(day).not.toBeChecked()
      expect(quarter).not.toBeChecked()
    })

    it("another switch's refetch landing mid-flight never flips the second switch back (R3 IN-05)", async () => {
      const deferred = () => {
        let resolve!: (v: unknown) => void
        const done = new Promise((res) => {
          resolve = res
        })
        return { resolve, done }
      }
      const first = deferred()
      const second = deferred()
      putPrefs
        .mockReturnValueOnce({ unwrap: () => first.done })
        .mockReturnValueOnce({ unwrap: () => second.done })
      renderSettings()
      const day = switchOf('Remind me a day before')
      const quarter = switchOf('Remind me 15 minutes before')
      fireEvent.click(day)
      fireEvent.click(quarter)
      // The first save's invalidation refetch is read before the second PUT commits: it has the
      // day-before switch off and still the 15-minute one on.
      prefsState = { ...prefsState, data: { ...PREFS, remind_24h: false } }
      await act(async () => first.resolve({ ...PREFS, remind_24h: false }))
      await waitFor(() => expect(toasts()).toContain('Day-before reminders off'))
      await act(async () => second.resolve({ ...PREFS, remind_24h: false, remind_15m: false }))
      await waitFor(() => expect(toasts()).toContain('15-minute reminders off'))
      // Its own refetch has not landed: the answer shows, the older refetch does not undo it.
      expect(quarter).not.toBeChecked()
      expect(day).not.toBeChecked()
    })

    it('a failed save leaves the switch at its saved value and toasts the fallback', async () => {
      const put = deferPut()
      renderSettings()
      const day = switchOf('Remind me a day before')
      fireEvent.click(day)
      await act(async () => put.reject({ status: 500, data: { detail: 'boom' } }))
      await waitFor(() =>
        expect(toasts()).toContain("Couldn't save. Check your connection and try again."),
      )
      expect(day).toBeChecked()
      expect(day).not.toHaveClass('ant-switch-loading')
    })

    it('a failed save with a known code toasts its copy', async () => {
      const put = deferPut()
      renderSettings()
      fireEvent.click(switchOf('Remind me a day before'))
      await act(async () => put.reject({ status: 422, data: { detail: 'x', code: 'invalid_input' } }))
      await waitFor(() => expect(toasts()).not.toBe(''))
      expect(toasts()).not.toContain('Day-before reminders')
    })

    it('names the quiet hours the server sends in the bypass helper', () => {
      renderSettings()
      expect(
        screen.getByText(
          'Telegram messages wait during quiet hours (22-09). With this on, the 15-minute reminder still arrives.',
        ),
      ).toBeInTheDocument()
      const bypass = switchOf('Send the 15-minute reminder during quiet hours')
      expect(bypass).not.toBeDisabled()
      expect(bypass.getAttribute('aria-describedby')).toBeTruthy()
      expect(document.getElementById(bypass.getAttribute('aria-describedby') as string)).toHaveTextContent(
        'Telegram messages wait during quiet hours (22-09).',
      )
    })

    it('drops the times when the server has quiet hours off (no hard-coded hours)', () => {
      prefsState = { ...prefsState, data: { ...PREFS, quiet_hours: null } }
      renderSettings()
      expect(
        screen.getByText(
          'Telegram messages wait during quiet hours. With this on, the 15-minute reminder still arrives.',
        ),
      ).toBeInTheDocument()
      expect(screen.queryByText(/22-09/)).not.toBeInTheDocument()
    })

    it('with the 15-minute reminder off the bypass is disabled, keeps its saved value and says why', () => {
      prefsState = { ...prefsState, data: { ...PREFS, remind_15m: false, quiet_bypass: true } }
      renderSettings()
      const bypass = switchOf('Send the 15-minute reminder during quiet hours')
      expect(bypass).toBeDisabled()
      expect(bypass).toBeChecked()
      expect(screen.getByText('Turn on the 15-minute reminder to use this.')).toBeInTheDocument()
      fireEvent.click(bypass)
      expect(putPrefs).not.toHaveBeenCalled()
    })

    it('shows a 3-row skeleton while the meeting settings load', () => {
      prefsState = { data: undefined, isError: false, isFetching: true, refetch: refetchPrefs }
      renderSettings()
      const skeleton = meetingsCard().querySelector('.ant-skeleton')
      expect(skeleton).not.toBeNull()
      expect(skeleton!.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(3)
      expect(screen.queryByRole('switch', { name: 'Remind me a day before' })).not.toBeInTheDocument()
    })

    it("says Couldn't load your meeting settings. and Reload meeting settings asks again", () => {
      prefsState = { data: undefined, isError: true, isFetching: false, refetch: refetchPrefs }
      renderSettings()
      expect(within(meetingsCard()).getByText("Couldn't load your meeting settings.")).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Reload meeting settings' }))
      expect(refetchPrefs).toHaveBeenCalledTimes(1)
    })
  })

  it('plain /settings neither scrolls nor moves the focus', () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderSettings()
    expect(scroll).not.toHaveBeenCalled()
    expect(screen.getByLabelText('New password')).not.toHaveFocus()
  })
  it('a new email and the current password go in one PATCH; the line then asks to confirm (D-03, U31)', async () => {
    patchUser.mockReturnValue({
      unwrap: () =>
        Promise.resolve({
          ...baseUser,
          email: 'ivan@example.com',
          email_verified: false,
          telegram_handle: 'ivan_petrov',
        }),
    })
    renderSettings({ email: null, email_verified: false, telegram_handle: null })
    const profile = profileCard()
    expect(profile.getByText('Add an email to sign in with it and to get sign-in links.')).toBeInTheDocument()
    expect(profile.queryByLabelText('Current password')).toBeNull()

    fireEvent.change(profile.getByLabelText('Email'), { target: { value: ' ivan@example.com ' } })
    fireEvent.change(await profile.findByLabelText('Current password'), {
      target: { value: 'old-password-1' },
    })
    fireEvent.change(profile.getByLabelText('Telegram'), { target: { value: '@ivan_petrov' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))

    expect(
      await screen.findByText('Profile updated. Check ivan@example.com to confirm your new address.'),
    ).toBeInTheDocument()
    expect(patchUser).toHaveBeenCalledTimes(1)
    expect(patchUser).toHaveBeenCalledWith({
      userId: 3,
      userPatchRequest: {
        email: 'ivan@example.com',
        telegram_handle: 'ivan_petrov',
        current_password: 'old-password-1',
      },
    })
    // The saved me (unconfirmed) drives the line; the password field is gone with its value.
    expect(profile.getByText('unconfirmed').closest('.ant-tag')).toHaveClass('ant-tag-warning')
    expect(profile.getByText('We sent a confirmation link to this address.')).toBeInTheDocument()
    const resend = profile.getByRole('button', { name: /Resend confirmation/ })
    expect(resend).toHaveClass('ant-btn-link', 'ant-btn-sm')
    await waitFor(() => expect(profile.queryByLabelText('Current password')).toBeNull())
    expect(profile.getByLabelText('Email')).toHaveValue('ivan@example.com')
  })

  it('an email change the server refuses for a closed window brings Current password back with the session-ended line', async () => {
    patchUser.mockReturnValueOnce({
      unwrap: () =>
        Promise.reject({ status: 400, data: { detail: 'x', code: 'invalid_current_password' } }),
    })
    // The UI still thinks the window is open (its clock runs behind the server's).
    setAccessToken(linkJwt())
    renderSettings({ email: null, email_verified: false })
    const profile = profileCard()
    fireEvent.change(profile.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    expect(profile.queryByLabelText('Current password')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))

    expect(
      await profile.findByText(
        'Your sign-in link session ended. Enter your current password, or sign in by email link again.',
      ),
    ).toBeInTheDocument()
    expect(profile.getByLabelText('Current password')).toBeInTheDocument()
    expect(screen.queryByText('That password is incorrect.')).toBeNull()
    expect(patchUser.mock.calls[0][0].userPatchRequest).toEqual({ email: 'ivan@example.com' })

    // The next save sends the password the person typed.
    patchUser.mockReturnValueOnce({
      unwrap: () => Promise.resolve({ ...baseUser, email: 'ivan@example.com', email_verified: false }),
    })
    fireEvent.change(profile.getByLabelText('Current password'), { target: { value: 'old-password-1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(2))
    expect(patchUser.mock.calls[1][0].userPatchRequest).toEqual({
      email: 'ivan@example.com',
      current_password: 'old-password-1',
    })
  })

  it('after the session-ended latch a wrong password shows under the field, not as a toast', async () => {
    const refuse = {
      unwrap: () =>
        Promise.reject({ status: 400, data: { detail: 'x', code: 'invalid_current_password' } }),
    }
    patchUser.mockReturnValue(refuse)
    setAccessToken(linkJwt())
    renderSettings({ email: null, email_verified: false })
    const profile = profileCard()
    fireEvent.change(profile.getByLabelText('Email'), { target: { value: 'ivan@example.com' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    fireEvent.change(await profile.findByLabelText('Current password'), {
      target: { value: 'wrong-password' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await profile.findByText('That password is incorrect.')).toBeInTheDocument()
    expect(patchUser).toHaveBeenCalledTimes(2)
  })

  it('a Telegram-only change sends just the handle and the plain toast', async () => {
    patchUser.mockReturnValue({
      unwrap: () => Promise.resolve({ ...baseUser, email: null, telegram_handle: 'ivan_petrov' }),
    })
    renderSettings()
    fireEvent.change(profileCard().getByLabelText('Telegram'), { target: { value: 'ivan_petrov' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    expect(await screen.findByText('Profile updated')).toBeInTheDocument()
    expect(patchUser).toHaveBeenCalledWith({
      userId: 3,
      userPatchRequest: { telegram_handle: 'ivan_petrov' },
    })
  })

  it('the role line uses the small font token, not a literal', () => {
    renderSettings()
    expect(screen.getByText('Roles are managed by a lead on the Users page.')).toHaveStyle({ fontSize: '12px' })
  })
  it.each([
    ['email_taken', 409, 'Email', 'Another account already uses this email.'],
    ['telegram_invalid', 400, 'Telegram', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ['invalid_current_password', 400, 'Current password', 'That password is incorrect.'],
  ])('a server %s lands under %s, not in a toast (Interaction Contract 7)', async (code, status, label, copy) => {
    patchUser.mockReturnValue({
      unwrap: () => Promise.reject({ status, data: { detail: 'raw text', code } }),
    })
    renderSettings({ email: 'ivan@example.com', email_verified: true, telegram_handle: null })
    const profile = profileCard()
    fireEvent.change(profile.getByLabelText('Email'), { target: { value: 'boris@example.com' } })
    fireEvent.change(await profile.findByLabelText('Current password'), { target: { value: 'wrong-pw-1' } })
    fireEvent.change(profile.getByLabelText('Telegram'), { target: { value: 'boris_tg' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
    const field = profile.getByLabelText(label).closest('.ant-form-item') as HTMLElement
    expect(await within(field).findByText(copy)).toBeInTheDocument()
    expect(field.querySelector('.ant-form-item-explain-error')).toHaveTextContent(copy)
    expect(document.querySelector('.ant-message')?.textContent ?? '').not.toContain(copy)
  })

  describe('time zone (Settings → Profile, D-03, U43)', () => {
    const zoneField = () =>
      profileCard().getByLabelText('Time zone').closest('.ant-form-item') as HTMLElement
    // The Select's shown value (its selection's title); the live region repeats it for screen readers.
    const shownZone = () => zoneField().querySelector('.ant-select-content')?.getAttribute('title') ?? null
    const pickZone = async (label: string) => {
      fireEvent.mouseDown(profileCard().getByLabelText('Time zone'))
      let option: Element | undefined
      await waitFor(() => {
        option = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
          (o) => o.textContent === label,
        )
        expect(option).toBeDefined()
      })
      fireEvent.click(option as HTMLElement)
    }

    it('tracer: picking Asia/Yekaterinburg and saving sends one PATCH, and the field keeps it', async () => {
      const saved = { ...baseUser, timezone: 'Asia/Yekaterinburg', timezone_is_default: false }
      patchUser.mockReturnValue({ unwrap: () => Promise.resolve(saved) })
      const store = renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(within(zoneField()).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()

      await pickZone('Asia/Yekaterinburg (UTC+5)')
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      expect(await screen.findByText('Profile updated')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledTimes(1)
      expect(patchUser).toHaveBeenCalledWith({
        userId: 3,
        userPatchRequest: { timezone: 'Asia/Yekaterinburg' },
      })

      // The refetched /auth/me carries the saved zone; the field shows it, not the default.
      act(() => {
        store.dispatch(setUser(saved))
      })
      await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
      expect(within(zoneField()).queryByText('Team default: Europe/Moscow (UTC+3)')).toBeNull()
    })

    it('clearing a saved America/New_York and saving sends timezone null, then shows the default', async () => {
      const cleared = { ...baseUser, timezone: 'Europe/Moscow', timezone_is_default: true }
      patchUser.mockReturnValue({ unwrap: () => Promise.resolve(cleared) })
      renderSettings({ timezone: 'America/New_York', timezone_is_default: false })
      await waitFor(() => expect(shownZone()).toMatch(/^America\/New_York \(UTC-[45]\)$/))
      fireEvent.mouseDown(zoneField().querySelector('.ant-select-clear') as HTMLElement)
      await waitFor(() => expect(shownZone()).toBeNull())
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      expect(await screen.findByText('Profile updated')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({ userId: 3, userPatchRequest: { timezone: null } })
      expect(within(zoneField()).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
    })

    it('a save with the zone unchanged sends no timezone key', async () => {
      patchUser.mockReturnValue({ unwrap: () => Promise.resolve({ ...baseUser, name: 'Andrey K' }) })
      renderSettings({ timezone: 'America/New_York', timezone_is_default: false })
      fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Andrey K' } })
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      expect(patchUser.mock.calls[0][0].userPatchRequest).toEqual({ name: 'Andrey K' })
    })

    it('a 422 invalid_timezone shows under the field, never as a toast (D-35)', async () => {
      patchUser.mockReturnValue({
        unwrap: () =>
          Promise.reject({ status: 422, data: { detail: 'raw', code: 'invalid_timezone', field: 'timezone' } }),
      })
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      await pickZone('Asia/Yekaterinburg (UTC+5)')
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      expect(await within(zoneField()).findByText('Pick a time zone from the list.')).toBeInTheDocument()
      expect(zoneField().querySelector('.ant-form-item-explain-error')).toHaveTextContent(
        'Pick a time zone from the list.',
      )
      expect(document.querySelector('.ant-message')?.textContent ?? '').not.toContain('Pick a time zone')
    })

    it('says what the zone is for, names the team zone from the server, and the time there now', () => {
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(
        within(zoneField()).getByText(
          'Meetings and reminders use this zone. Cycles, the daily deadline and the Friday report stay on Moscow time.',
        ),
      ).toBeInTheDocument()
      expect(within(zoneField()).getByText(/^It's \d{2}:\d{2} there now\.$/)).toBeInTheDocument()
    })

    it('names the team zone from the server, never a literal (U8): a team on Yekaterinburg', () => {
      zoneList = { data: { ...ZONE_FIXTURE, team_timezone: 'Asia/Yekaterinburg' }, isLoading: false, isError: false }
      mockBrowser('Asia/Yekaterinburg')
      renderSettings({ timezone: 'Asia/Yekaterinburg', timezone_is_default: true })
      expect(within(zoneField()).getByText('Team default: Asia/Yekaterinburg (UTC+5)')).toBeInTheDocument()
      expect(
        within(zoneField()).getByText(
          'Meetings and reminders use this zone. Cycles, the daily deadline and the Friday report stay on Yekaterinburg time.',
        ),
      ).toBeInTheDocument()
      expect(zoneField().textContent).not.toContain('Moscow')
    })

    it('device on Asia/Yekaterinburg, profile on the default: the hint, and Use it fills the field without saving', async () => {
      mockBrowser('Asia/Yekaterinburg')
      patchUser.mockReturnValue({
        unwrap: () =>
          Promise.resolve({ ...baseUser, timezone: 'Asia/Yekaterinburg', timezone_is_default: false }),
      })
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      const hint = within(zoneField()).getByText(/^Your device is set to Asia\/Yekaterinburg \(UTC\+5\)\./)
      expect(hint).toHaveStyle({ fontSize: '12px' })
      fireEvent.click(within(zoneField()).getByRole('button', { name: 'Use it' }))
      await waitFor(() => expect(shownZone()).toBe('Asia/Yekaterinburg (UTC+5)'))
      expect(patchUser).not.toHaveBeenCalled()
      // The field now matches the device, so the hint goes.
      expect(within(zoneField()).queryByText(/^Your device is set to/)).toBeNull()
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      expect(patchUser.mock.calls[0][0].userPatchRequest).toEqual({ timezone: 'Asia/Yekaterinburg' })
    })

    it('device on Europe/Minsk, profile on Moscow: same offset, so no hint (U47)', () => {
      mockBrowser('Europe/Minsk')
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(within(zoneField()).queryByText(/^Your device is set to/)).toBeNull()
      expect(within(zoneField()).queryByRole('button', { name: 'Use it' })).toBeNull()
    })

    it('while the list loads the Select is loading and the rest of the form saves', async () => {
      zoneList = { isLoading: true, isError: false }
      patchUser.mockReturnValue({ unwrap: () => Promise.resolve({ ...baseUser, name: 'Andrey K' }) })
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(zoneField().querySelector('.ant-select')).toHaveClass('ant-select-loading')
      fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Andrey K' } })
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      expect(patchUser.mock.calls[0][0].userPatchRequest).toEqual({ name: 'Andrey K' })
    })

    it('when the list fails the field is disabled with its line, and Save profile saves the name only', async () => {
      zoneList = { isLoading: false, isError: true }
      patchUser.mockReturnValue({ unwrap: () => Promise.resolve({ ...baseUser, name: 'Andrey K' }) })
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(profileCard().getByLabelText('Time zone')).toBeDisabled()
      expect(
        within(zoneField()).getByText("Couldn't load the time zones. Reload the page to pick one."),
      ).toBeInTheDocument()
      // The placeholder still names the team default (a default user's zone is the team's).
      expect(within(zoneField()).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
      fireEvent.change(screen.getByLabelText('Display name'), { target: { value: 'Andrey K' } })
      fireEvent.click(screen.getByRole('button', { name: 'Save profile' }))
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      expect(patchUser.mock.calls[0][0].userPatchRequest).toEqual({ name: 'Andrey K' })
    })

    it('/settings#timezone scrolls the field in below the header once and focuses the Select (U46)', async () => {
      const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
      renderSettings({ timezone: 'Europe/Moscow', timezone_is_default: true }, '/settings#timezone')
      const anchor = document.getElementById('timezone')
      expect(anchor).toContainElement(profileCard().getByLabelText('Time zone'))
      await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: 'start' }))
      expect(scroll).toHaveBeenCalledTimes(1)
      expect(scroll.mock.contexts).toEqual([anchor])
      expect(anchor?.style.scrollMarginTop).toBe(`${HEADER_HEIGHT + 16}px`)
      await waitFor(() => expect(profileCard().getByLabelText('Time zone')).toHaveFocus())
    })
  })
})
