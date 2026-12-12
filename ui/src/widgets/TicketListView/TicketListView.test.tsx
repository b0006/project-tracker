import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TicketListView } from './TicketListView'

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

// AntD's Table, Select and Segmented measure themselves; jsdom has no ResizeObserver.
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

const ticket = (id: number) => ({
  id,
  key: `UL-${id}`,
  title: `Ticket ${id}`,
  body_md: '',
  area: 'FRONTEND',
  status: 'TODO',
  priority: 'MEDIUM',
  type: 'TASK',
  assignees: [] as number[],
  reporter_id: 1,
  labels: [],
  due_date: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  closed_at: null,
  cycle_key: null,
  added_mid_cycle: false,
  carry_count: 0,
})

type Handler = (search: URLSearchParams) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const listSearches: URLSearchParams[] = []

const serve = (tickets: Handler) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (path === '/tickets') {
      listSearches.push(url.searchParams)
      return tickets(url.searchParams) ?? json(200, { items: [], total: 0 })
    }
    if (path === '/users' || path === '/labels') return json(200, [])
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path: string) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 2,
      username: 'max',
      name: 'Max',
      role: 'member',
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
            <Route path="/active" element={<TicketListView title="Active" view="active" />} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const MATCH_TEXT = "No tickets in this week's cycle match these filters."

beforeEach(() => {
  fetchMock.mockReset()
  listSearches.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('TicketListView: never the previous filter\'s rows (WR-GAP-01)', () => {
  it('a filter whose request fails shows the alert, and no rows, total or match text', async () => {
    serve((s) =>
      s.get('cycle') === 'current' ? json(500, { detail: 'boom' }) : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/active')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    fireEvent.click(screen.getByText('This week'))
    expect(await screen.findByText("Couldn't load tickets.")).toBeInTheDocument()
    expect(screen.queryByText('Ticket 1')).not.toBeInTheDocument()
    expect(screen.queryByText(MATCH_TEXT)).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  })

  it('a first load that fails with ?cycle=current claims no empty result', async () => {
    serve(() => json(500, { detail: 'boom' }))
    renderAt('/active?cycle=current')
    expect(await screen.findByText("Couldn't load tickets.")).toBeInTheDocument()
    expect(screen.queryByText(MATCH_TEXT)).not.toBeInTheDocument()
  })

  it('while a new filter loads, the old rows are gone', async () => {
    let release: (r: Response) => void = () => {}
    serve((s) =>
      s.get('cycle') === 'current'
        ? new Promise<Response>((resolve) => (release = resolve))
        : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/active')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    fireEvent.click(screen.getByText('This week'))
    await waitFor(() => expect(listSearches.some((s) => s.get('cycle') === 'current')).toBe(true))
    expect(screen.queryByText('Ticket 1')).not.toBeInTheDocument()
    expect(screen.queryByText(MATCH_TEXT)).not.toBeInTheDocument()
    release(json(200, { items: [], total: 0 }))
    expect(await screen.findByText(MATCH_TEXT)).toBeInTheDocument()
  })
})

describe('TicketListView: a failed refetch of the same query keeps its rows (WR-R2-04)', () => {
  it('rows and the selection stay under a non-blocking alert, and Reload tickets clears it', async () => {
    let fail = false
    serve(() =>
      fail ? json(500, { detail: 'boom' }) : json(200, { items: [ticket(1), ticket(2)], total: 2 }),
    )
    const store = renderAt('/active')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('checkbox')[1]) // [0] is select-all
    expect(screen.getAllByRole('checkbox')[1]).toBeChecked()

    // The refetch an inline edit or a bulk action triggers, and it fails.
    fail = true
    const before = listSearches.length
    act(() => {
      store.dispatch(rtkApi.util.invalidateTags([{ type: 'TicketList', id: 'LIST' }]))
    })
    await waitFor(() => expect(listSearches.length).toBeGreaterThan(before))
    expect(await screen.findByText("Couldn't refresh the tickets.")).toBeInTheDocument()
    expect(
      screen.getByText('What you see may be out of date. Check your connection and try again.'),
    ).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load tickets.")).not.toBeInTheDocument()
    expect(screen.getByText('Ticket 1')).toBeInTheDocument()
    expect(screen.getByText('Ticket 2')).toBeInTheDocument()
    expect(screen.getAllByRole('checkbox')[1]).toBeChecked()

    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    await waitFor(() =>
      expect(screen.queryByText("Couldn't refresh the tickets.")).not.toBeInTheDocument(),
    )
    expect(screen.getByText('Ticket 1')).toBeInTheDocument()
  })

  it('a refetch that fails on an empty result makes no empty claim', async () => {
    let fail = false
    serve(() => (fail ? json(500, { detail: 'boom' }) : json(200, { items: [], total: 0 })))
    const store = renderAt('/active?cycle=current')
    expect(await screen.findByText(MATCH_TEXT)).toBeInTheDocument()
    fail = true
    act(() => {
      store.dispatch(rtkApi.util.invalidateTags([{ type: 'TicketList', id: 'LIST' }]))
    })
    expect(await screen.findByText("Couldn't refresh the tickets.")).toBeInTheDocument()
    expect(screen.queryByText(MATCH_TEXT)).not.toBeInTheDocument()
  })
})

describe('TicketListView: the header at 320 px (08-UAT seen in passing)', () => {
  it('the title row wraps, so New ticket drops below the title instead of widening the page', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/active')
    const title = await screen.findByRole('heading', { level: 3, name: 'Active' })
    const row = title.parentElement as HTMLElement
    expect(row).toHaveStyle({ display: 'flex', flexWrap: 'wrap' })
    expect(row).toContainElement(screen.getByRole('button', { name: /New ticket/ }))
  })
})
