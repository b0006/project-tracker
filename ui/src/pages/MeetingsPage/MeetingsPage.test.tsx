import { configureStore } from '@reduxjs/toolkit'
import { render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useNavigationType } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeetingOccurrence } from '@/entities/Meeting'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { MeetingsPage } from './MeetingsPage'

// Every case passes explicit zones (`me.timezone`, `tz`) and a frozen clock; nothing reads the
// host zone (Pitfall 10). The browser zone is mocked where the page compares it.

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

const member = (timezone: string, over: Partial<User> = {}): User =>
  ({
    id: 4,
    username: 'max',
    name: 'Max',
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    timezone,
    timezone_is_default: false,
    ...over,
  }) as User

const occurrence = (over: Partial<MeetingOccurrence> = {}): MeetingOccurrence => ({
  meeting_id: 3,
  occurrence_date: '2026-11-12',
  start: '2026-11-12T17:00:00Z',
  end: '2026-11-12T18:00:00Z',
  start_local: '2026-11-12T20:00',
  tz: 'Europe/Moscow',
  title: 'Weekly sync',
  kind: 'sync',
  recurrence: 'weekly',
  duration_min: 60,
  call_url: 'https://meet.example.com/sync',
  status: 'scheduled',
  moved_from: null,
  my_rsvp: null,
  rsvp_counts: { going: 0, maybe: 0, cant: 0, none: 0 },
  notes_path: null,
  doc_path: null,
  is_attendee: true,
  ...over,
})

const fetchMock = vi.fn()
const requests: { path: string; params: URLSearchParams }[] = []
const listRequests = () => requests.filter((r) => r.path === '/meetings')

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  clearAccessToken()
})

const LocationProbe = () => {
  const location = useLocation()
  const type = useNavigationType()
  const state = location.state as { fromList?: boolean } | null
  return (
    <output data-testid="location">{`${type} ${location.search}${state?.fromList ? ' fromList' : ''}`}</output>
  )
}
const location = () => screen.getByTestId('location').textContent

type ListAnswer = MeetingOccurrence[] | ((params: URLSearchParams) => Response | MeetingOccurrence[])

// `GET /meetings` answers `list` (an array, or a function of the query that may return a Response).
const renderPage = (user: User, list: ListAnswer = [], entry = '/meetings') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ path, params: url.searchParams })
    if (path === '/meetings' && req.method === 'GET') {
      const answer = typeof list === 'function' ? list(url.searchParams) : list
      return answer instanceof Response ? answer : json(200, answer)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[entry]}>
        <App>
          <Routes>
            <Route
              path="/meetings"
              element={
                <>
                  <MeetingsPage />
                  <LocationProbe />
                </>
              }
            />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

/** The text of a row's time line. */
const timeLines = () =>
  Array.from(document.querySelectorAll('[data-time-line]')).map((el) => el.textContent)

/** Freeze `Date` only (the minute clock's timers stay real unless a test fakes them). */
const freeze = (iso: string) => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(iso))
}

describe('MeetingsPage', () => {
  it("tracer: a Yekaterinburg teammate sees this week's Moscow sync at their own time, asked for their own week", async () => {
    freeze('2026-11-11T09:00:00Z') // Wed 11 Nov, 14:00 in Yekaterinburg
    renderPage(member('Asia/Yekaterinburg'), [occurrence()])

    expect(screen.getByRole('heading', { level: 3, name: 'Meetings' })).toBeInTheDocument()
    expect(screen.getByText('Times in your zone: Yekaterinburg (UTC+5)')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Week' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Agenda' })).toBeInTheDocument()

    const thursday = await screen.findByRole('region', { name: 'Thu 12 Nov' })
    expect(within(thursday).getByRole('heading', { level: 5, name: 'Thu 12 Nov' })).toBeInTheDocument()
    // Today is Wednesday: the Today tag sits on Wed 11 Nov, not on the meeting's day.
    expect(within(thursday).queryByText('Today')).toBeNull()
    const wednesday = screen.getByRole('region', { name: 'Wed 11 Nov' })
    expect(within(wednesday).getByText('Today')).toBeInTheDocument()

    expect(timeLines()).toEqual(['22:00–23:00 (your time) · 20:00 MSK'])
    const title = within(thursday).getByRole('link', { name: 'Weekly sync' })
    expect(title).toHaveAttribute('href', '/meetings?occ=3%3A2026-11-12')
    expect(within(thursday).getByText('Sync')).toBeInTheDocument()

    // Monday 9 Nov 00:00 → Monday 16 Nov 00:00 in Yekaterinburg (UTC+5), as UTC ISO.
    expect(listRequests()).toHaveLength(1)
    expect(listRequests()[0].params.get('from')).toBe('2026-11-08T19:00:00.000Z')
    expect(listRequests()[0].params.get('to')).toBe('2026-11-15T19:00:00.000Z')
    expect(document.title).toBe(`Meetings · ${APP_NAME}`)
    // A clean URL is left alone.
    expect(location()).toBe('POP ')
  })
})
