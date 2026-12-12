import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, getAccessToken, rtkApi, setAccessToken } from '@/shared/api'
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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const jwt = (marker: string) => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600, marker })}.sig`
}

const user = { id: 7, username: 'andrey', name: 'Andrey', role: 'member', is_active: true, must_change_password: false, avatar_color: null } as User

const renderForm = (onSuccess = vi.fn()) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  render(
    <Provider store={store}>
      <App>
        <ChangePasswordForm mode="settings" username="andrey" onSuccess={onSuccess} />
      </App>
    </Provider>,
  )
  fireEvent.change(screen.getByLabelText('Current password'), { target: { value: 'OLD-secret-pw-1' } })
  fireEvent.change(screen.getByLabelText('New password'), { target: { value: 'NEW-secret-pw-22' } })
  fireEvent.change(screen.getByLabelText('Confirm new password'), { target: { value: 'NEW-secret-pw-22' } })
  fireEvent.click(screen.getByRole('button', { name: 'Change password' }))
  return { store, onSuccess }
}

describe('ChangePasswordForm against the real store (WR-UI-05)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(jwt('old'))
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('after a successful change neither password nor the new access token stays in the store', async () => {
    const fresh = jwt('FRESH-ACCESS-TOKEN')
    fetchMock.mockResolvedValue(json(200, { access_token: fresh, expires_in: 3600, user }))
    const { store, onSuccess } = renderForm()
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1))
    expect(getAccessToken()).toBe(fresh)
    const dump = JSON.stringify(store.getState())
    for (const secret of ['OLD-secret-pw-1', 'NEW-secret-pw-22', fresh]) expect(dump).not.toContain(secret)
  })

  it('a refused change leaves no password in the store either', async () => {
    fetchMock.mockResolvedValue(json(400, { detail: 'raw', code: 'invalid_current_password' }))
    const { store } = renderForm()
    expect(await screen.findByText('That password is incorrect.')).toBeInTheDocument()
    const dump = JSON.stringify(store.getState())
    for (const secret of ['OLD-secret-pw-1', 'NEW-secret-pw-22']) expect(dump).not.toContain(secret)
  })
})
