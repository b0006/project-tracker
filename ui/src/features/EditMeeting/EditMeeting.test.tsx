import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { MeetingFormDrawer, type MeetingFormDrawerProps } from './index'

// AntD Drawer, Select and Modal tests take a second or more each once the whole suite runs.
vi.setConfig({ testTimeout: 15_000 })

// Every case passes explicit zones (`me.timezone`, the meeting's `tz`) and a frozen clock; nothing
// reads the host zone (Pitfall 10).

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const lead = (timezone: string, over: Partial<User> = {}): User =>
  ({
    id: 1,
    username: 'lead',
    name: 'Lena Lead',
    role: 'lead',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone,
    timezone_is_default: false,
    ...over,
  }) as User

const ZONES = {
  team_timezone: 'Europe/Moscow',
  zones: ['America/New_York', 'Asia/Yekaterinburg', 'Europe/Berlin', 'Europe/Moscow', 'UTC'].map(
    (name) => ({ name, utc_offset_minutes: 0 }),
  ),
}

interface Sent {
  method: string
  path: string
  body: unknown
}

const fetchMock = vi.fn()
const sent: Sent[] = []
const writes = () => sent.filter((r) => r.method !== 'GET')
// The answer to a write (`POST /meetings`, `PATCH /meetings/{id}`); null falls to the default.
let writeAnswer: (r: Sent) => Response | Promise<Response> | null = () => null

beforeEach(() => {
  fetchMock.mockReset()
  sent.length = 0
  writeAnswer = () => null
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  clearAccessToken()
})

/** Freeze `Date` only (AntD's own timers stay real). */
const freeze = (iso: string) => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(iso))
}

const renderForm = (user: User, props: Partial<MeetingFormDrawerProps> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const record: Sent = { method: req.method, path, body: text ? JSON.parse(text) : null }
    sent.push(record)
    if (req.method !== 'GET') {
      const answer = await writeAnswer(record)
      if (answer) return answer
      return json(201, { id: 9 })
    }
    if (path === '/meta/timezones') return json(200, ZONES)
    if (path === '/users') return json(200, [])
    if (path === '/docs/tree') return json(200, { pages: [] })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const onClose = vi.fn()
  const onSaved = vi.fn()
  const view = render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <MeetingFormDrawer open mode="create" onClose={onClose} onSaved={onSaved} {...props} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { ...view, onClose, onSaved, store }
}

const drawer = () => document.querySelector('.ant-drawer') as HTMLElement
const type = (label: string, value: string) =>
  fireEvent.change(within(drawer()).getByLabelText(label), { target: { value } })
const press = (name: string) => fireEvent.click(within(drawer()).getByRole('button', { name }))

describe('MeetingFormDrawer', () => {
  it('tracer: a Moscow lead creates a weekly sync with one POST of the wall time as typed', async () => {
    freeze('2026-11-09T09:00:00Z')
    const { onClose, onSaved } = renderForm(lead('Europe/Moscow'))

    expect(await screen.findByText('New meeting')).toBeInTheDocument()
    type('Title', '  Weekly sync ')
    type('Date', '2026-11-12')
    type('Start time', '20:00')
    press('Create meeting')

    await waitFor(() => expect(writes()).toHaveLength(1))
    expect(writes()[0]).toEqual({
      method: 'POST',
      path: '/meetings',
      body: {
        title: 'Weekly sync',
        kind: 'sync',
        tz: 'Europe/Moscow',
        start_local: '2026-11-12T20:00',
        duration_min: 60,
        recurrence: 'weekly',
        audience: 'team',
      },
    })
    expect(
      await screen.findByText('Meeting created. Attendees get a notice in a minute.'),
    ).toBeInTheDocument()
    expect(onSaved).toHaveBeenCalledTimes(1)
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
