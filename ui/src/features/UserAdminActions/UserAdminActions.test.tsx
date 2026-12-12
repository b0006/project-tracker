import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { User } from '@/entities/User'
import { ContactDetailsModal } from './ContactDetailsModal'
import { GitHubHandleModal } from './GitHubHandleModal'
import { SignInLinkReveal } from './SignInLinkReveal'
import { TimeZoneModal } from './TimeZoneModal'
import { UserAdminActions } from './UserAdminActions'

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

const resetPassword = vi.fn()
const forgetResetResult = vi.fn()
const setUserRole = vi.fn()
const deactivateUser = vi.fn()
const reactivateUser = vi.fn()
const fetchMe = vi.fn()
const patchUser = vi.fn()
const createLoginLink = vi.fn()
let patchLoading = false
let linkSession: { until: Date } | null = null
let statusState: { data?: { token_configured: boolean; org: string }; isLoading: boolean } = {
  isLoading: true,
}

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  useResetPasswordMutation: () => [resetPassword],
  useSetUserRoleMutation: () => [setUserRole],
  useDeactivateUserMutation: () => [deactivateUser],
  useReactivateUserMutation: () => [reactivateUser],
  useLazyMeQuery: () => [fetchMe],
  useCreateLoginLinkMutation: () => [createLoginLink],
  usePatchUserMutation: () => [patchUser, { isLoading: patchLoading }],
}))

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
  useLinkSession: () => linkSession,
  useListTimezonesQuery: () => zoneList,
}))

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

vi.mock('@/entities/GitHub', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/GitHub')>()),
  useGetGithubStatusQuery: () => statusState,
}))

// AntD's Dropdown and Tooltip measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const LAST_LEAD = 'The team needs at least one lead. Make someone else a lead first.'

const user = (over: Partial<User> = {}): User =>
  ({
    id: 2,
    username: 'boris',
    name: 'Boris',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    ...over,
  }) as User

const me = user({ id: 1, username: 'lena', name: 'Lena', role: 'lead' })

const ok = <T,>(value: T) => ({ unwrap: () => Promise.resolve(value), reset: forgetResetResult })
const fail = (code: string, status = 409) => ({
  unwrap: () => Promise.reject({ status, data: { detail: 'raw', code } }),
  reset: forgetResetResult,
})

// `motion: false` for the modal-closing tests: jsdom never ends AntD's CSS motion, so a closing
// modal would linger and afterClose would never run. Without motion a close is immediate, so
// "still open" and "closed" both mean it. (Off by default: the menu tests rely on the motion.)
const renderActions = (target: User, activeLeadCount = 2, motion = true) =>
  render(
    <MemoryRouter initialEntries={['/users']}>
      <ConfigProvider theme={{ token: { motion } }}>
        <App>
          <Routes>
            <Route
              path="/users"
              element={<UserAdminActions user={target} me={me} activeLeadCount={activeLeadCount} />}
            />
            <Route path="/" element={<div>Dashboard page</div>} />
          </Routes>
        </App>
      </ConfigProvider>
    </MemoryRouter>,
  )

const openMenu = (name: string) => {
  fireEvent.click(screen.getByRole('button', { name: `Actions for ${name}` }))
  return screen.getByRole('menu')
}

const menuItemLabels = (menu: HTMLElement) =>
  within(menu)
    .getAllByRole('menuitem')
    .map((el) => el.textContent)

const item = (menu: HTMLElement, label: string) =>
  within(menu)
    .getAllByRole('menuitem')
    .find((el) => el.textContent === label) as HTMLElement

// AntD's confirm renders its title twice (visible and for the dialog's accessible name).
const expectConfirm = async (title: string) =>
  expect((await screen.findAllByText(title)).length).toBeGreaterThan(0)

const confirmOk = async (okLabel: string) => {
  const dialog = await screen.findByRole('dialog')
  fireEvent.click(within(dialog).getByRole('button', { name: okLabel }))
}

