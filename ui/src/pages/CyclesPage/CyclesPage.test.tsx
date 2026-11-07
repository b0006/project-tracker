import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { CyclesPage } from './CyclesPage'

// AntD's Table, Select and Typography measure themselves; jsdom has no ResizeObserver.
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

const cycle = (over: Record<string, unknown> = {}) => ({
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
  ...over,
})

const W46 = cycle()
const W47 = cycle({
  id: 47,
  key: '2026-W47',
  iso_week: 47,
  status: 'planned',
  first_day: '2026-11-16',
  last_day: '2026-11-20',
  is_current: false,
  is_next: true,
})

const ticket = (id: number, over: Record<string, unknown> = {}) => ({
  id,
  key: `UL-${id}`,
  branch_name: `feat/UL-${id}-t`,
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
  cycle_key: '2026-W46',
  added_mid_cycle: false,
  carry_count: 0,
  ...over,
})

const TICKETS = [
  ticket(3, { status: 'DONE', assignees: [1] }),
  ticket(5, { status: 'TODO', priority: 'LOW', assignees: [1] }),
  ticket(7, { status: 'IN_PROGRESS', assignees: [1] }),
  ticket(9, { status: 'TODO', priority: 'URGENT' }),
]

const detail = (c: unknown, tickets: unknown[], counts = { tickets: 0, done: 0, unassigned: 0 }) => ({
  cycle: c,
  tickets,
  counts,
})

const USERS = [
  {
    id: 1,
    username: 'lena',
    name: 'Lena',
    role: 'lead',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
  },
]

type Handler = (path: string, init: { method: string; body: unknown; search: string }) =>
  | Response
  | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; search: string; body: unknown }[] = []

const serve = (handler: Handler) => {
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
    if (path === '/users') return json(200, USERS)
    if (path === '/cycles/current') return json(200, detail(W46, []))
    if (path === '/cycles/next') return json(200, detail(W47, []))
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
  store.dispatch(setUser({ ...USERS[0], id: role === 'lead' ? 1 : 2, role } as User))
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route path={RoutePaths.cycles} element={<CyclesPage />} />
            <Route path={RoutePaths.cycle} element={<CyclesPage />} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const selectedSegment = () =>
  document.querySelector('.ant-segmented-item-selected')?.textContent ?? null

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('CyclesPage: this week, next week, unknown keys', () => {
  it('shows this week with its key, Mon–Fri range, Active tag, count line and rows in status order', async () => {
    serve((path) =>
      path === '/cycles/current'
        ? json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: 1 }))
        : undefined,
    )
    renderAt('/cycles')

    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
    expect(screen.getByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    expect(screen.getByText('Active').closest('.ant-tag')).toHaveClass('ant-tag-success')
    expect(screen.getByText('4 tickets · 1 done · 1 unassigned')).toBeInTheDocument()
    expect(screen.getByRole('radiogroup', { name: 'Cycle' })).toBeInTheDocument()
    expect(selectedSegment()).toBe('This week')

    const keys = screen
      .getAllByRole('row')
      .slice(1)
      .map((r) => within(r).getByText(/^UL-\d+$/).textContent)
    // TODO (URGENT, then LOW) → IN_PROGRESS → DONE.
    expect(keys).toEqual(['UL-9', 'UL-5', 'UL-7', 'UL-3'])
    const unassignedRow = screen.getAllByRole('row').find((r) => r.textContent?.includes('UL-9'))!
    expect(within(unassignedRow).getByText('—')).toBeInTheDocument()
    expect(within(unassignedRow).getByRole('link', { name: 'Ticket 9' })).toHaveAttribute(
      'href',
      '/tickets/UL-9',
    )
  })

  it('pluralizes a single ticket', async () => {
    serve((path) =>
      path === '/cycles/current'
        ? json(200, detail(W46, [TICKETS[0]], { tickets: 1, done: 1, unassigned: 0 }))
        : undefined,
    )
    renderAt('/cycles')
    expect(await screen.findByText('1 ticket · 1 done · 0 unassigned')).toBeInTheDocument()
  })

  it('/cycles/next selects Next week, shows Planned and drops "unassigned" from the count line', async () => {
    serve((path) =>
      path === '/cycles/next'
        ? json(200, detail(W47, [ticket(11)], { tickets: 1, done: 0, unassigned: 1 }))
        : undefined,
    )
    renderAt('/cycles/next')

    expect(await screen.findByRole('heading', { name: 'Next week' })).toBeInTheDocument()
    expect(screen.getByText('2026-W47 · Nov 16–20')).toBeInTheDocument()
    expect(screen.getByText('Planned').closest('.ant-tag')).not.toHaveClass('ant-tag-success')
    expect(screen.getByText('1 ticket · 0 done')).toBeInTheDocument()
    expect(selectedSegment()).toBe('Next week')
  })

  it('a key equal to the current cycle selects This week', async () => {
    serve((path) =>
      path === '/cycles/2026-W46' ? json(200, detail(W46, [], { tickets: 0, done: 0, unassigned: 0 })) : undefined,
    )
    renderAt('/cycles/2026-W46')
    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
    expect(selectedSegment()).toBe('This week')
  })

  it('the Segmented navigates between this week and next week', async () => {
    serve(() => undefined)
    renderAt('/cycles')
    await screen.findByRole('heading', { name: 'This week' })
    fireEvent.click(screen.getByText('Next week'))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/cycles/next'))
    expect(await screen.findByRole('heading', { name: 'Next week' })).toBeInTheDocument()
  })

  it('an empty week shows the member copy and no count line', async () => {
    serve(() => undefined)
    renderAt('/cycles')
    expect(await screen.findByText('Nothing in this cycle yet')).toBeInTheDocument()
    expect(
      screen.getByText('Your lead plans the week. Anything you move to IN_PROGRESS joins it on its own.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/0 tickets/)).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('an empty next week shows the lead copy to a lead', async () => {
    serve(() => undefined)
    renderAt('/cycles/next', 'lead')
    expect(await screen.findByText('Nothing planned for next week yet')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Plan it now, or let it fill on its own: unfinished work from this week carries over when the week ends.',
      ),
    ).toBeInTheDocument()
  })

  it('/cycles/2026-W99 shows the 404 Result with Go to this week', async () => {
    serve((path) =>
      path === '/cycles/2026-W99'
        ? json(422, { detail: 'bad key', code: 'invalid_cycle_key' })
        : undefined,
    )
    renderAt('/cycles/2026-W99')
    expect(await screen.findByText('Cycle not found')).toBeInTheDocument()
    expect(
      screen.getByText(
        'There\'s no cycle “2026-W99”. Only this week, next week and past cycles exist, and keys look like 2026-W46.',
      ),
    ).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Go to this week' }))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/cycles$/))
  })

  it('a 500 shows the reload Alert, and Reload cycle refetches', async () => {
    let calls = 0
    serve((path) => {
      if (path !== '/cycles/current') return undefined
      calls += 1
      return calls === 1
        ? json(500, { detail: 'boom' })
        : json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: 1 }))
    })
    renderAt('/cycles')
    expect(await screen.findByText("Couldn't load this cycle.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload cycle' }))
    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
  })
})

