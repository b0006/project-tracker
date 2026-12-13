import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CycleHistory } from './CycleHistory'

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

// AntD's Tabs and Table measure themselves; jsdom has no ResizeObserver.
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

const W45 = {
  id: 45,
  key: '2026-W45',
  iso_year: 2026,
  iso_week: 45,
  status: 'closed',
  starts_at: '2026-11-01T21:00:00Z',
  ends_at: '2026-11-08T21:00:00Z',
  first_day: '2026-11-02',
  last_day: '2026-11-06',
  closed_at: '2026-11-08T21:00:00Z',
  is_current: false,
  is_next: false,
  summary: null,
}

const row = (id: number, over: Record<string, unknown> = {}) => ({
  ticket_id: id,
  key: `UL-${id}`,
  title: `Ticket ${id}`,
  status: 'TODO',
  assignees: [1],
  added_at: '2026-11-02T09:00:00Z',
  added_mid_cycle: false,
  outcome: null,
  carried_to: null,
  removed_at: null,
  ...over,
})

const HISTORY = {
  cycle: W45,
  planned: [row(1, { outcome: 'done', status: 'DONE' }), row(2, { outcome: 'carried' })],
  added_mid_cycle: [row(3, { added_mid_cycle: true, outcome: 'wontfix', status: 'WONTFIX' })],
  done: [row(1, { outcome: 'done', status: 'DONE' }), row(3, { outcome: 'wontfix', status: 'WONTFIX' })],
  slipped: [row(2, { outcome: 'carried', status: 'IN_PROGRESS', carried_to: '2026-W46' })],
  removed: [],
  summary: { planned: 2 },
}

const fetchMock = vi.fn()
let historyResponses: (() => Response)[] = []

const renderHistory = () => {
  let n = 0
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname
    if (path === '/api/v1/users') {
      return json(200, [
        { id: 1, username: 'lena', name: 'Lena', role: 'lead', is_active: true, must_change_password: false, avatar_color: null },
      ])
    }
    const make = historyResponses[Math.min(n, historyResponses.length - 1)]
    n += 1
    return make()
  })
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <CycleHistory cycleKey="2026-W45" />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('CycleHistory', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('shows five tabs with counts, done and wontfix under Done, and the carried-to link', async () => {
    historyResponses = [() => json(200, HISTORY)]
    renderHistory()

    expect(await screen.findByRole('tab', { name: 'Planned (2)' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Added mid-cycle (1)' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Done (2)' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Slipped (1)' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Removed (0)' })).toBeInTheDocument()
    expect(await screen.findByText('UL-2')).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Status now' })).toBeInTheDocument()
    expect(await screen.findAllByText('Lena')).not.toHaveLength(0)

    fireEvent.click(screen.getByRole('tab', { name: 'Done (2)' }))
    const done = screen.getByRole('tabpanel', { name: 'Done (2)' })
    expect(within(done).getByText('DONE')).toBeInTheDocument()
    expect(within(done).getByText('WONTFIX')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Slipped (1)' }))
    const slipped = screen.getByRole('tabpanel', { name: 'Slipped (1)' })
    expect(within(slipped).getByRole('columnheader', { name: 'Carried to' })).toBeInTheDocument()
    expect(within(slipped).getByRole('link', { name: '2026-W46' })).toHaveAttribute('href', '/cycles/2026-W46')

    fireEvent.click(screen.getByRole('tab', { name: 'Removed (0)' }))
    const removed = screen.getByRole('tabpanel', { name: 'Removed (0)' })
    expect(within(removed).getByText('Nothing was removed.')).toBeInTheDocument()
    expect(within(removed).getByRole('columnheader', { name: 'Removed' })).toBeInTheDocument()
  })

  it('has one empty copy per tab', async () => {
    historyResponses = [
      () =>
        json(200, { ...HISTORY, planned: [], added_mid_cycle: [], done: [], slipped: [], removed: [] }),
    ]
    renderHistory()
    expect(await screen.findByText('Nothing was planned before the cycle started.')).toBeInTheDocument()
    const copies: [string, string][] = [
      ['Added mid-cycle (0)', 'Nothing was added mid-cycle.'],
      ['Done (0)', 'Nothing was finished in this cycle.'],
      ['Slipped (0)', 'Nothing slipped. Everything planned was finished or removed.'],
      ['Removed (0)', 'Nothing was removed.'],
    ]
    for (const [tab, copy] of copies) {
      fireEvent.click(screen.getByRole('tab', { name: tab }))
      expect(within(screen.getByRole('tabpanel', { name: tab })).getByText(copy)).toBeInTheDocument()
    }
  })

  it('shows the error Alert with Reload history', async () => {
    historyResponses = [() => json(500, { detail: 'boom' }), () => json(200, HISTORY)]
    renderHistory()
    expect(await screen.findByText("Couldn't load this cycle's history.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload history' }))
    expect(await screen.findByRole('tab', { name: 'Planned (2)' })).toBeInTheDocument()
  })

  it("switching weeks never shows the previous week's history under the new one (IN-UI-09)", async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname
      if (path === '/api/v1/cycles/2026-W45/history') return json(200, HISTORY)
      if (path === '/api/v1/cycles/2026-W44/history') return new Promise<Response>((r) => (release = r))
      return json(200, [])
    })
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const ui = (cycleKey: string) => (
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <CycleHistory cycleKey={cycleKey} />
          </App>
        </MemoryRouter>
      </Provider>
    )
    const view = render(ui('2026-W45'))
    expect(await screen.findByRole('tab', { name: 'Planned (2)' })).toBeInTheDocument()
    view.rerender(ui('2026-W44'))
    expect(screen.queryByRole('tab', { name: 'Planned (2)' })).not.toBeInTheDocument()
    expect(screen.queryByText('UL-1')).not.toBeInTheDocument()
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([r]) => (r as Request).url.endsWith('/cycles/2026-W44/history')),
      ).toBe(true),
    )
    release(json(200, { ...HISTORY, cycle: { ...W45, key: '2026-W44' }, planned: [] }))
    expect(await screen.findByRole('tab', { name: 'Planned (0)' })).toBeInTheDocument()
  })
})
