import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { UserAdminActions } from './UserAdminActions'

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
})
