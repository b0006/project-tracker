import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { BoardPage } from './BoardPage'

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

const ticket = (id: number, over: Record<string, unknown> = {}) => ({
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
  ...over,
})

const fetchMock = vi.fn()
const listSearches: URLSearchParams[] = []
// Tickets in this week's and next week's cycle, in any status (GET /cycles/{current,next} counts).
const cycleTickets = { current: 0, next: 0 }

const cycleDetail = (which: 'current' | 'next') => ({
  cycle: {
    id: which === 'current' ? 46 : 47,
    key: which === 'current' ? '2026-W46' : '2026-W47',
    iso_year: 2026,
    iso_week: which === 'current' ? 46 : 47,
    status: which === 'current' ? 'active' : 'planned',
    starts_at: '2026-11-08T21:00:00Z',
    ends_at: '2026-11-15T21:00:00Z',
    first_day: which === 'current' ? '2026-11-09' : '2026-11-16',
    last_day: which === 'current' ? '2026-11-13' : '2026-11-20',
    closed_at: null,
    is_current: which === 'current',
    is_next: which === 'next',
    summary: null,
  },
  tickets: [],
  counts: { tickets: cycleTickets[which], done: cycleTickets[which], unassigned: 0 },
})

type Handler = (search: URLSearchParams) => Response | Promise<Response> | undefined

const serve = (tickets: Handler) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (path === '/tickets') {
      listSearches.push(url.searchParams)
      return tickets(url.searchParams) ?? json(200, { items: [], total: 0 })
    }
    if (path === '/users') return json(200, [])
    if (path === '/labels') return json(200, [])
    if (path === '/cycles/current') return json(200, cycleDetail('current'))
    if (path === '/cycles/next') return json(200, cycleDetail('next'))
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path: string, role: 'lead' | 'member' = 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: role === 'lead' ? 1 : 2,
      username: role,
      name: role,
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <ThemeProvider>
        <MemoryRouter initialEntries={[path]}>
          <App>
            <Routes>
              <Route path={RoutePaths.board} element={<BoardPage />} />
            </Routes>
            <Location />
          </App>
        </MemoryRouter>
      </ThemeProvider>
    </Provider>,
  )
  return store
}

const location = () => screen.getByTestId('location').textContent
const selectedSegment = () =>
  document.querySelector('.ant-segmented-item-selected')?.textContent ?? null

