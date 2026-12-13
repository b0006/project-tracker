import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, ConfigProvider } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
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

// AntD's Dropdown measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const SECRET = 'SECRET-RESET-PW-456'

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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

describe('UserAdminActions against the real store', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('the reset reveal shows the password once and leaves nothing in the RTK mutation cache (CR-UI-01)', async () => {
    fetchMock.mockResolvedValue(
      json(200, { user: user({ must_change_password: true }), temporary_password: SECRET }),
    )
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <UserAdminActions
              user={user()}
              me={user({ id: 1, username: 'lena', name: 'Lena', role: 'lead' })}
              activeLeadCount={1}
            />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Actions for Boris' }))
    const resetItem = within(screen.getByRole('menu'))
      .getAllByRole('menuitem')
      .find((el) => el.textContent === 'Reset password') as HTMLElement
    fireEvent.click(resetItem)
    const confirm = await screen.findByRole('dialog')
    fireEvent.click(within(confirm).getByRole('button', { name: 'Reset password' }))

    expect(await screen.findByText('Password reset for Boris')).toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent(SECRET)
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(SECRET))
    expect(Object.keys(store.getState().api.mutations)).toHaveLength(0)
  })

  it('the sign-in link URL is gone from the store, the RTK cache and storage after the reveal closes (T-05.1-52)', async () => {
    const LINK = 'https://tracker.example/signin/link#SECRET-LINK-TOKEN-789'
    fetchMock.mockResolvedValue(json(200, { url: LINK, expires_at: '2026-11-09T19:00:00Z' }))
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          {/* Motion off so the closed reveal really unmounts and afterClose runs in jsdom. */}
          <ConfigProvider theme={{ token: { motion: false } }}>
            <App>
              <UserAdminActions
                user={user({ id: 7 })}
                me={user({ id: 1, username: 'lena', name: 'Lena', role: 'lead' })}
                activeLeadCount={1}
              />
            </App>
          </ConfigProvider>
        </MemoryRouter>
      </Provider>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Actions for Boris' }))
    const linkItem = within(screen.getByRole('menu'))
      .getAllByRole('menuitem')
      .find((el) => el.textContent === 'Copy sign-in link') as HTMLElement
    fireEvent.click(linkItem)
    const confirm = await screen.findByRole('dialog')
    fireEvent.click(within(confirm).getByRole('button', { name: 'Create link' }))

    expect(await screen.findByText('Sign-in link for Boris')).toBeInTheDocument()
    expect(screen.getByLabelText('Sign-in link')).toHaveTextContent(LINK)
    const [url, init] = fetchMock.mock.calls[0] as [Request | string, RequestInit | undefined]
    const req = url instanceof Request ? url : new Request(url, init)
    expect(req.method).toBe('POST')
    expect(new URL(req.url).pathname).toMatch(/\/users\/7\/login-link$/)
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain('SECRET-LINK-TOKEN'))

    fireEvent.click(screen.getByRole('button', { name: "I've copied the link" }))
    await waitFor(() => expect(screen.queryByText(LINK)).not.toBeInTheDocument())
    expect(document.body.innerHTML).not.toContain('SECRET-LINK-TOKEN')
    expect(JSON.stringify(store.getState())).not.toContain('SECRET-LINK-TOKEN')
    expect(Object.keys(store.getState().api.mutations)).toHaveLength(0)
    const storage = [localStorage, sessionStorage].flatMap((s) =>
      Array.from({ length: s.length }, (_, i) => `${s.key(i)}=${s.getItem(s.key(i) as string)}`),
    )
    expect(storage.join('\n')).not.toContain('SECRET-LINK-TOKEN')
  })
})