describe('CyclesPage: Unassigned in this cycle', () => {
  const unassigned = (items: unknown[]) => json(200, { cycle: W46, items })

  it('lists the free tickets with Take; a take posts /tickets/UL-9/take and the row leaves the card', async () => {
    let taken = false
    serve((path, { method }) => {
      if (path === '/cycles/current') {
        return json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: taken ? 0 : 1 }))
      }
      if (path === '/cycles/2026-W46/unassigned') {
        return unassigned(taken ? [] : [ticket(9, { priority: 'URGENT', area: 'BACKEND' })])
      }
      if (path === '/tickets/UL-9/take' && method === 'POST') {
        taken = true
        return json(200, ticket(9, { assignees: [2] }))
      }
      return undefined
    })
    renderAt('/cycles')

    const card = (await screen.findByText('Unassigned in this cycle')).closest('.ant-card') as HTMLElement
    expect(await within(card).findByText('(1)')).toBeInTheDocument()
    expect(within(card).getByText('UL-9')).toBeInTheDocument()
    expect(within(card).getByText('URGENT')).toBeInTheDocument()
    expect(within(card).getByText('BACKEND')).toBeInTheDocument()

    fireEvent.click(within(card).getByRole('button', { name: 'Take UL-9: Ticket 9' }))
    expect(await screen.findByText('UL-9 is yours.')).toBeInTheDocument()
    expect(requests.some((r) => r.method === 'POST' && r.path === '/tickets/UL-9/take')).toBe(true)
    expect(await within(card).findByText('Everything in this cycle has an owner.')).toBeInTheDocument()
    expect(within(card).queryByText('UL-9')).not.toBeInTheDocument()
    expect(within(card).getByText('(0)')).toBeInTheDocument()
  })

  it('a lost race refetches the list, then warns', async () => {
    let unassignedCalls = 0
    serve((path, { method }) => {
      if (path === '/cycles/current') {
        return json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: 1 }))
      }
      if (path === '/cycles/2026-W46/unassigned') {
        unassignedCalls += 1
        return unassigned(unassignedCalls === 1 ? [ticket(9)] : [])
      }
      if (path === '/tickets/UL-9/take' && method === 'POST') {
        return json(409, { detail: 'taken', code: 'already_taken' })
      }
      return undefined
    })
    renderAt('/cycles')
    const card = (await screen.findByText('Unassigned in this cycle')).closest('.ant-card') as HTMLElement
    fireEvent.click(await within(card).findByRole('button', { name: 'Take UL-9: Ticket 9' }))
    expect(
      await screen.findByText('Someone else already took this ticket. Pick another one.'),
    ).toBeInTheDocument()
    expect(await within(card).findByText('Everything in this cycle has an owner.')).toBeInTheDocument()
    expect(unassignedCalls).toBeGreaterThanOrEqual(2)
  })

  it('an unassigned load error stays inside the card while the table still renders', async () => {
    let calls = 0
    serve((path) => {
      if (path === '/cycles/current') {
        return json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: 1 }))
      }
      if (path === '/cycles/2026-W46/unassigned') {
        calls += 1
        return calls === 1 ? json(500, { detail: 'boom' }) : unassigned([ticket(9)])
      }
      return undefined
    })
    renderAt('/cycles')
    const card = (await screen.findByText('Unassigned in this cycle')).closest('.ant-card') as HTMLElement
    expect(await within(card).findByText("Couldn't load unassigned tickets.")).toBeInTheDocument()
    expect(screen.getByRole('table')).toBeInTheDocument()
    fireEvent.click(within(card).getByRole('button', { name: 'Reload unassigned tickets' }))
    expect(await within(card).findByText('UL-9')).toBeInTheDocument()
  })

  it('next week has no Unassigned card', async () => {
    serve((path) =>
      path === '/cycles/next'
        ? json(200, detail(W47, [ticket(11)], { tickets: 1, done: 0, unassigned: 1 }))
        : undefined,
    )
    renderAt('/cycles/next')
    expect(await screen.findByRole('heading', { name: 'Next week' })).toBeInTheDocument()
    expect(screen.queryByText('Unassigned in this cycle')).not.toBeInTheDocument()
    expect(requests.some((r) => r.path.endsWith('/unassigned'))).toBe(false)
  })
})
