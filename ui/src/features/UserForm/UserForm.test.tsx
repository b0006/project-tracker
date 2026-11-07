import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { UserForm } from './UserForm'

const SECRET = 'SECRET-TEMP-PW-123'

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

// A JWT whose exp is far away, so the base query does not pre-refresh before the request.
const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

// The real store and the real generated endpoint: no mocked hooks, so a no-op reset shows up.
const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

describe('UserForm against the real store', () => {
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

  it('the temporary password is shown once and is not left in the RTK mutation cache (CR-UI-01)', async () => {
    fetchMock.mockResolvedValue(
      json(201, {
        user: {
          id: 9,
          username: 'andrey',
          name: 'Andrey',
          role: 'member',
          is_active: true,
          must_change_password: true,
          avatar_color: null,
        },
        temporary_password: SECRET,
      }),
    )
    const store = makeStore()
    render(
      <Provider store={store}>
        <App>
          <UserForm open onClose={() => {}} />
        </App>
      </Provider>,
    )
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
    fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent(SECRET)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    // The component still holds the secret for the reveal; the store must not.
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(SECRET))
    expect(Object.keys(store.getState().api.mutations)).toHaveLength(0)
  })

  it('while the create request is in flight the modal cannot be closed, so the reveal is not lost (WR-UI-04)', async () => {
    let respond: (r: Response) => void = () => {}
    fetchMock.mockImplementation(() => new Promise<Response>((resolve) => (respond = resolve)))
    const onClose = vi.fn()
    render(
      <Provider store={makeStore()}>
        <App>
          <UserForm open onClose={onClose} />
        </App>
      </Provider>,
    )
    const dialog = screen.getByRole('dialog')
    expect(document.querySelector('.ant-modal-close')).not.toBeNull()
    fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
    fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled())
    expect(document.querySelector('.ant-modal-close')).toBeNull()
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(onClose).not.toHaveBeenCalled()

    respond(
      json(201, {
        user: { id: 9, username: 'andrey', name: 'Andrey', role: 'member', is_active: true, must_change_password: true, avatar_color: null },
        temporary_password: SECRET,
      }),
    )
    expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
  })
})
