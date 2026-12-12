import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ChangePasswordForm } from './ChangePasswordForm'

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

const changePassword = vi.fn()
// The request handle's reset: the form drops the result from the mutation cache once read.
const forgetResult = vi.fn()
const dispatch = vi.fn()
const setAccessToken = vi.fn()

vi.mock('@/entities/User', () => ({
  useChangePasswordMutation: () => [changePassword, { isLoading: false }],
  setUser: (payload: unknown) => ({ type: 'auth/setUser', payload }),
}))

vi.mock('@/shared/lib/hooks', () => ({
  useAppDispatch: () => dispatch,
}))

vi.mock('@/shared/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/shared/api')>()),
  setAccessToken: (t: string) => setAccessToken(t),
}))

const renderForm = (mode: 'forced' | 'settings' = 'forced', onSuccess = vi.fn(), currentOptional = false) => {
  render(
    <App>
      <ChangePasswordForm
        mode={mode}
        username="andrey.petrov"
        onSuccess={onSuccess}
        currentOptional={currentOptional}
      />
    </App>,
  )
  return { onSuccess }
}

const fillNew = (next: string) => {
  fireEvent.change(screen.getByLabelText('New password'), { target: { value: next } })
  fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: next } })
}

const SESSION_ENDED = {
  settings: 'Your sign-in link session ended. Enter your current password, or sign in by email link again.',
  forced: 'Your sign-in link session ended. Enter the temporary password, or sign in by email link again.',
}

const refuseCurrent = () =>
  changePassword.mockReturnValueOnce({
    reset: forgetResult,
    unwrap: () => Promise.reject({ status: 400, data: { detail: 'x', code: 'invalid_current_password' } }),
  })

const fill = (current: string, next: string, confirm = next) => {
  const currentLabel = screen.queryByLabelText('Temporary password') ? 'Temporary password' : 'Current password'
  fireEvent.change(screen.getByLabelText(currentLabel), { target: { value: current } })
  fireEvent.change(screen.getByLabelText('New password'), { target: { value: next } })
  fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: confirm } })
}

const submit = (label = 'Set password') => fireEvent.click(screen.getByRole('button', { name: label }))

const user = { id: 7, username: 'andrey', name: 'Andrey', role: 'member', is_active: true, must_change_password: false }

