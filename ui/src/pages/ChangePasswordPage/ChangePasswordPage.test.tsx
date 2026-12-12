import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, setAccessToken } from '@/shared/api'
import { ChangePasswordPage } from './ChangePasswordPage'

const changePassword = vi.fn()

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
  useChangePasswordMutation: () => [changePassword, { isLoading: false }],
}))

vi.mock('@/features/Logout', () => ({ useLogout: () => vi.fn() }))

const mustChange = {
  id: 3,
  username: 'andrey',
  name: 'Andrey',
  role: 'member',
  is_active: true,
  must_change_password: true,
  avatar_color: null,
} as User

// Unsigned test access JWTs (base64url payload). A link sign-in carries `amr: 'link'` and
// `auth_time` (D-10); a refreshed token, which is what a reload yields, has neither (U10).
const b64url = (o: object) =>
  btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
const accessJwt = (claims: object = {}) => {
  const now = Math.floor(Date.now() / 1000)
  return `${b64url({ alg: 'none' })}.${b64url({ sub: '3', exp: now + 3600, iat: now, ...claims })}.sig`
}
const linkJwt = () => accessJwt({ amr: 'link', auth_time: Math.floor(Date.now() / 1000) - 60 })

const LINK_SUBTITLE = 'You signed in with a one-time link. Set your own password to continue.'
const TEMP_SUBTITLE = 'You logged in with a temporary password. Set your own password to continue.'

const renderPage = () => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(setUser(mustChange))
  render(
    <Provider store={store}>
      <App>
        <MemoryRouter initialEntries={['/change-password']}>
          <Routes>
            <Route path="/change-password" element={<ChangePasswordPage />} />
            <Route path="/" element={<div>Home</div>} />
          </Routes>
        </MemoryRouter>
      </App>
    </Provider>,
  )
}

describe('ChangePasswordPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    clearAccessToken()
  })

  it('inside the fresh-link window: the link subtitle, no Temporary password, none sent (D-10, U9)', async () => {
    changePassword.mockReturnValue({
      reset: vi.fn(),
      unwrap: () =>
        Promise.resolve({
          access_token: accessJwt(),
          expires_in: 3600,
          user: { ...mustChange, must_change_password: false },
        }),
    })
    setAccessToken(linkJwt())
    renderPage()
    expect(screen.getByText(LINK_SUBTITLE)).toBeInTheDocument()
    expect(screen.queryByText(TEMP_SUBTITLE)).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Temporary password')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'a-good-new-password' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'a-good-new-password' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Set password' }))
    expect(await screen.findByText('Home')).toBeInTheDocument()
    expect(changePassword).toHaveBeenCalledWith({
      changePasswordRequest: { new_password: 'a-good-new-password' },
    })
  })

  it('outside the window (a password sign-in or a reload) the page is unchanged', () => {
    setAccessToken(accessJwt())
    renderPage()
    expect(screen.getByText(TEMP_SUBTITLE)).toBeInTheDocument()
    expect(screen.queryByText(LINK_SUBTITLE)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toBeInTheDocument()
  })

  it('a window that closed before the save brings Temporary password back with the forced copy', async () => {
    changePassword.mockReturnValue({
      reset: vi.fn(),
      unwrap: () =>
        Promise.reject({ status: 400, data: { detail: 'x', code: 'invalid_current_password' } }),
    })
    setAccessToken(linkJwt())
    renderPage()
    fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'a-good-new-password' } })
    fireEvent.change(screen.getByLabelText('Confirm new password'), {
      target: { value: 'a-good-new-password' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Set password' }))
    expect(
      await screen.findByText(
        'Your sign-in link session ended. Enter the temporary password, or sign in by email link again.',
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(screen.getByLabelText('Temporary password')).toBeInTheDocument())
  })
})
