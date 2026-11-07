import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { TeamReportPage } from './TeamReportPage'

// AntD's Select and Typography measure themselves; jsdom has no ResizeObserver.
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

const W46 = { key: '2026-W46', first_day: '2026-11-09', last_day: '2026-11-13' }

const CYCLE_W46 = {
  id: 46,
  key: '2026-W46',
  iso_year: 2026,
  iso_week: 46,
  status: 'active',
  starts_at: '2026-11-08T21:00:00Z',
  ends_at: '2026-11-15T21:00:00Z',
  first_day: '2026-11-09',
  last_day: '2026-11-13',
  closed_at: null,
  is_current: true,
  is_next: false,
  summary: null,
}

// Line breaks, a trailing space and «» quotes: the copy must keep every byte.
const TEAM_TEXT =
  'Еженедельный отчёт · 2026-W46 (9–13 ноября)\n\nЛена (@lena)\nЧто сделано:\n- UL-3 Login page \nСложности:\nНет'

const team = (over: Record<string, unknown> = {}) => ({
  cycle: W46,
  week: 'current',
  editable: true,
  submitted: 6,
  expected: 8,
  missing: [
    { id: 5, username: 'petya', name: 'Petya', avatar_color: null, has_draft: true },
    { id: 6, username: 'vasya', name: 'Vasya', avatar_color: null, has_draft: false },
  ],
  team_text: TEAM_TEXT,
  ...over,
})

type Handler = (
  path: string,
  init: { method: string; body: Record<string, unknown> | undefined; search: string },
) => Response | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; search: string; body: unknown }[] = []

const serve = (handler: Handler = () => undefined) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const method = req.method
    const text = method === 'GET' ? '' : await req.clone().text()
    const body = text ? JSON.parse(text) : undefined
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method, path, search: url.search, body })
    const res = handler(path, { method, body, search: url.search })
    if (res) return res
    if (path === '/reports/team') return json(200, team())
    if (path === '/cycles') return json(200, { items: [] })
    if (path === '/cycles/current') {
      return json(200, { cycle: CYCLE_W46, tickets: [], counts: { tickets: 0, done: 0, unassigned: 0 } })
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path = '/report/team') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'lead',
      name: 'Lead',
      role: 'lead',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route path={RoutePaths.teamReport} element={<TeamReportPage />} />
            <Route path={RoutePaths.report} element={<div>My report page</div>} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
  Reflect.deleteProperty(navigator, 'clipboard')
})

describe('TeamReportPage', () => {
  it('shows "6/8 submitted" for this week and copies the server text byte for byte', async () => {
    serve()
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderAt()

    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Team report' })).toBeInTheDocument()
    expect(screen.getByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    const gets = requests.filter((r) => r.path === '/reports/team')
    expect(gets[0].search).toBe('?cycle=current')

    fireEvent.click(screen.getByRole('button', { name: /Copy team report/ }))
    expect(
      await screen.findByText('Team report copied. Paste it into «Еженедельные отчёты».'),
    ).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledTimes(1)
    expect(writeText).toHaveBeenCalledWith(TEAM_TEXT)
  })
})
