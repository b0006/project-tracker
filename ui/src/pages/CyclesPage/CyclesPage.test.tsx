import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { CyclesPage } from './CyclesPage'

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
  ticket(9, {
    status: 'TODO',
    priority: 'URGENT',
    readiness: { ready: true, blocked_by: [], blocks_count: 2 },
  }),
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
    if (path === '/cycles') return json(200, { items: [] })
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

// jsdom never ends AntD's leave animation, so a closed modal stays in the DOM with `-leave`.
const openDialogs = () => screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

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
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const cells = within(unassignedRow).getAllByRole('cell')
    expect(cells[headers.indexOf('Assignees')]).toHaveTextContent(/^—$/)
    // Phase 9: the Readiness column after Status, from the row's readiness.
    expect(headers.indexOf('Readiness')).toBe(headers.indexOf('Status') + 1)
    expect(cells[headers.indexOf('Readiness')]).toHaveTextContent(/^ReadyBlocks 2$/)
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

describe('CyclesPage: the key is checked before any request (CR-UI-01)', () => {
  it.each(['/cycles/..%2Fhealth', '/cycles/..%2F..%2Fmcp%2F', '/cycles/abc', '/cycles/2026-W4'])(
    '%s shows Cycle not found and sends no request',
    async (path) => {
      // A same-origin GET behind the traversal would answer 200 with a body that is no cycle.
      serve((p) => (p === '/health' || p.startsWith('/mcp') ? json(200, { status: 'ok' }) : undefined))
      renderAt(path, 'lead')
      expect(await screen.findByText('Cycle not found')).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Go to this week' })).toBeInTheDocument()
      await act(async () => {})
      expect(requests).toEqual([])
    },
  )

  it('a lowercase key is sent with an uppercase W', async () => {
    serve((path) =>
      path === '/cycles/2026-W46' ? json(200, detail(W46, [], { tickets: 0, done: 0, unassigned: 0 })) : undefined,
    )
    renderAt('/cycles/2026-w46')
    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
    expect(requests.some((r) => r.path === '/cycles/2026-w46')).toBe(false)
  })

  it('a 200 body without a cycle shows the reload Alert instead of crashing', async () => {
    serve((path) => (path === '/cycles/current' ? json(200, { status: 'ok' }) : undefined))
    renderAt('/cycles')
    expect(await screen.findByText("Couldn't load this cycle.")).toBeInTheDocument()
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

describe('CyclesPage: lead Plan mode', () => {
  const IN_CYCLE = [ticket(5, { assignees: [1] })]
  const CANDIDATES = [ticket(3, { cycle_key: null }), ticket(7, { cycle_key: null }), ticket(42, { cycle_key: null })]
  const planItem = (id: number, action: 'add' | 'remove' | 'skip', reason: string | null = null) => ({
    ticket_id: id,
    key: `UL-${id}`,
    title: `Ticket ${id}`,
    action,
    reason,
  })

  const servePlan = (onPlan?: (body: { add: string[]; remove: string[]; apply: boolean }) => Response) =>
    serve((path, { method, body }) => {
      if (path === '/cycles/current') {
        return json(200, detail(W46, IN_CYCLE, { tickets: 1, done: 0, unassigned: 0 }))
      }
      if (path === '/cycles/2026-W46/unassigned') return json(200, { cycle: W46, items: [] })
      if (path === '/tickets' && method === 'GET') {
        return json(200, { items: CANDIDATES, total: 3, limit: 200, offset: 0 })
      }
      if (path === '/cycles/2026-W46/plan' && method === 'POST') {
        const b = body as { add: string[]; remove: string[]; apply: boolean }
        if (onPlan) return onPlan(b)
        const items = [
          ...b.add.map((k) => planItem(Number(k.slice(3)), 'add')),
          ...b.remove.map((k) => planItem(Number(k.slice(3)), 'remove')),
        ]
        return json(200, {
          cycle: W46,
          items,
          applied: b.apply,
          added: b.add.length,
          removed: b.remove.length,
          skipped: 0,
        })
      }
      return undefined
    })

  const rowOf = (key: string) => screen.getByText(key).closest('tr') as HTMLElement
  const location = () => screen.getByTestId('location').textContent ?? ''
  const planBodies = () =>
    requests.filter((r) => r.method === 'POST' && r.path === '/cycles/2026-W46/plan').map((r) => r.body)

  it('pick → Review changes (apply: false) → Apply plan (apply: true, same refs) → leaves Plan mode', async () => {
    servePlan()
    renderAt('/cycles', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: /Plan cycle/ }))

    expect(await screen.findByText('Planning 2026-W46')).toBeInTheDocument()
    expect(location()).toBe('/cycles?plan=1')
    expect(screen.queryByRole('button', { name: /Plan cycle/ })).not.toBeInTheDocument()
    expect(screen.getByText('No changes yet')).toHaveAttribute('aria-live', 'polite')
    expect(screen.getByRole('button', { name: 'Review changes' })).toBeDisabled()
    expect(
      screen.getByText('Pick tickets to add or remove, then review. Nothing changes until you apply.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Unassigned in this cycle')).not.toBeInTheDocument()

    fireEvent.click(within(await waitFor(() => rowOf('UL-3'))).getByRole('checkbox'))
    fireEvent.click(within(rowOf('UL-7')).getByRole('checkbox'))
    await waitFor(() => expect(location()).toBe('/cycles?plan=1&add=UL-3%2CUL-7'))
    expect(screen.getByText('2 to add · 0 to remove')).toBeInTheDocument()
    expect(within(rowOf('UL-3')).getByText('Will add')).toBeInTheDocument()

    const remove = within(rowOf('UL-5')).getByRole('button', { name: 'Remove UL-5: Ticket 5' })
    expect(remove).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(remove)
    const undo = await within(rowOf('UL-5')).findByRole('button', { name: 'Undo removing UL-5: Ticket 5' })
    expect(undo).toHaveAttribute('aria-pressed', 'true')
    expect(undo).toHaveTextContent('Undo')
    expect(within(rowOf('UL-5')).getByText('Will remove')).toBeInTheDocument()
    expect(screen.getByText('2 to add · 1 to remove')).toBeInTheDocument()
    expect(location()).toContain('remove=UL-5')

    fireEvent.click(screen.getByRole('button', { name: 'Review changes' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Review plan for 2026-W46')).toBeInTheDocument()
    expect(within(dialog).getByText('Will add (2)')).toBeInTheDocument()
    expect(within(dialog).getByText('Will remove (1)')).toBeInTheDocument()
    expect(within(dialog).queryByText(/^Skipped/)).not.toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply plan' }))
    expect(await screen.findByText('Plan applied: 2 added, 1 removed.')).toBeInTheDocument()
    expect(planBodies()).toEqual([
      { add: ['UL-3', 'UL-7'], remove: ['UL-5'], apply: false },
      { add: ['UL-3', 'UL-7'], remove: ['UL-5'], apply: true },
    ])
    await waitFor(() => expect(location()).toBe('/cycles'))
    expect(screen.queryByText('Planning 2026-W46')).not.toBeInTheDocument()
  }, 15000)

  it('a deep link opens Plan mode with UL-42 preselected for a lead', async () => {
    servePlan()
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    expect(await screen.findByText('Planning 2026-W46')).toBeInTheDocument()
    expect(screen.getByText('1 to add · 0 to remove')).toBeInTheDocument()
    await waitFor(() => expect(within(rowOf('UL-42')).getByRole('checkbox')).toBeChecked())
  })

  it('a member ignores ?plan=1: no Plan control, no candidates request', async () => {
    servePlan()
    renderAt('/cycles?plan=1&add=UL-42', 'member')
    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
    expect(screen.queryByText(/Planning/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Plan cycle/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Remove UL-/ })).not.toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 20))
    expect(requests.some((r) => r.path === '/tickets')).toBe(false)
  })

  it('Exit plan mode asks before discarding picks, and leaves at once without picks', async () => {
    servePlan()
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    // Closed confirms may linger in jsdom (no animation end), so always act on the newest one.
    const last = (name: string) => {
      const all = screen.getAllByRole('button', { name })
      return all[all.length - 1]
    }
    fireEvent.click(await screen.findByRole('button', { name: 'Exit plan mode' }))
    expect((await screen.findAllByText('Discard your plan changes?')).length).toBeGreaterThan(0)
    expect(screen.getAllByText("You picked 1 change that hasn't been applied.").length).toBeGreaterThan(0)
    fireEvent.click(last('Keep planning'))
    await new Promise((r) => setTimeout(r, 20))
    expect(location()).toBe('/cycles?plan=1&add=UL-42')

    const keepButtons = screen.queryAllByRole('button', { name: 'Keep planning' }).length
    fireEvent.click(screen.getByRole('button', { name: 'Exit plan mode' }))
    await waitFor(() =>
      expect(screen.queryAllByRole('button', { name: 'Keep planning' }).length).toBeGreaterThan(keepButtons),
    )
    fireEvent.click(last('Discard changes'))
    await waitFor(() => expect(location()).toBe('/cycles'))

    fireEvent.click(await screen.findByRole('button', { name: /Plan cycle/ }))
    const before = screen.queryAllByRole('button', { name: 'Keep planning' }).length
    fireEvent.click(await screen.findByRole('button', { name: 'Exit plan mode' }))
    await waitFor(() => expect(location()).toBe('/cycles'))
    expect(screen.queryAllByRole('button', { name: 'Keep planning' }).length).toBeLessThanOrEqual(before)
  }, 15000)

  it('a link with a bad ref and a both-lists key warns, and the preview sends only the clean picks (WR-UI-03)', async () => {
    servePlan()
    renderAt('/cycles?plan=1&add=UL-42,foo,UL-5&remove=UL-5', 'lead')
    expect(await screen.findByText('Some picks from the link were left out.')).toBeInTheDocument()
    expect(screen.getByText('“foo” isn\'t a ticket key.')).toBeInTheDocument()
    expect(
      screen.getByText('UL-5 was in both the add and the remove list. Pick it again to add or remove it.'),
    ).toBeInTheDocument()
    expect(screen.getByText('1 to add · 0 to remove')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Review changes' }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(planBodies()).toEqual([{ add: ['UL-42'], remove: [], apply: false }])
  })

  it('a double click on Review changes sends one preview (WR-UI-05)', async () => {
    servePlan()
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    const review = await screen.findByRole('button', { name: 'Review changes' })
    act(() => {
      fireEvent.click(review)
      fireEvent.click(review)
    })
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(planBodies()).toHaveLength(1)
  })

  it('invalid_plan from the server has its own copy (WR-UI-03)', async () => {
    servePlan(() => json(422, { detail: 'bad', code: 'invalid_plan' }))
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Review changes' }))
    expect(
      await screen.findByText(
        "That plan can't be applied. A ticket can't be both added and removed, and each list takes at most 200 tickets.",
      ),
    ).toBeInTheDocument()
  })

  it('a preview error toasts the mapped copy and keeps the picks', async () => {
    servePlan(() => json(422, { detail: 'bad', code: 'invalid_ticket_key' }))
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Review changes' }))
    expect(await screen.findByText('Use a ticket key like UL-42, or just the number.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(location()).toBe('/cycles?plan=1&add=UL-42')
  })

  it('a demoted lead gets the forbidden toast, and Plan mode disappears once the role flips', async () => {
    servePlan(() => json(403, { detail: 'nope', code: 'forbidden' }))
    const store = renderAt('/cycles?plan=1&add=UL-42', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Review changes' }))
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    // The base query re-reads /auth/me on `forbidden`; the auth slice then holds a member.
    act(() => {
      store.dispatch(setUser({ ...USERS[0], role: 'member' } as User))
    })
    await waitFor(() => expect(screen.queryByText('Planning 2026-W46')).not.toBeInTheDocument())
    expect(screen.queryByRole('button', { name: /Plan cycle/ })).not.toBeInTheDocument()
  })

  it('a preview dropped by leaving Plan mode never pops open again on the next Plan cycle (WR-UI-01)', async () => {
    servePlan()
    const store = renderAt('/cycles?plan=1&add=UL-42', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Review changes' }))
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    // The role flips away and back (or the lead leaves and returns) with the modal still open.
    act(() => {
      store.dispatch(setUser({ ...USERS[0], role: 'member' } as User))
    })
    await waitFor(() => expect(screen.queryByText('Planning 2026-W46')).not.toBeInTheDocument())
    act(() => {
      store.dispatch(setUser({ ...USERS[0], role: 'lead' } as User))
    })
    expect(await screen.findByText('Planning 2026-W46')).toBeInTheDocument()
    await act(async () => {})
    expect(openDialogs()).toEqual([])
  })

  it('when "current" turns into the next week after the preview, the preview is dropped, not applied there (WR-UI-01)', async () => {
    let currentCalls = 0
    const W47_ACTIVE = { ...W47, status: 'active', is_current: true, is_next: false }
    serve((path, { method, body }) => {
      if (path === '/cycles/current') {
        currentCalls += 1
        // The preview invalidates 'cycles'; the refetch lands after the Monday rollover.
        return currentCalls === 1
          ? json(200, detail(W46, IN_CYCLE, { tickets: 1, done: 0, unassigned: 0 }))
          : json(200, detail(W47_ACTIVE, [], { tickets: 0, done: 0, unassigned: 0 }))
      }
      if (path === '/tickets' && method === 'GET') {
        return json(200, { items: CANDIDATES, total: 3, limit: 200, offset: 0 })
      }
      if (path.endsWith('/plan') && method === 'POST') {
        const b = body as { add: string[]; remove: string[]; apply: boolean }
        return json(200, {
          cycle: W46,
          items: b.add.map((k) => planItem(Number(k.slice(3)), 'add')),
          applied: b.apply,
          added: b.add.length,
          removed: 0,
          skipped: 0,
        })
      }
      return undefined
    })
    renderAt('/cycles?plan=1&add=UL-42', 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Review changes' }))
    expect(await screen.findByText('Planning 2026-W47')).toBeInTheDocument()
    await act(async () => {})
    expect(openDialogs()).toEqual([])
    expect(screen.queryByText('Review plan for 2026-W47')).not.toBeInTheDocument()
    expect(requests.filter((r) => r.path.endsWith('/plan')).map((r) => r.path)).toEqual([
      '/cycles/2026-W46/plan',
    ])
  })

  it('the empty-week lead button enters Plan mode', async () => {
    serve((path, { method }) => {
      if (path === '/tickets' && method === 'GET') {
        return json(200, { items: CANDIDATES, total: 3, limit: 200, offset: 0 })
      }
      return undefined
    })
    renderAt('/cycles', 'lead')
    expect(await screen.findByText('Nothing in this cycle yet')).toBeInTheDocument()
    const buttons = screen.getAllByRole('button', { name: /Plan cycle/ })
    fireEvent.click(buttons[buttons.length - 1])
    expect(await screen.findByText('Planning 2026-W46')).toBeInTheDocument()
  })
})

describe('CyclesPage: Close cycle, past cycles and history', () => {
  const W45 = cycle({
    id: 45,
    key: '2026-W45',
    iso_week: 45,
    status: 'closed',
    starts_at: '2026-11-01T21:00:00Z',
    ends_at: '2026-11-08T21:00:00Z',
    first_day: '2026-11-02',
    last_day: '2026-11-06',
    closed_at: '2026-11-05T12:00:00Z',
    is_current: false,
  })
  const W44 = cycle({
    id: 44,
    key: '2026-W44',
    iso_week: 44,
    status: 'closed',
    first_day: '2026-10-26',
    last_day: '2026-10-30',
    closed_at: '2026-11-01T21:00:00Z',
    ends_at: '2026-11-01T21:00:00Z',
    is_current: false,
  })
  const historyRow = (id: number, over: Record<string, unknown> = {}) => ({
    ticket_id: id,
    key: `UL-${id}`,
    title: `Ticket ${id}`,
    status: 'DONE',
    assignees: [],
    added_at: '2026-11-02T09:00:00Z',
    added_mid_cycle: false,
    outcome: 'done',
    carried_to: null,
    removed_at: null,
    ...over,
  })

  const servePast = () =>
    serve((path) => {
      if (path === '/cycles/current') {
        return json(200, detail(W46, TICKETS, { tickets: 4, done: 1, unassigned: 1 }))
      }
      if (path === '/cycles/2026-W46/unassigned') return json(200, { cycle: W46, items: [] })
      if (path === '/cycles') return json(200, { items: [W45, W44] })
      if (path === '/cycles/2026-W45') return json(200, detail(W45, [], { tickets: 0, done: 0, unassigned: 0 }))
      if (path === '/cycles/2026-W45/history') {
        return json(200, {
          cycle: W45,
          planned: [historyRow(1)],
          added_mid_cycle: [],
          done: [historyRow(1)],
          slipped: [],
          removed: [],
          summary: null,
        })
      }
      return undefined
    })

  it('a lead sees Close cycle beside Plan cycle on this week only', async () => {
    servePast()
    renderAt('/cycles', 'lead')
    expect(await screen.findByRole('button', { name: /Plan cycle/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Close cycle/ })).toHaveClass('ant-btn-dangerous')
  })

  it('next week offers Plan cycle but no Close cycle; members see neither', async () => {
    servePast()
    renderAt('/cycles/next', 'lead')
    // The header and the empty state each offer Plan cycle on an empty next week.
    expect((await screen.findAllByRole('button', { name: /Plan cycle/ })).length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: /Close cycle/ })).not.toBeInTheDocument()
  })

  it('a member sees no Plan or Close controls on this week', async () => {
    servePast()
    renderAt('/cycles', 'member')
    expect(await screen.findByRole('heading', { name: 'This week' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Plan cycle/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Close cycle/ })).not.toBeInTheDocument()
  })

  it('the Past cycles select lists closed weeks newest first and navigates to one', async () => {
    servePast()
    renderAt('/cycles')
    await screen.findByRole('heading', { name: 'This week' })
    const list = requests.find((r) => r.path === '/cycles')
    expect(new URLSearchParams(list?.search).get('status')).toBe('closed')
    expect(new URLSearchParams(list?.search).get('limit')).toBe('20')

    fireEvent.mouseDown(screen.getByRole('combobox'))
    await screen.findByTitle('2026-W45 · Nov 2–6')
    const options = [...document.querySelectorAll('.ant-select-item-option')]
    expect(options.map((o) => o.textContent)).toEqual(['2026-W45 · Nov 2–6', '2026-W44 · Oct 26–30'])
    fireEvent.click(await screen.findByTitle('2026-W45 · Nov 2–6'))
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/cycles/2026-W45'))
  })

  it('the Past cycles select says when there are none', async () => {
    serve(() => undefined)
    renderAt('/cycles')
    await screen.findByRole('heading', { name: 'This week' })
    fireEvent.mouseDown(screen.getByRole('combobox'))
    expect(await screen.findByText('No past cycles yet.')).toBeInTheDocument()
  })

  it('a closed cycle shows its range, Closed tag, closed-early meta and the history, with no lead controls', async () => {
    servePast()
    renderAt('/cycles/2026-W45?plan=1', 'lead')
    expect(await screen.findByRole('heading', { name: '2026-W45' })).toBeInTheDocument()
    expect(screen.getByText('Nov 2–6')).toBeInTheDocument()
    expect(screen.getByText('Closed').closest('.ant-tag')).not.toHaveClass('ant-tag-success')
    expect(screen.getByText('Closed Nov 5, 2026 · closed early')).toBeInTheDocument()
    expect(await screen.findByRole('tab', { name: 'Planned (1)' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Plan cycle/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Close cycle/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Take/ })).not.toBeInTheDocument()
    expect(screen.queryByText(/Planning/)).not.toBeInTheDocument()
    expect(screen.queryByText('Unassigned in this cycle')).not.toBeInTheDocument()
    expect(selectedSegment()).toBeNull()
  })

  it('a cycle closed on time has no "closed early"', async () => {
    serve((path) => {
      if (path === '/cycles/2026-W44') return json(200, detail(W44, []))
      if (path === '/cycles/2026-W44/history') {
        return json(200, { cycle: W44, planned: [], added_mid_cycle: [], done: [], slipped: [], removed: [], summary: null })
      }
      return undefined
    })
    renderAt('/cycles/2026-W44')
    expect(await screen.findByRole('heading', { name: '2026-W44' })).toBeInTheDocument()
    expect(screen.getByText(/^Closed Nov 1, 2026$|^Closed Nov 2, 2026$/)).toBeInTheDocument()
    expect(screen.queryByText(/closed early/)).not.toBeInTheDocument()
  })
})
