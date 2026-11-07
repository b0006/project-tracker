import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { User } from '@/entities/User'
import { UserAdminActions } from './UserAdminActions'

const resetPassword = vi.fn()
const forgetResetResult = vi.fn()
const setUserRole = vi.fn()
const deactivateUser = vi.fn()
const reactivateUser = vi.fn()
const fetchMe = vi.fn()

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  useResetPasswordMutation: () => [resetPassword],
  useSetUserRoleMutation: () => [setUserRole],
  useDeactivateUserMutation: () => [deactivateUser],
  useReactivateUserMutation: () => [reactivateUser],
  useLazyMeQuery: () => [fetchMe],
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

const renderActions = (target: User, activeLeadCount = 2) =>
  render(
    <MemoryRouter initialEntries={['/users']}>
      <App>
        <Routes>
          <Route
            path="/users"
            element={<UserAdminActions user={target} me={me} activeLeadCount={activeLeadCount} />}
          />
          <Route path="/dashboard" element={<div>Dashboard page</div>} />
        </Routes>
      </App>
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
  })

  it('an active teammate gets Reset password, Make lead and Deactivate', () => {
    renderActions(user())
    expect(menuItemLabels(openMenu('Boris'))).toEqual(['Reset password', 'Make lead', 'Deactivate'])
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

  it('your own row offers only Make member', () => {
    renderActions(me, 2)
    expect(menuItemLabels(openMenu('Lena'))).toEqual(['Make member'])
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
})