describe('ChangePasswordForm', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows the required copy for an empty form', async () => {
    renderForm()
    submit()
    expect(await screen.findByText('Enter the temporary password you were given.')).toBeInTheDocument()
    expect(await screen.findByText('Enter a new password.')).toBeInTheDocument()
    expect(changePassword).not.toHaveBeenCalled()
  })

  it.each([
    ['short', 'Use at least 10 characters.'],
    ['Andrey.Petrov', "Your password can't be the same as your username."],
    ['temp-pass-123', 'Choose a password different from the temporary one.'],
  ])('rejects the new password %s with the D-13 copy', async (next, copy) => {
    renderForm()
    fill('temp-pass-123', next)
    submit()
    expect(await screen.findByText(copy)).toBeInTheDocument()
    expect(changePassword).not.toHaveBeenCalled()
  })

  it('needs a matching confirmation', async () => {
    renderForm()
    fill('temp-pass-123', 'a-good-new-password', 'something-else')
    submit()
    expect(await screen.findByText("Passwords don't match.")).toBeInTheDocument()
    expect(changePassword).not.toHaveBeenCalled()
  })

  it('maps a server 400 invalid_current_password to the field and keeps the session', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () =>
        Promise.reject({
          status: 400,
          data: { detail: 'raw server text', code: 'invalid_current_password' },
        }),
    })
    const { onSuccess } = renderForm('settings')
    fill('not-my-password', 'a-good-new-password')
    submit('Change password')
    expect(await screen.findByText('That password is incorrect.')).toBeInTheDocument()
    expect(screen.queryByText('raw server text')).not.toBeInTheDocument()
    expect(setAccessToken).not.toHaveBeenCalled()
    expect(dispatch).not.toHaveBeenCalled()
    expect(onSuccess).not.toHaveBeenCalled()
  })

  it('a too-long new password 422 lands under New password with the at-most copy', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () =>
        Promise.reject({
          status: 422,
          data: {
            detail: [
              { loc: ['body', 'new_password'], msg: 'x', type: 'string_too_long', ctx: { max_length: 200 } },
            ],
          },
        }),
    })
    renderForm('settings')
    fill('my-current-pass', 'a-good-new-password')
    submit('Change password')
    const line = await screen.findByText('Use at most 200 characters.')
    expect(screen.getByLabelText('New password').closest('.ant-form-item')).toContainElement(line)
  })

  it('uses the mode-specific copy for a server password_reused', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.reject({ status: 400, data: { detail: 'x', code: 'password_reused' } }),
    })
    renderForm('forced')
    fill('temp-pass-123', 'a-good-new-password')
    submit()
    expect(await screen.findByText('Choose a password different from the temporary one.')).toBeInTheDocument()
  })

  it('on success swaps in the fresh token, updates the user and calls onSuccess', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.resolve({ access_token: 'fresh-token', expires_in: 3600, user }),
    })
    const { onSuccess } = renderForm()
    fill('temp-pass-123', 'a-good-new-password')
    submit()
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1))
    expect(changePassword).toHaveBeenCalledWith({
      changePasswordRequest: { current_password: 'temp-pass-123', new_password: 'a-good-new-password' },
    })
    expect(setAccessToken).toHaveBeenCalledWith('fresh-token')
    expect(dispatch).toHaveBeenCalledWith({ type: 'auth/setUser', payload: user })
  })

  it('a second submit while the change runs sends nothing', async () => {
    let release: (v: unknown) => void = () => {}
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () =>
        new Promise((resolve) => {
          release = resolve
        }),
    })
    const { onSuccess } = renderForm('settings')
    fill('my-current-pass', 'a-good-new-password')
    submit('Change password')
    await waitFor(() => expect(changePassword).toHaveBeenCalledTimes(1))
    // A second Enter after the first validation settled, before `loading` shows.
    submit('Change password')
    await new Promise((r) => setTimeout(r, 50))
    expect(changePassword).toHaveBeenCalledTimes(1)

    release({ access_token: 'fresh-token', expires_in: 3600, user })
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1))
    expect(changePassword).toHaveBeenCalledTimes(1)
  })

  it('inside the fresh-link window the forced form has no Temporary password and sends none (D-10)', async () => {
    changePassword.mockReturnValue({
      reset: forgetResult,
      unwrap: () => Promise.resolve({ access_token: 'fresh-token', expires_in: 3600, user }),
    })
    const { onSuccess } = renderForm('forced', vi.fn(), true)
    expect(screen.queryByLabelText('Temporary password')).not.toBeInTheDocument()
    expect(screen.getByText("At least 10 characters. It can't be your username.")).toBeInTheDocument()
    fillNew('a-good-new-password')
    submit()
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1))
    expect(changePassword).toHaveBeenCalledWith({
      changePasswordRequest: { new_password: 'a-good-new-password' },
    })
  })

  it.each([
    ['settings', 'Current password', 'Change password'],
    ['forced', 'Temporary password', 'Set password'],
  ] as const)(
    'when the window closed before the save, %s brings the field back with the session-ended copy',
    async (mode, label, button) => {
      refuseCurrent()
      renderForm(mode, vi.fn(), true)
      fillNew('a-good-new-password')
      submit(button)
      expect(await screen.findByText(SESSION_ENDED[mode])).toBeInTheDocument()
      expect(screen.getByLabelText(label)).toBeInTheDocument()
      expect(screen.queryByText('That password is incorrect.')).not.toBeInTheDocument()

      // The next save sends the password the person typed.
      changePassword.mockReturnValueOnce({
        reset: forgetResult,
        unwrap: () => Promise.resolve({ access_token: 'fresh-token', expires_in: 3600, user }),
      })
      fireEvent.change(screen.getByLabelText(label), { target: { value: 'temp-pass-123' } })
      submit(button)
      await waitFor(() => expect(changePassword).toHaveBeenCalledTimes(2))
      expect(changePassword).toHaveBeenLastCalledWith({
        changePasswordRequest: { current_password: 'temp-pass-123', new_password: 'a-good-new-password' },
      })
    },
  )
})
