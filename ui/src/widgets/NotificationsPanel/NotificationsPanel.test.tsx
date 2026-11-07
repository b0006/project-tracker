import { configureStore } from '@reduxjs/toolkit'
import { render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { NotificationsPanel } from './NotificationsPanel'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (body: unknown) =>
  new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const USERS = [
  { id: 1, username: 'lena', name: 'Lena', role: 'lead', is_active: true, must_change_password: false, avatar_color: null },
]

const NOTIFICATIONS = [
  {
    id: 7,
    user_id: 2,
    event_id: 3,
    read_at: null,
    created_at: '2026-11-09T10:00:00Z',
    event: {
      id: 3,
      ticket_id: 42,
      ticket_key: 'UL-42',
      actor_id: 1,
      kind: 'CYCLE_CHANGE',
      payload_json: { from: null, to: '2026-W46', reason: 'plan' },
      created_at: '2026-11-09T10:00:00Z',
    },
  },
]

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname
      if (path.endsWith('/notifications')) return json(NOTIFICATIONS)
      if (path.endsWith('/users')) return json(USERS)
      return json([])
    }),
  )
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('NotificationsPanel', () => {
  it('shows the UL-42 tag, the actor and the shared CYCLE_CHANGE summary', async () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <NotificationsPanel open onClose={() => {}} />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    expect(await screen.findByText('added it to 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(await screen.findByText('Lena')).toBeInTheDocument()
  })
})
