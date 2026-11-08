import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { User } from '@/entities/User'
import { GitHubHandleModal } from './GitHubHandleModal'
import { UserAdminActions } from './UserAdminActions'

const resetPassword = vi.fn()
const forgetResetResult = vi.fn()
const setUserRole = vi.fn()
const deactivateUser = vi.fn()
const reactivateUser = vi.fn()
const fetchMe = vi.fn()
const patchUser = vi.fn()
let patchLoading = false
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
  usePatchUserMutation: () => [patchUser, { isLoading: patchLoading }],
}))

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

const renderActions = (target: User, activeLeadCount = 2) =>
  render(
    <MemoryRouter initialEntries={['/users']}>
      <App>
        <Routes>
          <Route
            path="/users"
            element={<UserAdminActions user={target} me={me} activeLeadCount={activeLeadCount} />}
          />
          <Route path="/" element={<div>Dashboard page</div>} />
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
    patchLoading = false
    statusState = { isLoading: true }
  })

  it('an active teammate gets GitHub handle, Reset password, Make lead and Deactivate', () => {
    renderActions(user())
    expect(menuItemLabels(openMenu('Boris'))).toEqual([
      'GitHub handle',
      'Reset password',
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

  it('your own row offers GitHub handle and Make member (U15: the lead too)', () => {
    renderActions(me, 2)
    expect(menuItemLabels(openMenu('Lena'))).toEqual(['GitHub handle', 'Make member'])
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