describe('UserAdminActions', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    patchLoading = false
    linkSession = null
    statusState = { isLoading: true }
  })

  it('an active teammate gets GitHub handle, Email and Telegram, Time zone, Copy sign-in link, Reset password, Make sub-lead, Make lead and Deactivate', () => {
    renderActions(user())
    expect(menuItemLabels(openMenu('Boris'))).toEqual([
      'GitHub handle',
      'Email and Telegram',
      'Time zone',
      'Copy sign-in link',
      'Reset password',
      'Make sub-lead',
      'Make lead',
      'Deactivate',
    ])
  })

  it('the last active lead has Make member and Deactivate disabled, with the tooltip', async () => {
    renderActions(user({ role: 'lead' }), 1)
    const menu = openMenu('Boris')
    expect(item(menu, 'Make member')).toHaveAttribute('aria-disabled', 'true')
    expect(item(menu, 'Deactivate')).toHaveAttribute('aria-disabled', 'true')
    expect(item(menu, 'Reset password')).not.toHaveAttribute('aria-disabled', 'true')
    fireEvent.mouseEnter(within(item(menu, 'Make member')).getByText('Make member'))
    expect(await screen.findByText(LAST_LEAD)).toBeInTheDocument()
  })

  it('with a second lead, a lead can be made a member', () => {
    renderActions(user({ role: 'lead' }), 2)
    const menu = openMenu('Boris')
    expect(item(menu, 'Make member')).not.toHaveAttribute('aria-disabled', 'true')
  })

  it('your own row offers GitHub handle, Email and Telegram, Time zone and Make member (U15, U24, U42: the lead too)', () => {
    renderActions(me, 2)
    expect(menuItemLabels(openMenu('Lena'))).toEqual([
      'GitHub handle',
      'Email and Telegram',
      'Time zone',
      'Make member',
    ])
  })

  it('a deactivated row offers only Reactivate, with no confirm', async () => {
    reactivateUser.mockReturnValue(ok(user()))
    renderActions(user({ is_active: false }))
    const menu = openMenu('Boris')
    expect(menuItemLabels(menu)).toEqual(['Reactivate'])
    fireEvent.click(item(menu, 'Reactivate'))
    expect(
      await screen.findByText('Boris is active again. They can log in with their existing password.'),
    ).toBeInTheDocument()
    expect(reactivateUser).toHaveBeenCalledWith({ userId: 2 })
  })

  it('Reactivate shows a loading state and ignores a second click while it runs (UI audit fix 2)', async () => {
    let finish: (u: User) => void = () => {}
    reactivateUser.mockReturnValue({
      unwrap: () => new Promise<User>((resolve) => (finish = resolve)),
      reset: forgetResetResult,
    })
    renderActions(user({ is_active: false }))
    fireEvent.click(item(openMenu('Boris'), 'Reactivate'))
    // A second pick before the first one has answered (double click, or the menu reopened).
    fireEvent.click(item(screen.getByRole('menu'), 'Reactivate'))

    const trigger = screen.getByRole('button', { name: 'Actions for Boris' })
    await waitFor(() => expect(trigger).toHaveClass('ant-btn-loading'))
    expect(reactivateUser).toHaveBeenCalledTimes(1)

    finish(user())
    expect(
      await screen.findByText('Boris is active again. They can log in with their existing password.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(trigger).not.toHaveClass('ant-btn-loading'))
  })

  it('reset confirms, then reveals the returned password once with no close button', async () => {
    resetPassword.mockReturnValue(
      ok({ user: user(), temporary_password: 'Zx8Kp3Qw7Rt2Vm9N' }),
    )
    renderActions(user())
    fireEvent.click(item(openMenu('Boris'), 'Reset password'))
    await expectConfirm('Reset password for Boris?')
    await confirmOk('Reset password')

    expect(await screen.findByText('Password reset for Boris')).toBeInTheDocument()
    expect(resetPassword).toHaveBeenCalledWith({ userId: 2 })
    expect(forgetResetResult).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent('Zx8Kp3Qw7Rt2Vm9N')
    expect(screen.getByText(/Boris has been logged out everywhere, and their API tokens are revoked/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: "I've saved the password" })).toBeInTheDocument()
    expect(document.querySelector('.ant-modal-close')).toBeNull()
  })

  it('make lead sends the role and toasts', async () => {
    setUserRole.mockReturnValue(ok(user({ role: 'lead' })))
    renderActions(user())
    fireEvent.click(item(openMenu('Boris'), 'Make lead'))
    await expectConfirm('Make Boris a lead?')
    await confirmOk('Make lead')
    expect(await screen.findByText('Boris is now a lead')).toBeInTheDocument()
    expect(setUserRole).toHaveBeenCalledWith({ userId: 2, roleChangeRequest: { role: 'lead' } })
  })

  describe('Sub-lead toggle (08 D-06, UI-SPEC §3)', () => {
    it('make sub-lead confirms, sends only can_assign and toasts', async () => {
      patchUser.mockReturnValue(ok(user({ can_assign: true })))
      renderActions(user())
      fireEvent.click(item(openMenu('Boris'), 'Make sub-lead'))
      await expectConfirm('Make Boris a sub-lead?')
      const dialog = await screen.findByRole('dialog')
      expect(
        within(dialog).getByText(
          "Sub-leads can assign tickets to anyone, like a lead. They can't manage users, cycles, the roadmap, the ТЗ or meetings.",
        ),
      ).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Make sub-lead' })).not.toHaveClass(
        'ant-btn-dangerous',
      )
      await confirmOk('Make sub-lead')
      expect(await screen.findByText('Boris is now a sub-lead.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledTimes(1)
      expect(patchUser).toHaveBeenCalledWith({ userId: 2, userPatchRequest: { can_assign: true } })
    })

    it('remove sub-lead confirms, sends only can_assign false and toasts, not styled destructive', async () => {
      patchUser.mockReturnValue(ok(user({ can_assign: false })))
      renderActions(user({ can_assign: true }))
      const menu = openMenu('Boris')
      expect(menuItemLabels(menu)).toEqual([
        'GitHub handle',
        'Email and Telegram',
        'Time zone',
        'Copy sign-in link',
        'Reset password',
        'Remove sub-lead',
        'Make lead',
        'Deactivate',
      ])
      fireEvent.click(item(menu, 'Remove sub-lead'))
      await expectConfirm('Remove Boris as a sub-lead?')
      const dialog = await screen.findByRole('dialog')
      expect(
        within(dialog).getByText(
          "They'll only be able to assign or unassign themselves. Tickets already assigned stay as they are.",
        ),
      ).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Remove sub-lead' })).not.toHaveClass(
        'ant-btn-dangerous',
      )
      await confirmOk('Remove sub-lead')
      expect(await screen.findByText('Boris is no longer a sub-lead.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledTimes(1)
      expect(patchUser).toHaveBeenCalledWith({ userId: 2, userPatchRequest: { can_assign: false } })
    })

    it('a lead row never offers the toggle, with or without the flag', () => {
      renderActions(user({ role: 'lead', can_assign: true }), 2)
      const labels = menuItemLabels(openMenu('Boris'))
      expect(labels).not.toContain('Make sub-lead')
      expect(labels).not.toContain('Remove sub-lead')
      expect(labels).toContain('Make member')
    })

    it('your own row never offers the toggle; its list is unchanged', () => {
      renderActions({ ...me, can_assign: true } as User, 2)
      expect(menuItemLabels(openMenu('Lena'))).toEqual([
        'GitHub handle',
        'Email and Telegram',
        'Time zone',
        'Make member',
      ])
    })

    it('a deactivated sub-lead row offers only Reactivate', () => {
      renderActions(user({ is_active: false, can_assign: true }))
      expect(menuItemLabels(openMenu('Boris'))).toEqual(['Reactivate'])
    })

    it('a refused toggle toasts the mapped error and no success', async () => {
      patchUser.mockReturnValue(fail('forbidden', 403))
      renderActions(user())
      fireEvent.click(item(openMenu('Boris'), 'Make sub-lead'))
      await confirmOk('Make sub-lead')
      expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
      expect(screen.queryByText('Boris is now a sub-lead.')).not.toBeInTheDocument()
    })

    it('a system_user refusal toasts its own mapped line', async () => {
      patchUser.mockReturnValue(fail('system_user'))
      renderActions(user({ can_assign: true }))
      fireEvent.click(item(openMenu('Boris'), 'Remove sub-lead'))
      await confirmOk('Remove sub-lead')
      expect(
        await screen.findByText("The GitHub account is built in and can't be changed."),
      ).toBeInTheDocument()
      expect(screen.queryByText('Boris is no longer a sub-lead.')).not.toBeInTheDocument()
    })

    const STAYS = 'They stay a sub-lead, so they can still assign tickets to other people.'

    it('the Make member confirm of a lead with the flag says they stay a sub-lead (D-11)', async () => {
      renderActions(user({ role: 'lead', can_assign: true }), 2)
      fireEvent.click(item(openMenu('Boris'), 'Make member'))
      await expectConfirm('Make Boris a member?')
      const dialog = await screen.findByRole('dialog')
      expect(dialog.textContent).toContain(
        "They'll lose access to user management, cycle planning, labels and posting the team report.",
      )
      expect(dialog.textContent).toContain(STAYS)
    })

    it('the Make member confirm of a lead without the flag does not', async () => {
      renderActions(user({ role: 'lead' }), 2)
      fireEvent.click(item(openMenu('Boris'), 'Make member'))
      await expectConfirm('Make Boris a member?')
      const dialog = await screen.findByRole('dialog')
      expect(dialog.textContent).not.toContain(STAYS)
    })
  })

  it('a server last_lead shows the mapped copy', async () => {
    setUserRole.mockReturnValue(fail('last_lead'))
    renderActions(user({ role: 'lead' }), 2)
    fireEvent.click(item(openMenu('Boris'), 'Make member'))
    await confirmOk('Make member')
    expect(await screen.findByText(LAST_LEAD)).toBeInTheDocument()
  })

  it('deactivate is a danger confirm and toasts', async () => {
    deactivateUser.mockReturnValue(ok(undefined))
    renderActions(user())
    fireEvent.click(item(openMenu('Boris'), 'Deactivate'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Deactivate' })).toHaveClass('ant-btn-dangerous')
    await confirmOk('Deactivate')
    expect(await screen.findByText('Boris is deactivated')).toBeInTheDocument()
    expect(deactivateUser).toHaveBeenCalledWith({ userId: 2 })
  })

  it('self-demotion refetches me, toasts and goes to the dashboard', async () => {
    setUserRole.mockReturnValue(ok(user({ id: 1, role: 'member' })))
    fetchMe.mockReturnValue(ok(user({ id: 1, role: 'member' })))
    renderActions(me, 2)
    fireEvent.click(item(openMenu('Lena'), 'Make member'))
    await expectConfirm('Make yourself a member?')
    await confirmOk('Make me a member')
    expect(await screen.findByText('Dashboard page')).toBeInTheDocument()
    await waitFor(() => expect(fetchMe).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Lena is now a member')).toBeInTheDocument()
    expect(setUserRole).toHaveBeenCalledWith({ userId: 1, roleChangeRequest: { role: 'member' } })
  })

  describe('Copy sign-in link (D-11, U17, U22, U23)', () => {
    const URL_ = 'https://tracker.example/signin/link#lead-made-token'
    const CONFIRM_BODY =
      'Anyone who opens it signs in as Boris, once, within 24 hours. An earlier link you made for them stops working.'

    const wrap = () => document.querySelector('.ant-modal-wrap:not([style*="display: none"])') as HTMLElement

    const openReveal = async (target: User = user({ id: 7 })) => {
      createLoginLink.mockReturnValue(ok({ url: URL_, expires_at: '2026-11-09T19:00:00Z' }))
      renderActions(target, 2, false)
      fireEvent.click(item(openMenu(target.name), 'Copy sign-in link'))
      await expectConfirm(`Create a sign-in link for ${target.name}?`)
      await confirmOk('Create link')
      expect(await screen.findByText(`Sign-in link for ${target.name}`)).toBeInTheDocument()
      return screen.getByText(`Sign-in link for ${target.name}`).closest('.ant-modal') as HTMLElement
    }

    it('confirms with the D-11 copy, Create link and Not now', async () => {
      renderActions(user())
      fireEvent.click(item(openMenu('Boris'), 'Copy sign-in link'))
      await expectConfirm('Create a sign-in link for Boris?')
      const dialog = await screen.findByRole('dialog')
      expect(within(dialog).getByText(CONFIRM_BODY)).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Create link' })).toBeInTheDocument()
      fireEvent.click(within(dialog).getByRole('button', { name: 'Not now' }))
      expect(createLoginLink).not.toHaveBeenCalled()
    })

    it('Create link asks for the link, then reveals the URL once with Copy link', async () => {
      const modal = await openReveal()
      expect(createLoginLink).toHaveBeenCalledWith({ userId: 7 })
      // The URL is read once and dropped from the mutation cache.
      expect(forgetResetResult).toHaveBeenCalledTimes(1)
      expect(within(modal).getByLabelText('Sign-in link')).toHaveTextContent(URL_)
      expect(within(modal).getByText("Copy this link now. It's shown only once.")).toBeInTheDocument()
      expect(
        within(modal).getByText('Works once, for 24 hours. Send it to Boris privately.'),
      ).toBeInTheDocument()
      expect(within(modal).getByRole('button', { name: /Copy link/ })).toBeInTheDocument()
      expect(within(modal).getByRole('button', { name: "I've copied the link" })).toHaveClass(
        'ant-btn-primary',
      )
    })

    it('has no close icon, and neither Esc nor a mask click closes it', async () => {
      const onDone = vi.fn()
      const afterClose = vi.fn()
      // The reveal's own contract, mounted directly with an owner that would close it on any
      // exit, so only the footer button may end it.
      const Owner = () => {
        const [open, setOpen] = useState(true)
        return (
          <SignInLinkReveal
            open={open}
            link={{ name: 'Boris', url: URL_ }}
            onDone={() => {
              onDone()
              setOpen(false)
            }}
            afterClose={afterClose}
          />
        )
      }
      render(
        <ConfigProvider theme={{ token: { motion: false } }}>
          <App>
            <Owner />
          </App>
        </ConfigProvider>,
      )
      expect(await screen.findByText('Sign-in link for Boris')).toBeInTheDocument()
      expect(document.querySelector('.ant-modal-close')).toBeNull()
      fireEvent.keyDown(window, { key: 'Escape' })
      fireEvent.mouseDown(wrap())
      fireEvent.click(wrap())
      await new Promise((r) => setTimeout(r, 50))
      expect(onDone).not.toHaveBeenCalled()
      expect(screen.getByLabelText('Sign-in link')).toHaveTextContent(URL_)
      fireEvent.click(screen.getByRole('button', { name: "I've copied the link" }))
      await waitFor(() => expect(afterClose).toHaveBeenCalledTimes(1))
      expect(onDone).toHaveBeenCalledTimes(1)
    })

    it("I've copied the link closes it and drops the URL", async () => {
      await openReveal()
      fireEvent.click(screen.getByRole('button', { name: "I've copied the link" }))
      await waitFor(() => expect(screen.queryByText(URL_)).not.toBeInTheDocument())
      await waitFor(() => expect(screen.queryByText('Sign-in link for Boris')).not.toBeInTheDocument())
    })

    it('is absent on your own row', () => {
      renderActions(me, 2)
      expect(menuItemLabels(openMenu('Lena'))).not.toContain('Copy sign-in link')
    })

    it('is absent on a deactivated row', () => {
      renderActions(user({ is_active: false }))
      expect(menuItemLabels(openMenu('Boris'))).not.toContain('Copy sign-in link')
    })

    it.each([
      ['account_deactivated', 409, 'This account is deactivated. Reactivate it first.'],
      ['system_user', 409, "The GitHub account is built in and can't be changed."],
      ['forbidden', 403, 'Only a lead can do that.'],
    ])('a server %s is a toast and no reveal', async (code, status, copy) => {
      createLoginLink.mockReturnValue(fail(code, status))
      renderActions(user())
      fireEvent.click(item(openMenu('Boris'), 'Copy sign-in link'))
      await confirmOk('Create link')
      expect(await screen.findByText(copy)).toBeInTheDocument()
      expect(screen.queryByText('Sign-in link for Boris')).not.toBeInTheDocument()
    })

    it('a name with markup renders as text in the confirm and the reveal title (T-05.1-53)', async () => {
      const evil = '<img src=x onerror=alert(1)>'
      await openReveal(user({ id: 7, name: evil }))
      expect(screen.getByText(`Sign-in link for ${evil}`)).toBeInTheDocument()
      expect(document.querySelector('img[src="x"]')).toBeNull()
    })
  })

  describe('Email and Telegram modal (D-02, D-03, U24)', () => {
    const EMAIL_EXTRA =
      "Saved as unconfirmed, and no email is sent now. It's confirmed the first time they sign in with an email link."
    const TELEGRAM_EXTRA = 'Their Telegram username. A leading @ is fine.'
    const onClose = vi.fn()

    const boris = (over: Partial<User> = {}) =>
      user({ email: 'boris@example.com', email_verified: false, telegram_handle: 'boris_tg', ...over })

    // The modal's own contract, rendered directly so open/close is read from onClose.
    const openContacts = async (target: User, isSelf = false) => {
      render(
        <App>
          <ContactDetailsModal user={target} isSelf={isSelf} open onClose={onClose} />
        </App>,
      )
      expect(await screen.findByText(`Email and Telegram for ${target.name}`)).toBeInTheDocument()
      return screen.getByRole('dialog')
    }

    const type = (dialog: HTMLElement, label: string, value: string) =>
      fireEvent.change(within(dialog).getByLabelText(label), { target: { value } })

    const save = (dialog: HTMLElement) =>
      fireEvent.click(within(dialog).getByRole('button', { name: 'Save contact details' }))

    it('the menu item opens the modal for that user, the lead included', async () => {
      renderActions(me, 2)
      fireEvent.click(item(openMenu('Lena'), 'Email and Telegram'))
      expect(await screen.findByText('Email and Telegram for Lena')).toBeInTheDocument()
    })

    it('is absent on a deactivated row', () => {
      renderActions(user({ is_active: false }))
      expect(menuItemLabels(openMenu('Boris'))).not.toContain('Email and Telegram')
    })

    it('opens pre-filled, with both optional fields, their extras and the footer', async () => {
      const dialog = await openContacts(boris())
      expect(within(dialog).getByLabelText('Email (optional)')).toHaveValue('boris@example.com')
      expect(within(dialog).getByLabelText('Telegram (optional)')).toHaveValue('boris_tg')
      expect(within(dialog).getByText(EMAIL_EXTRA)).toBeInTheDocument()
      expect(within(dialog).getByText(TELEGRAM_EXTRA)).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Save contact details' })).toHaveClass(
        'ant-btn-primary',
      )
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
    })

    it('sends only the changed field and toasts', async () => {
      patchUser.mockReturnValue(ok(boris({ telegram_handle: 'new_handle' })))
      const dialog = await openContacts(boris())
      type(dialog, 'Telegram (optional)', ' @new_handle ')
      save(dialog)
      expect(await screen.findByText('Contact details saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({
        userId: 2,
        userPatchRequest: { telegram_handle: 'new_handle' },
      })
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    })

    it('emptied fields send null, which clears them', async () => {
      patchUser.mockReturnValue(ok(boris({ email: null, telegram_handle: null })))
      const dialog = await openContacts(boris())
      type(dialog, 'Email (optional)', '  ')
      type(dialog, 'Telegram (optional)', '')
      save(dialog)
      expect(await screen.findByText('Contact details saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({
        userId: 2,
        userPatchRequest: { email: null, telegram_handle: null },
      })
    })

    it("a teammate's new email needs no password", async () => {
      patchUser.mockReturnValue(ok(boris({ email: 'new@example.com' })))
      const dialog = await openContacts(boris())
      type(dialog, 'Email (optional)', 'new@example.com')
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
      save(dialog)
      await waitFor(() =>
        expect(patchUser).toHaveBeenCalledWith({
          userId: 2,
          userPatchRequest: { email: 'new@example.com' },
        }),
      )
    })

    it.each([
      ['not-an-email', 'Email (optional)', 'Enter a valid email address, like ivan@example.com.'],
      ['@abc', 'Telegram (optional)', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ])('refuses %j on the client under its field', async (value, label, copy) => {
      const dialog = await openContacts(boris())
      type(dialog, label, value)
      save(dialog)
      expect(await within(dialog).findByText(copy)).toBeInTheDocument()
      expect(patchUser).not.toHaveBeenCalled()
    })

    it.each([
      ['email_taken', 409, 'Email (optional)', 'Another account already uses this email.'],
      ['email_invalid', 422, 'Email (optional)', 'Enter a valid email address, like ivan@example.com.'],
      ['telegram_taken', 409, 'Telegram (optional)', 'Another account already uses this Telegram username.'],
      ['telegram_invalid', 422, 'Telegram (optional)', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ])('a server %s lands under its field, not a toast', async (code, status, label, copy) => {
      patchUser.mockReturnValue(fail(code, status))
      const dialog = await openContacts(boris())
      type(dialog, 'Email (optional)', 'other@example.com')
      type(dialog, 'Telegram (optional)', 'other_tg')
      save(dialog)
      const message = await within(dialog).findByText(copy)
      const field = within(dialog).getByLabelText(label).closest('.ant-form-item') as HTMLElement
      expect(field).toContainElement(message)
      expect(onClose).not.toHaveBeenCalled()
    })

    it('any other server error is the mapped toast and the modal stays open', async () => {
      patchUser.mockReturnValue(fail('forbidden', 403))
      const dialog = await openContacts(boris())
      type(dialog, 'Telegram (optional)', 'other_tg')
      save(dialog)
      expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
      expect(onClose).not.toHaveBeenCalled()
    })

    it('on your own row a different email asks for the current password and sends it (D-03)', async () => {
      patchUser.mockReturnValue(ok({ ...me, email: 'lena@new.example' }))
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
      type(dialog, 'Email (optional)', 'lena@new.example')
      const password = await within(dialog).findByLabelText('Current password')
      expect(within(dialog).getByText('Needed to change your email.')).toBeInTheDocument()
      save(dialog)
      expect(await within(dialog).findByText('Enter your current password.')).toBeInTheDocument()
      expect(patchUser).not.toHaveBeenCalled()
      fireEvent.change(password, { target: { value: 'my-current-pw' } })
      save(dialog)
      await waitFor(() =>
        expect(patchUser).toHaveBeenCalledWith({
          userId: 1,
          userPatchRequest: { email: 'lena@new.example', current_password: 'my-current-pw' },
        }),
      )
    })

    it('on your own row the email extra and the toast say a confirmation link is sent', async () => {
      patchUser.mockReturnValue(ok({ ...me, email: 'lena@new.example' }))
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      expect(within(dialog).queryByText(EMAIL_EXTRA)).toBeNull()
      expect(within(dialog).getByText('A new address gets a confirmation link by email.')).toBeInTheDocument()
      type(dialog, 'Email (optional)', 'lena@new.example')
      fireEvent.change(await within(dialog).findByLabelText('Current password'), {
        target: { value: 'my-current-pw' },
      })
      save(dialog)
      expect(
        await screen.findByText('Contact details saved. Check lena@new.example to confirm your new address.'),
      ).toBeInTheDocument()
      expect(screen.queryByText('Contact details saved for Lena.')).toBeNull()
    })

    it('on your own row a Telegram-only change keeps the plain toast', async () => {
      patchUser.mockReturnValue(ok({ ...me, telegram_handle: 'lena_tg' }))
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      type(dialog, 'Telegram (optional)', 'lena_tg')
      save(dialog)
      expect(await screen.findByText('Contact details saved for Lena.')).toBeInTheDocument()
    })

    it('on your own row a letter-case change of the email asks for no password', async () => {
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      type(dialog, 'Email (optional)', 'Lena@Example.com')
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
    })

    it('inside the fresh-link window your own email change needs no password (D-10)', async () => {
      linkSession = { until: new Date(Date.now() + 60_000) }
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      type(dialog, 'Email (optional)', 'lena@new.example')
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
    })

    it('when the server closed the window first, your own row brings Current password back with the session-ended line', async () => {
      linkSession = { until: new Date(Date.now() + 60_000) }
      patchUser.mockReturnValueOnce(fail('invalid_current_password', 400))
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      type(dialog, 'Email (optional)', 'lena@new.example')
      expect(within(dialog).queryByLabelText('Current password')).not.toBeInTheDocument()
      save(dialog)

      const line = await within(dialog).findByText(
        'Your sign-in link session ended. Enter your current password, or sign in by email link again.',
      )
      const field = within(dialog).getByLabelText('Current password').closest('.ant-form-item') as HTMLElement
      expect(field).toContainElement(line)
      expect(screen.queryByText('That password is incorrect.')).toBeNull()
      expect(onClose).not.toHaveBeenCalled()

      // The next save sends the password the person typed.
      patchUser.mockReturnValueOnce(ok({ ...me, email: 'lena@new.example' }))
      fireEvent.change(within(dialog).getByLabelText('Current password'), {
        target: { value: 'my-current-pw' },
      })
      save(dialog)
      await waitFor(() =>
        expect(patchUser).toHaveBeenLastCalledWith({
          userId: 1,
          userPatchRequest: { email: 'lena@new.example', current_password: 'my-current-pw' },
        }),
      )
    })

    it('a wrong current password shows under its field', async () => {
      patchUser.mockReturnValue(fail('invalid_current_password', 400))
      const dialog = await openContacts({ ...me, email: 'lena@example.com' }, true)
      type(dialog, 'Email (optional)', 'lena@new.example')
      fireEvent.change(await within(dialog).findByLabelText('Current password'), {
        target: { value: 'wrong-pw' },
      })
      save(dialog)
      const message = await within(dialog).findByText('That password is incorrect.')
      const field = within(dialog).getByLabelText('Current password').closest('.ant-form-item') as HTMLElement
      expect(field).toContainElement(message)
      expect(onClose).not.toHaveBeenCalled()
    })

    it('a double save (Enter and a click, during validation and during the request) sends one PATCH', async () => {
      let release: (v: unknown) => void = () => {}
      patchUser.mockReturnValue({
        unwrap: () => new Promise((resolve) => (release = resolve)),
        reset: forgetResetResult,
      })
      const dialog = await openContacts(boris())
      type(dialog, 'Telegram (optional)', 'other_tg')
      fireEvent.keyDown(within(dialog).getByLabelText('Telegram (optional)'), { key: 'Enter' })
      save(dialog)
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      save(dialog)
      await new Promise((r) => setTimeout(r, 30))
      expect(patchUser).toHaveBeenCalledTimes(1)
      release(boris({ telegram_handle: 'other_tg' }))
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
      expect(patchUser).toHaveBeenCalledTimes(1)
    })

    it('Close without saving closes with no request', async () => {
      const dialog = await openContacts(boris())
      type(dialog, 'Telegram (optional)', 'other_tg')
      fireEvent.click(within(dialog).getByRole('button', { name: 'Close without saving' }))
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
      expect(patchUser).not.toHaveBeenCalled()
    })

    it('Esc closes it while idle', async () => {
      await openContacts(boris())
      fireEvent.keyDown(window, { key: 'Escape' })
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    })

    it('while the save is in flight Esc does not close and the buttons are locked', async () => {
      patchLoading = true
      const dialog = await openContacts(boris())
      expect(document.querySelector('.ant-modal-close')).toBeNull()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeDisabled()
      fireEvent.keyDown(window, { key: 'Escape' })
      await new Promise((r) => setTimeout(r, 20))
      expect(onClose).not.toHaveBeenCalled()
    })

    it('a name with markup renders as text in the title (T-05.1-53)', async () => {
      const evil = '<img src=x onerror=alert(1)>'
      await openContacts(boris({ name: evil }))
      expect(screen.getByText(`Email and Telegram for ${evil}`)).toBeInTheDocument()
      expect(document.querySelector('img[src="x"]')).toBeNull()
    })
  })

  describe('Time zone modal (D-03, U42, Interaction Contract 10)', () => {
    const onlyIfOpen = (title: string) => screen.queryByText(title)
    // Opened from the row menu with motion off, so a close is immediate (see renderActions).
    const openZone = async (target: User) => {
      renderActions(target, 2, false)
      const menu = openMenu(target.name)
      expect(menuItemLabels(menu)).toContain('Time zone')
      fireEvent.click(item(menu, 'Time zone'))
      expect(await screen.findByText(`Time zone for ${target.name}`)).toBeInTheDocument()
      return screen.getByText(`Time zone for ${target.name}`).closest('.ant-modal') as HTMLElement
    }
    const zoneItem = (dialog: HTMLElement) =>
      within(dialog).getByLabelText('Time zone').closest('.ant-form-item') as HTMLElement
    // The Select's shown value (its selection's title); the live region repeats it for screen readers.
    const shownZone = (dialog: HTMLElement) =>
      zoneItem(dialog).querySelector('.ant-select-content')?.getAttribute('title') ?? null
    const pickZone = async (dialog: HTMLElement, label: string) => {
      fireEvent.mouseDown(within(dialog).getByLabelText('Time zone'))
      let option: Element | undefined
      await waitFor(() => {
        option = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
          (o) => o.textContent === label,
        )
        expect(option).toBeDefined()
      })
      fireEvent.click(option as HTMLElement)
      await waitFor(() => expect(shownZone(dialog)).toBe(label))
    }
    const save = (dialog: HTMLElement) =>
      fireEvent.click(within(dialog).getByRole('button', { name: 'Save time zone' }))
    // Esc is read straight off the modal (as for Email and Telegram): opened from the row menu,
    // jsdom's portal stack never hands Esc to any modal, so a menu-opened Esc check would be vacuous.
    const onClose = vi.fn()
    const renderZoneModal = async (target: User) => {
      render(
        <App>
          <TimeZoneModal user={target} open onClose={onClose} />
        </App>,
      )
      expect(await screen.findByText(`Time zone for ${target.name}`)).toBeInTheDocument()
      return screen.getByText(`Time zone for ${target.name}`).closest('.ant-modal') as HTMLElement
    }
    const onNewYork = () => user({ timezone: 'America/New_York', timezone_is_default: false })
    const onDefault = () => user({ timezone: 'Europe/Moscow', timezone_is_default: true })

    beforeEach(() => {
      zoneList = { data: ZONE_FIXTURE, isLoading: false, isError: false }
      mockBrowser('Europe/Moscow')
    })
    afterEach(() => {
      vi.restoreAllMocks()
    })

    it('the lead\'s own row opens it too, titled for the lead', async () => {
      await openZone({ ...me, timezone: 'Europe/Moscow', timezone_is_default: true })
      expect(screen.getByText('Time zone for Lena')).toBeInTheDocument()
    })

    it('is absent on a deactivated row', () => {
      renderActions(user({ is_active: false }))
      expect(menuItemLabels(openMenu('Boris'))).not.toContain('Time zone')
    })

    it('opens on the saved zone, with the Select focused, the extra, the now-there line and the footer', async () => {
      const dialog = await openZone(onNewYork())
      await waitFor(() => expect(shownZone(dialog)).toMatch(/^America\/New_York \(UTC-[45]\)$/))
      await waitFor(() => expect(within(dialog).getByLabelText('Time zone')).toHaveFocus())
      expect(
        within(zoneItem(dialog)).getByText(
          "Boris's meeting times and reminders use this zone. Team deadlines stay on Moscow time.",
        ),
      ).toBeInTheDocument()
      expect(within(zoneItem(dialog)).getByText(/^It's \d{2}:\d{2} there now\.$/)).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Save time zone' })).toHaveClass('ant-btn-primary')
    })

    it('a user on the default opens empty, with the team default placeholder', async () => {
      const dialog = await openZone(onDefault())
      expect(shownZone(dialog)).toBeNull()
      expect(within(zoneItem(dialog)).getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
    })

    it('names the team zone from the server, never a literal (U8): a team on Yekaterinburg', async () => {
      zoneList = { data: { ...ZONE_FIXTURE, team_timezone: 'Asia/Yekaterinburg' }, isLoading: false, isError: false }
      const dialog = await openZone(user({ timezone: 'Asia/Yekaterinburg', timezone_is_default: true }))
      expect(
        within(zoneItem(dialog)).getByText(
          "Boris's meeting times and reminders use this zone. Team deadlines stay on Yekaterinburg time.",
        ),
      ).toBeInTheDocument()
      expect(within(zoneItem(dialog)).getByText('Team default: Asia/Yekaterinburg (UTC+5)')).toBeInTheDocument()
    })

    it('picking Asia/Kolkata and saving sends exactly {timezone}, toasts and closes', async () => {
      patchUser.mockReturnValue(ok(user({ timezone: 'Asia/Kolkata', timezone_is_default: false })))
      const dialog = await openZone(onDefault())
      await pickZone(dialog, 'Asia/Kolkata (UTC+5:30)')
      save(dialog)
      expect(await screen.findByText('Time zone saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledTimes(1)
      expect(patchUser).toHaveBeenCalledWith({ userId: 2, userPatchRequest: { timezone: 'Asia/Kolkata' } })
      await waitFor(() => expect(onlyIfOpen('Time zone for Boris')).toBeNull())
    })

    it('clearing a saved zone sends timezone null (the team default)', async () => {
      patchUser.mockReturnValue(ok(onDefault()))
      const dialog = await openZone(onNewYork())
      await waitFor(() => expect(shownZone(dialog)).not.toBeNull())
      fireEvent.mouseDown(zoneItem(dialog).querySelector('.ant-select-clear') as HTMLElement)
      await waitFor(() => expect(shownZone(dialog)).toBeNull())
      save(dialog)
      expect(await screen.findByText('Time zone saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({ userId: 2, userPatchRequest: { timezone: null } })
    })

    it('Save time zone with nothing changed closes with no request and no toast', async () => {
      const dialog = await openZone(onNewYork())
      save(dialog)
      await waitFor(() => expect(onlyIfOpen('Time zone for Boris')).toBeNull())
      expect(patchUser).not.toHaveBeenCalled()
      expect(screen.queryByText('Time zone saved for Boris.')).toBeNull()
    })

    it('Close without saving closes with nothing sent', async () => {
      const dialog = await openZone(onDefault())
      await pickZone(dialog, 'Asia/Kolkata (UTC+5:30)')
      fireEvent.click(within(dialog).getByRole('button', { name: 'Close without saving' }))
      await waitFor(() => expect(onlyIfOpen('Time zone for Boris')).toBeNull())
      expect(patchUser).not.toHaveBeenCalled()
    })

    it('a 422 invalid_timezone shows under the field, not a toast, and the modal stays open', async () => {
      patchUser.mockReturnValue(fail('invalid_timezone', 422))
      const dialog = await openZone(onDefault())
      await pickZone(dialog, 'Asia/Kolkata (UTC+5:30)')
      save(dialog)
      const line = await within(dialog).findByText('Pick a time zone from the list.')
      expect(zoneItem(dialog)).toContainElement(line)
      expect(document.querySelector('.ant-message')?.textContent ?? '').not.toContain('Pick a time zone')
      expect(screen.getByText('Time zone for Boris')).toBeInTheDocument()
    })

    it('a 403 is the forbidden toast and the modal stays open', async () => {
      patchUser.mockReturnValue(fail('forbidden', 403))
      const dialog = await openZone(onDefault())
      await pickZone(dialog, 'Asia/Kolkata (UTC+5:30)')
      save(dialog)
      expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
      expect(screen.getByText('Time zone for Boris')).toBeInTheDocument()
    })

    it('a second click while the request is in flight sends nothing more', async () => {
      let release: (v: unknown) => void = () => {}
      patchUser.mockReturnValue({
        unwrap: () => new Promise((resolve) => (release = resolve)),
        reset: forgetResetResult,
      })
      const dialog = await openZone(onDefault())
      await pickZone(dialog, 'Asia/Kolkata (UTC+5:30)')
      save(dialog)
      await waitFor(() => expect(patchUser).toHaveBeenCalledTimes(1))
      save(dialog)
      await new Promise((r) => setTimeout(r, 30))
      expect(patchUser).toHaveBeenCalledTimes(1)
      release(user({ timezone: 'Asia/Kolkata', timezone_is_default: false }))
      expect(await screen.findByText('Time zone saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledTimes(1)
    })

    it('while the save is in flight Esc does not close it and Close without saving is locked', async () => {
      patchLoading = true
      const dialog = await renderZoneModal(onDefault())
      expect(dialog.querySelector('.ant-modal-close')).toBeNull()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeDisabled()
      fireEvent.keyDown(window, { key: 'Escape' })
      await new Promise((r) => setTimeout(r, 20))
      expect(onClose).not.toHaveBeenCalled()
    })

    it('Esc closes it while idle', async () => {
      await renderZoneModal(onDefault())
      fireEvent.keyDown(window, { key: 'Escape' })
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    })
  })

  describe('GitHub handle modal', () => {
    const HANDLE_INVALID =
      'GitHub handles use letters, numbers and single dashes, up to 39 characters.'
    const CLEARING_NOTE =
      'Clearing it stops crediting their GitHub work to them. Past activity keeps its author.'

    const onClose = vi.fn()

    // The modal's own contract, rendered directly so open/close is read from onClose (AntD's
    // motion leaves jsdom visibility meaningless). The menu path is covered just below.
    const openHandle = async (target: User) => {
      render(
        <App>
          <GitHubHandleModal user={target} open onClose={onClose} />
        </App>,
      )
      expect(await screen.findByText(`GitHub handle for ${target.name}`)).toBeInTheDocument()
      return screen.getByRole('dialog')
    }

    it('the GitHub handle menu item opens the modal for that user', async () => {
      renderActions(user({ github_login: 'boris-gh' }))
      fireEvent.click(item(openMenu('Boris'), 'GitHub handle'))
      expect(await screen.findByText('GitHub handle for Boris')).toBeInTheDocument()
      expect(screen.getByLabelText('GitHub handle')).toHaveValue('boris-gh')
    })

    const typeHandle = (dialog: HTMLElement, value: string) =>
      fireEvent.change(within(dialog).getByLabelText('GitHub handle'), { target: { value } })

    const save = (dialog: HTMLElement) =>
      fireEvent.click(within(dialog).getByRole('button', { name: 'Save GitHub handle' }))

    it('opens pre-filled with the current handle and the clearing note', async () => {
      const dialog = await openHandle(user({ github_login: 'boris-gh' }))
      expect(within(dialog).getByLabelText('GitHub handle')).toHaveValue('boris-gh')
      expect(within(dialog).getByText(CLEARING_NOTE)).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeInTheDocument()
      expect(within(dialog).getByRole('button', { name: 'Save GitHub handle' })).toHaveClass(
        'ant-btn-primary',
      )
    })

    it('with no handle the field is empty and there is no clearing note', async () => {
      const dialog = await openHandle(user())
      expect(within(dialog).getByLabelText('GitHub handle')).toHaveValue('')
      expect(within(dialog).queryByText(CLEARING_NOTE)).not.toBeInTheDocument()
      expect(within(dialog).getByPlaceholderText('ivan-dev')).toBeInTheDocument()
    })

    it('strips a leading @ and spaces, sends the handle and toasts (U16)', async () => {
      patchUser.mockReturnValue(ok(user({ github_login: 'Ivan-Dev' })))
      const dialog = await openHandle(user())
      typeHandle(dialog, ' @Ivan-Dev ')
      save(dialog)
      expect(await screen.findByText('GitHub handle saved for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({
        userId: 2,
        userPatchRequest: { github_login: 'Ivan-Dev' },
      })
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    })

    it.each(['-a', 'a--b', 'a'.repeat(40), 'a_b', 'a-'])(
      'refuses %s on the client with the field error',
      async (value) => {
        const dialog = await openHandle(user())
        typeHandle(dialog, value)
        save(dialog)
        expect(await within(dialog).findByText(HANDLE_INVALID)).toBeInTheDocument()
        expect(patchUser).not.toHaveBeenCalled()
      },
    )

    it('accepts 39 characters', async () => {
      patchUser.mockReturnValue(ok(user({ github_login: 'a'.repeat(39) })))
      const dialog = await openHandle(user())
      typeHandle(dialog, 'a'.repeat(39))
      save(dialog)
      await waitFor(() =>
        expect(patchUser).toHaveBeenCalledWith({
          userId: 2,
          userPatchRequest: { github_login: 'a'.repeat(39) },
        }),
      )
    })

    it('clearing the field sends null and toasts the removal', async () => {
      patchUser.mockReturnValue(ok(user({ github_login: null })))
      const dialog = await openHandle(user({ github_login: 'boris-gh' }))
      typeHandle(dialog, '  ')
      save(dialog)
      expect(await screen.findByText('GitHub handle removed for Boris.')).toBeInTheDocument()
      expect(patchUser).toHaveBeenCalledWith({ userId: 2, userPatchRequest: { github_login: null } })
    })

    it.each([
      ['github_login_taken', 409, 'Another account already has this GitHub handle.'],
      ['github_login_invalid', 422, HANDLE_INVALID],
    ])('a server %s lands as a field error, not a toast', async (code, status, copy) => {
      patchUser.mockReturnValue(fail(code, status))
      const dialog = await openHandle(user())
      typeHandle(dialog, 'taken-one')
      save(dialog)
      expect(await within(dialog).findByText(copy)).toBeInTheDocument()
      expect(document.querySelector('.ant-message')?.textContent ?? '').not.toContain(copy)
      expect(onClose).not.toHaveBeenCalled()
    })

    it('any other server error is the mapped toast and the modal stays open', async () => {
      patchUser.mockReturnValue(fail('forbidden', 403))
      const dialog = await openHandle(user())
      typeHandle(dialog, 'boris-gh')
      save(dialog)
      expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
      expect(onClose).not.toHaveBeenCalled()
    })

    it('Close without saving closes with no request', async () => {
      const dialog = await openHandle(user())
      typeHandle(dialog, 'boris-gh')
      fireEvent.click(within(dialog).getByRole('button', { name: 'Close without saving' }))
      await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
      expect(patchUser).not.toHaveBeenCalled()
    })

    it('while the save is in flight Esc does not close and the buttons are locked', async () => {
      patchLoading = true
      const dialog = await openHandle(user())
      expect(document.querySelector('.ant-modal-close')).toBeNull()
      expect(within(dialog).getByRole('button', { name: 'Close without saving' })).toBeDisabled()
      fireEvent.keyDown(dialog, { key: 'Escape' })
      expect(onClose).not.toHaveBeenCalled()
    })

    describe('org invite (U17)', () => {
      const ORG = 'ulbi-project-group-12'
      const INVITE_LABEL = `Send an invite to ${ORG} on GitHub`
      const NO_TOKEN = 'Org invites need a GitHub token on the server. Invite them on GitHub instead.'

      const withToken = (token_configured = true) => {
        statusState = { data: { token_configured, org: ORG }, isLoading: false }
      }

      it('while the GitHub status loads there is neither the checkbox nor the no-token line', async () => {
        const dialog = await openHandle(user())
        typeHandle(dialog, 'ivan-dev')
        expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument()
        expect(within(dialog).queryByText(NO_TOKEN)).not.toBeInTheDocument()
      })

      it('with a token the unchecked checkbox shows only once the field holds a valid handle', async () => {
        withToken()
        const dialog = await openHandle(user())
        expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument()
        typeHandle(dialog, '@ivan-dev')
        expect(await within(dialog).findByLabelText(INVITE_LABEL)).not.toBeChecked()
        typeHandle(dialog, 'a--b')
        await waitFor(() =>
          expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument(),
        )
        expect(within(dialog).queryByText(NO_TOKEN)).not.toBeInTheDocument()
      })

      it('without a token the no-token line replaces the checkbox', async () => {
        withToken(false)
        const dialog = await openHandle(user())
        typeHandle(dialog, 'ivan-dev')
        expect(await within(dialog).findByText(NO_TOKEN)).toBeInTheDocument()
        expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument()
      })

      it('an unticked checkbox sends no send_invite and closes with the toast', async () => {
        withToken()
        patchUser.mockReturnValue(ok({ ...user({ github_login: 'ivan-dev' }), invite: null }))
        const dialog = await openHandle(user())
        typeHandle(dialog, 'ivan-dev')
        await within(dialog).findByLabelText(INVITE_LABEL)
        save(dialog)
        expect(await screen.findByText('GitHub handle saved for Boris.')).toBeInTheDocument()
        expect(patchUser).toHaveBeenCalledWith({
          userId: 2,
          userPatchRequest: { github_login: 'ivan-dev' },
        })
        expect(onClose).toHaveBeenCalledTimes(1)
      })

      const saveWithInvite = async (invite: { status: string; reason?: string | null }) => {
        withToken()
        patchUser.mockReturnValue(ok({ ...user({ github_login: 'ivan-dev' }), invite }))
        const dialog = await openHandle(user())
        typeHandle(dialog, 'ivan-dev')
        fireEvent.click(await within(dialog).findByLabelText(INVITE_LABEL))
        save(dialog)
        await waitFor(() =>
          expect(patchUser).toHaveBeenCalledWith({
            userId: 2,
            userPatchRequest: { github_login: 'ivan-dev', send_invite: true },
          }),
        )
        return dialog
      }

      it.each([
        [{ status: 'invited' }, 'success', `Handle saved. An invite to ${ORG} is on its way to @ivan-dev.`],
        [{ status: 'already_member' }, 'info', `Handle saved. @ivan-dev is already in ${ORG}.`],
        [
          { status: 'failed', reason: 'user_not_found' },
          'warning',
          "Handle saved, but the invite didn't go through: GitHub has no user @ivan-dev. You can invite them on GitHub instead.",
        ],
        [
          { status: 'failed', reason: 'forbidden' },
          'warning',
          "Handle saved, but the invite didn't go through: the server's GitHub token isn't allowed to send org invites. You can invite them on GitHub instead.",
        ],
        [
          { status: 'failed', reason: 'rate_limited' },
          'warning',
          "Handle saved, but the invite didn't go through: GitHub is rate-limiting the tracker, try again later. You can invite them on GitHub instead.",
        ],
        [
          { status: 'failed', reason: 'other' },
          'warning',
          "Handle saved, but the invite didn't go through: GitHub didn't accept the invite. You can invite them on GitHub instead.",
        ],
      ])('outcome %o shows an inline %s Alert and the footer becomes Close', async (invite, type, copy) => {
        const dialog = await saveWithInvite(invite)
        const text = await within(dialog).findByText(copy)
        expect(text.closest('.ant-alert')).toHaveClass(`ant-alert-${type}`)
        expect(within(dialog).queryByRole('button', { name: 'Save GitHub handle' })).not.toBeInTheDocument()
        expect(within(dialog).queryByRole('button', { name: 'Close without saving' })).not.toBeInTheDocument()
        // The handle is saved in all three cases, so no error toast; the Alert is the outcome.
        expect(onClose).not.toHaveBeenCalled()
        // The footer's Close (the header X is also labelled Close).
        const footer = dialog.querySelector('.ant-modal-footer') as HTMLElement
        expect(within(footer).getAllByRole('button').map((b) => b.textContent)).toEqual(['Close'])
        fireEvent.click(within(footer).getByRole('button', { name: 'Close' }))
        expect(onClose).toHaveBeenCalledTimes(1)
      })
    })
  })
})
