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

const commentEvent = (id: number, ticketId: number, excerpt: string) => ({
  id,
  ticket_id: ticketId,
  ticket_key: `UL-${ticketId}`,
  actor_id: 1,
  kind: 'COMMENT_ADD',
  payload_json: { comment_id: id, excerpt, mentions: ['ivan'] },
  created_at: '2026-11-09T10:00:00Z',
})

const note = (id: number, reason: string | undefined, event: object) => ({
  id,
  user_id: 2,
  event_id: id,
  ...(reason === undefined ? {} : { reason }),
  read_at: null,
  created_at: '2026-11-09T10:00:00Z',
  event,
})

let NOTIFICATIONS: unknown[] = []

const BASE_NOTIFICATIONS = [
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
  NOTIFICATIONS = BASE_NOTIFICATIONS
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

const renderPanel = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <NotificationsPanel open onClose={() => {}} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('NotificationsPanel', () => {
  it('shows the UL-42 tag, the actor and the shared CYCLE_CHANGE summary', async () => {
    renderPanel()
    expect(await screen.findByText('added it to 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(await screen.findByText('Lena')).toBeInTheDocument()
  })

  it('renders a mention as "{Actor} mentioned you" with the excerpt on a second line', async () => {
    NOTIFICATIONS = [note(8, 'mention', commentEvent(8, 7, 'can you look at the login bug @ivan'))]
    renderPanel()
    expect(await screen.findByText('mentioned you')).toBeInTheDocument()
    expect(screen.getByText('can you look at the login bug @ivan')).toBeInTheDocument()
    expect(screen.getByText('UL-7')).toBeInTheDocument()
    expect(screen.queryByText(/^commented/)).not.toBeInTheDocument()
  })

  it('keeps the describeEvent summary for watching, unknown and missing reasons', async () => {
    NOTIFICATIONS = [
      note(9, 'watching', commentEvent(9, 9, 'first')),
      note(10, 'something_new', commentEvent(10, 10, 'second')),
      note(11, undefined, commentEvent(11, 11, 'third')),
    ]
    renderPanel()
    expect(await screen.findByText('UL-9')).toBeInTheDocument()
    expect(screen.getByText('UL-10')).toBeInTheDocument()
    expect(screen.getByText('UL-11')).toBeInTheDocument()
    expect(screen.queryByText('mentioned you')).not.toBeInTheDocument()
    expect(screen.getByText('commented: "first"')).toBeInTheDocument()
    expect(screen.getByText('commented: "second"')).toBeInTheDocument()
    expect(screen.getByText('commented: "third"')).toBeInTheDocument()
  })

  it('renders an HTML excerpt as literal text and creates no img element', async () => {
    const payload = '<img src=x onerror=alert(1)>'
    NOTIFICATIONS = [note(12, 'mention', commentEvent(12, 12, payload))]
    const { container } = renderPanel()
    expect(await screen.findByText(payload)).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
    expect(document.querySelector('img')).toBeNull()
  })
})