beforeEach(() => {
  fetchMock.mockReset()
  listSearches.length = 0
  cycleTickets.current = 0
  cycleTickets.next = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('BoardPage: the cycle filter', () => {
  it('This week writes ?cycle=current and the next request carries it with view=active; All removes it', async () => {
    serve(() => json(200, { items: [ticket(1)], total: 1 }))
    renderAt('/board')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    expect(selectedSegment()).toBe('All')
    expect(listSearches[0].get('cycle')).toBeNull()

    fireEvent.click(screen.getByText('This week'))
    await waitFor(() => expect(location()).toBe('/board?cycle=current'))
    await waitFor(() => expect(listSearches.at(-1)!.get('cycle')).toBe('current'))
    expect(listSearches.at(-1)!.get('view')).toBe('active')

    fireEvent.click(screen.getByText('All'))
    await waitFor(() => expect(location()).toBe('/board'))
  })

  it('loading /board?cycle=next selects Next week (the URL round trip survives a reload)', async () => {
    serve(() => json(200, { items: [ticket(1)], total: 1 }))
    renderAt('/board?cycle=next')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    expect(selectedSegment()).toBe('Next week')
    expect(listSearches[0].get('cycle')).toBe('next')
  })

  it('an unrecognised key shows a closable tag; closing it returns to All', async () => {
    serve(() => json(200, { items: [ticket(1)], total: 1 }))
    renderAt('/board?cycle=2026-W45&area=FRONTEND')
    expect(await screen.findByText('Cycle: 2026-W45')).toBeInTheDocument()
    expect(selectedSegment()).toBeNull()
    const tag = screen.getByText('Cycle: 2026-W45').closest('.ant-tag')!
    fireEvent.click(tag.querySelector('.ant-tag-close-icon')!)
    await waitFor(() => expect(location()).toBe('/board?area=FRONTEND'))
  })

  it('?cycle=none shows "Not in a cycle"', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=none')
    expect(await screen.findByText('Not in a cycle')).toBeInTheDocument()
  })
})

describe('BoardPage: never the previous filter\'s tickets (WR-GAP-01)', () => {
  it('switching to This week shows a spinner, not the full board, until the week loads', async () => {
    let release: (r: Response) => void = () => {}
    serve((s) =>
      s.get('cycle') === 'current'
        ? new Promise<Response>((resolve) => (release = resolve))
        : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/board')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    fireEvent.click(screen.getByText('This week'))
    await waitFor(() => expect(listSearches.some((s) => s.get('cycle') === 'current')).toBe(true))
    expect(screen.queryByText('Ticket 1')).not.toBeInTheDocument()
    expect(document.querySelector('.ant-spin-spinning')).not.toBeNull()
    release(json(200, { items: [ticket(2)], total: 1 }))
    expect(await screen.findByText('Ticket 2')).toBeInTheDocument()
    expect(screen.queryByText('Ticket 1')).not.toBeInTheDocument()
  })

  it('a failing new filter shows the alert alone, without the previous board', async () => {
    serve((s) =>
      s.get('cycle') === 'next' ? json(500, { detail: 'boom' }) : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/board')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Next week'))
    expect(await screen.findByText("Couldn't load tickets.")).toBeInTheDocument()
    expect(screen.queryByText('Ticket 1')).not.toBeInTheDocument()
  })
})

describe('BoardPage: empty, invalid and error states', () => {
  it('this week with no tickets shows the Empty copy; a member gets no plan link', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=current')
    expect(await screen.findByText("Nothing in this week's cycle yet.")).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Plan this week' })).not.toBeInTheDocument()
    // The four empty columns are replaced, not shown under the Empty.
    expect(screen.queryByText('IN_PROGRESS')).not.toBeInTheDocument()
  })

  it('a lead gets Plan this week → /cycles?plan=1, and Plan next week → /cycles/next?plan=1', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=current', 'lead')
    expect(await screen.findByRole('link', { name: 'Plan this week' })).toHaveAttribute(
      'href',
      '/cycles?plan=1',
    )
    fireEvent.click(screen.getByText('Next week'))
    expect(await screen.findByText('Nothing planned for next week yet.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Plan next week' })).toHaveAttribute(
      'href',
      '/cycles/next?plan=1',
    )
  })

  it('a week whose tickets are all closed says so, with no plan link even for a lead (WR-GAP-03)', async () => {
    cycleTickets.current = 3
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=current', 'lead')
    expect(await screen.findByText("This week's cycle has no open tickets.")).toBeInTheDocument()
    expect(screen.queryByText("Nothing in this week's cycle yet.")).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Plan this week' })).not.toBeInTheDocument()
  })

  it('another filter that matches nothing in the week says "match these filters" (WR-GAP-03)', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=current&area=QA', 'lead')
    expect(
      await screen.findByText("No open tickets in this week's cycle match these filters."),
    ).toBeInTheDocument()
    expect(screen.queryByText("Nothing in this week's cycle yet.")).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Plan this week' })).not.toBeInTheDocument()
  })

  it('next week with tickets but none open says so (WR-GAP-03)', async () => {
    cycleTickets.next = 2
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board?cycle=next', 'lead')
    expect(await screen.findByText("Next week's cycle has no open tickets.")).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Plan next week' })).not.toBeInTheDocument()
  })

  it('All with no tickets keeps the board columns (no cycle Empty)', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board')
    await waitFor(() => expect(listSearches.length).toBeGreaterThan(0))
    await waitFor(() => expect(document.querySelector('.ant-spin-spinning')).toBeNull())
    expect(screen.queryByText("Nothing in this week's cycle yet.")).not.toBeInTheDocument()
  })

  it('422 invalid_cycle_key shows the warning; Show all tickets removes the param', async () => {
    serve((s) =>
      s.get('cycle') === 'W99'
        ? json(422, { detail: 'bad cycle', code: 'invalid_cycle_key' })
        : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/board?cycle=W99')
    expect(await screen.findByText("That cycle filter isn't valid.")).toBeInTheDocument()
    expect(screen.getByText('Cycle keys look like 2026-W46.')).toBeInTheDocument()
    expect(document.querySelector('.ant-alert-warning')).not.toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show all tickets' }))
    await waitFor(() => expect(location()).toBe('/board'))
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
  })

  it('a 422 for another filter value warns, and Show all tickets clears every filter (WR-GAP-02)', async () => {
    serve((s) =>
      s.get('assignee_id') !== null
        ? json(422, { detail: 'Request validation failed.', code: 'invalid_input' })
        : json(200, { items: [ticket(1)], total: 1 }),
    )
    renderAt('/board?assignee_id=abc&area=QA')
    expect(await screen.findByText("This filter isn't valid.")).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load tickets.")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Show all tickets' }))
    await waitFor(() => expect(location()).toBe('/board'))
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
  })

  it("a 500 shows Couldn't load tickets. and Reload tickets refetches", async () => {
    let fail = true
    serve(() => (fail ? json(500, { detail: 'boom' }) : json(200, { items: [ticket(1)], total: 1 })))
    renderAt('/board')
    expect(await screen.findByText("Couldn't load tickets.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    expect(document.querySelector('.ant-alert-error')).not.toBeNull()
    fail = false
    const before = listSearches.length
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    await waitFor(() => expect(listSearches.length).toBeGreaterThan(before))
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
  })
})

describe('BoardPage: a failed refetch of the same query keeps its board (WR-R2-04)', () => {
  it('the board stays under a non-blocking alert, and Reload tickets clears it', async () => {
    let fail = false
    serve(() => (fail ? json(500, { detail: 'boom' }) : json(200, { items: [ticket(1)], total: 1 })))
    const store = renderAt('/board')
    expect(await screen.findByText('Ticket 1')).toBeInTheDocument()
    // The refetch a drag or an edit triggers, and it fails.
    fail = true
    const before = listSearches.length
    act(() => {
      store.dispatch(rtkApi.util.invalidateTags([{ type: 'TicketList', id: 'LIST' }]))
    })
    await waitFor(() => expect(listSearches.length).toBeGreaterThan(before))
    expect(await screen.findByText("Couldn't refresh the tickets.")).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load tickets.")).not.toBeInTheDocument()
    expect(screen.getByText('Ticket 1')).toBeInTheDocument()
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    await waitFor(() =>
      expect(screen.queryByText("Couldn't refresh the tickets.")).not.toBeInTheDocument(),
    )
    expect(screen.getByText('Ticket 1')).toBeInTheDocument()
  })
})

describe('BoardPage: the header at 320 px (08-UAT seen in passing)', () => {
  it('the title row wraps, so New ticket drops below the title instead of widening the page', async () => {
    serve(() => json(200, { items: [], total: 0 }))
    renderAt('/board')
    const title = await screen.findByRole('heading', { level: 3, name: 'Board' })
    const row = title.parentElement as HTMLElement
    expect(row).toHaveStyle({ display: 'flex', flexWrap: 'wrap' })
    expect(row).toContainElement(screen.getByRole('button', { name: /New ticket/ }))
  })
})
