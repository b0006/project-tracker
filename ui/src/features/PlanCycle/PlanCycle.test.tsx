import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PlanResult } from '@/entities/Cycle'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PlanCandidates, PlanReviewModal, usePlanMode } from './index'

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

// AntD's Table and Modal measure themselves; jsdom has no ResizeObserver.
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

const user = (role: 'lead' | 'member'): User =>
  ({
    id: role === 'lead' ? 1 : 2,
    username: role,
    name: role,
    role,
    is_active: true,
    must_change_password: false,
    avatar_color: null,
  }) as User

const makeStore = (role: 'lead' | 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(user(role)))
  return store
}

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const wrap = (role: 'lead' | 'member', path: string) => {
  const store = makeStore(role)
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          {children}
          <Location />
        </App>
      </MemoryRouter>
    </Provider>
  )
  return { store, Wrapper }
}

const ticket = (id: number, title = `Ticket ${id}`) => ({
  id,
  key: `UL-${id}`,
  branch_name: `feat/UL-${id}-t`,
  title,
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

const fetchMock = vi.fn()
const bodies: unknown[] = []

beforeEach(() => {
  fetchMock.mockReset()
  bodies.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('usePlanMode', () => {
  it('is inactive for a member even with ?plan=1 in the URL', () => {
    const { Wrapper } = wrap('member', '/cycles?plan=1&add=UL-42')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    expect(result.current.active).toBe(false)
    expect(result.current.add).toEqual([])
  })

  it('reads a lead deep link, normalizes refs to keys and drops duplicates', () => {
    const { Wrapper } = wrap('lead', '/cycles?plan=1&add=ul-42,42,UL-7&remove=%2310')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    expect(result.current.active).toBe(true)
    expect(result.current.add).toEqual(['UL-42', 'UL-7'])
    expect(result.current.remove).toEqual(['UL-10'])
  })

  it('enter, toggle and exit keep the picks in the URL', () => {
    const { Wrapper } = wrap('lead', '/cycles')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    act(() => result.current.enter())
    expect(screen.getByTestId('location')).toHaveTextContent('/cycles?plan=1')
    act(() => result.current.toggleAdd('UL-3'))
    act(() => result.current.toggleAdd('UL-7'))
    act(() => result.current.toggleRemove('UL-5'))
    expect(result.current.add).toEqual(['UL-3', 'UL-7'])
    expect(result.current.remove).toEqual(['UL-5'])
    act(() => result.current.toggleAdd('UL-3'))
    expect(result.current.add).toEqual(['UL-7'])
    act(() => result.current.exit())
    expect(result.current.active).toBe(false)
    expect(screen.getByTestId('location')).toHaveTextContent(/^\/cycles$/)
  })

  it('leaves out refs that are no ticket key and reports them (WR-UI-03)', () => {
    const { Wrapper } = wrap('lead', '/cycles?plan=1&add=UL-42,foo&remove=bar,UL-5,foo')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    expect(result.current.add).toEqual(['UL-42'])
    expect(result.current.remove).toEqual(['UL-5'])
    expect(result.current.ignored).toEqual({ invalid: ['foo', 'bar'], conflicts: [] })
  })

  it('leaves out a key found in both lists of a link and reports it (WR-UI-03)', () => {
    const { Wrapper } = wrap('lead', '/cycles?plan=1&add=UL-5,UL-7&remove=ul-5,UL-9')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    expect(result.current.add).toEqual(['UL-7'])
    expect(result.current.remove).toEqual(['UL-9'])
    expect(result.current.ignored).toEqual({ invalid: [], conflicts: ['UL-5'] })
  })

  it('the latest pick wins, and an edit writes the cleaned lists back to the URL (WR-UI-03)', () => {
    const { Wrapper } = wrap('lead', '/cycles?plan=1&add=UL-3,foo&remove=UL-5')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    act(() => result.current.toggleRemove('UL-3'))
    expect(result.current.add).toEqual([])
    expect(result.current.remove).toEqual(['UL-5', 'UL-3'])
    expect(result.current.ignored).toEqual({ invalid: [], conflicts: [] })
    act(() => result.current.setAdd(['UL-5']))
    expect(result.current.add).toEqual(['UL-5'])
    expect(result.current.remove).toEqual(['UL-3'])
    const url = new URL(screen.getByTestId('location').textContent ?? '', 'http://x')
    expect(Object.fromEntries(url.searchParams)).toEqual({ plan: '1', add: 'UL-5', remove: 'UL-3' })
  })

  it('enter takes a preset', () => {
    const { Wrapper } = wrap('lead', '/cycles/next')
    const { result } = renderHook(() => usePlanMode(), { wrapper: Wrapper })
    act(() => result.current.enter({ add: ['UL-42'] }))
    expect(result.current.add).toEqual(['UL-42'])
    expect(screen.getByTestId('location')).toHaveTextContent('/cycles/next?plan=1&add=UL-42')
  })
})

describe('PlanCandidates', () => {
  const list = (items: unknown[]) => json(200, { items, total: items.length, limit: 200, offset: 0 })
  const ticketCalls = () =>
    fetchMock.mock.calls
      .map(([input]) => new URL((input as Request).url))
      .filter((u) => u.pathname === '/api/v1/tickets')
  // Fresh Response per call: a body can be read only once. `/users` feeds the assignee names.
  const serveTickets = (...responses: (() => Response)[]) => {
    let n = 0
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL((input as Request).url).pathname
      if (path === '/api/v1/users') return json(200, [])
      const make = responses[Math.min(n, responses.length - 1)]
      n += 1
      return make()
    })
  }

  const renderCandidates = (selected: string[] = [], onChange = vi.fn()) => {
    const { Wrapper } = wrap('lead', '/cycles?plan=1')
    render(
      <Wrapper>
        <PlanCandidates active selected={selected} onChange={onChange} />
      </Wrapper>,
    )
    return onChange
  }

  it('loads open tickets outside a cycle (limit 200) and filters by title or exact key', async () => {
    serveTickets(() => list([ticket(3, 'Login page'), ticket(7, 'Signup flow'), ticket(70, 'Logout')]))
    renderCandidates(['UL-7'])
    expect(await screen.findByRole('heading', { name: 'Add tickets' })).toBeInTheDocument()
    expect(await screen.findByText('UL-3')).toBeInTheDocument()

    const [url] = ticketCalls()
    expect(url.searchParams.get('cycle')).toBe('none')
    expect(url.searchParams.get('status')).toBe('IDEA,BACKLOG,TODO,IN_PROGRESS,IN_REVIEW,BLOCKED')
    expect(url.searchParams.get('limit')).toBe('200')

    const row7 = screen.getByText('UL-7').closest('tr') as HTMLElement
    expect(within(row7).getByText('Will add')).toBeInTheDocument()
    expect(within(row7).getByRole('checkbox')).toBeChecked()

    const filter = screen.getByPlaceholderText('Filter by title or UL-42')
    fireEvent.change(filter, { target: { value: 'log' } })
    expect(screen.getByText('UL-3')).toBeInTheDocument()
    expect(screen.getByText('UL-70')).toBeInTheDocument()
    expect(screen.queryByText('UL-7')).not.toBeInTheDocument()

    fireEvent.change(filter, { target: { value: 'UL-7' } })
    expect(screen.getByText('UL-7')).toBeInTheDocument()
    expect(screen.queryByText('UL-70')).not.toBeInTheDocument()

    fireEvent.change(filter, { target: { value: '70' } })
    expect(screen.getByText('UL-70')).toBeInTheDocument()
    expect(screen.queryByText('UL-7')).not.toBeInTheDocument()
  })

  it('a checkbox adds the key and keeps picks hidden by the filter', async () => {
    serveTickets(() => list([ticket(3, 'Login page'), ticket(7, 'Signup flow')]))
    const onChange = renderCandidates(['UL-7'])
    await screen.findByText('UL-3')
    fireEvent.change(screen.getByPlaceholderText('Filter by title or UL-42'), {
      target: { value: 'login' },
    })
    fireEvent.click(within(screen.getByText('UL-3').closest('tr') as HTMLElement).getByRole('checkbox'))
    expect(onChange).toHaveBeenLastCalledWith(['UL-7', 'UL-3'])
  })

  it('names every candidate checkbox after its ticket (G-02-18)', async () => {
    serveTickets(() => list([ticket(3, 'Login page'), ticket(7, 'Signup flow')]))
    const onChange = renderCandidates(['UL-7'])
    const add3 = await screen.findByRole('checkbox', { name: 'Add UL-3 to the plan' })
    expect(add3).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Add UL-7 to the plan' })).toBeChecked()
    fireEvent.click(add3)
    expect(onChange).toHaveBeenLastCalledWith(['UL-7', 'UL-3'])
    // The header keeps AntD's "Select all": no selection checkbox is unnamed.
    const boxes = screen.getAllByRole('checkbox')
    expect(boxes).toHaveLength(3)
    for (const box of boxes) expect(box).toHaveAccessibleName()
  })

  it('shows the two empty copies', async () => {
    serveTickets(() => list([]))
    renderCandidates()
    expect(await screen.findByText('No open tickets outside a cycle.')).toBeInTheDocument()
  })

  it('shows the no-match copy with how to clear it', async () => {
    serveTickets(() => list([ticket(3, 'Login page')]))
    renderCandidates()
    await screen.findByText('UL-3')
    fireEvent.change(screen.getByPlaceholderText('Filter by title or UL-42'), {
      target: { value: 'zebra' },
    })
    expect(
      screen.getByText('No tickets match “zebra”. Clear the search to see all open tickets.'),
    ).toBeInTheDocument()
  })

  it('shows the error Alert with Reload tickets', async () => {
    serveTickets(
      () => json(500, { detail: 'boom' }),
      () => list([ticket(3)]),
    )
    renderCandidates()
    expect(await screen.findByText("Couldn't load tickets to add.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload tickets' }))
    expect(await screen.findByText('UL-3')).toBeInTheDocument()
  })

  it('sends nothing outside Plan mode', async () => {
    const { Wrapper } = wrap('lead', '/cycles')
    render(
      <Wrapper>
        <PlanCandidates active={false} selected={[]} onChange={vi.fn()} />
      </Wrapper>,
    )
    await new Promise((r) => setTimeout(r, 20))
    expect(ticketCalls()).toHaveLength(0)
  })
})

describe('PlanReviewModal', () => {
  const CYCLE = { key: '2026-W46' } as PlanResult['cycle']
  const item = (
    id: number | null,
    key: string,
    action: 'add' | 'remove' | 'skip',
    reason: string | null = null,
  ) => ({ ticket_id: id, key, title: id ? `Ticket ${id}` : null, action, reason })
  const preview = (items: ReturnType<typeof item>[]): PlanResult => ({
    cycle: CYCLE,
    items,
    applied: false,
    added: items.filter((i) => i.action === 'add').length,
    removed: items.filter((i) => i.action === 'remove').length,
    skipped: items.filter((i) => i.action === 'skip').length,
  })

  const renderModal = (p: PlanResult, add: string[], remove: string[]) => {
    const onClose = vi.fn()
    const onApplied = vi.fn()
    const { Wrapper } = wrap('lead', '/cycles?plan=1')
    render(
      <Wrapper>
        <PlanReviewModal
          open
          preview={{ cycleKey: CYCLE.key, add, remove, result: p }}
          onClose={onClose}
          onApplied={onApplied}
        />
      </Wrapper>,
    )
    return { onClose, onApplied }
  }

  const capture = (respond: (body: unknown) => Response) =>
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const body = JSON.parse(await req.clone().text())
      bodies.push(body)
      return respond(body)
    })

  it('shows the three sections with the skip reason copy, then applies the same body', async () => {
    const p = preview([
      item(3, 'UL-3', 'add'),
      item(7, 'UL-7', 'add'),
      item(5, 'UL-5', 'remove'),
      item(9, 'UL-9', 'skip', 'ticket_closed'),
      item(null, 'UL-404', 'skip', 'not_found'),
      item(11, 'UL-11', 'skip', 'something_new'),
    ])
    capture(() => json(200, { ...p, applied: true }))
    const { onApplied } = renderModal(p, ['UL-3', 'UL-7', 'UL-9', 'UL-404', 'UL-11'], ['UL-5'])

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Review plan for 2026-W46')).toBeInTheDocument()
    expect(within(dialog).getByText('Will add (2)')).toBeInTheDocument()
    expect(within(dialog).getByText('Will remove (1)')).toBeInTheDocument()
    expect(within(dialog).getByText('Skipped (3)')).toBeInTheDocument()
    expect(within(dialog).getByText('Already closed.')).toBeInTheDocument()
    expect(within(dialog).getByText('No such ticket.')).toBeInTheDocument()
    expect(within(dialog).getByText('Skipped.')).toBeInTheDocument()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply plan' }))
    expect(await screen.findByText('Plan applied: 2 added, 1 removed.')).toBeInTheDocument()
    expect(bodies).toEqual([
      { add: ['UL-3', 'UL-7', 'UL-9', 'UL-404', 'UL-11'], remove: ['UL-5'], apply: true },
    ])
    expect(onApplied).toHaveBeenCalledTimes(1)
  })

  it('drops the zero part of the toast and warns when the apply skipped more than the preview', async () => {
    const p = preview([item(3, 'UL-3', 'add'), item(7, 'UL-7', 'add')])
    capture(() =>
      json(200, { ...p, applied: true, added: 1, skipped: 1, items: [item(3, 'UL-3', 'add'), item(7, 'UL-7', 'skip', 'ticket_closed')] }),
    )
    renderModal(p, ['UL-3', 'UL-7'], [])
    expect(screen.queryByText(/^Skipped \(/)).not.toBeInTheDocument()
    fireEvent.click(await screen.findByRole('button', { name: 'Apply plan' }))
    expect(await screen.findByText('Plan applied: 1 added.')).toBeInTheDocument()
    expect(
      await screen.findByText('1 change was skipped because the ticket changed in the meantime.'),
    ).toBeInTheDocument()
  })

  it('uses the plural warning for several late skips', async () => {
    const p = preview([item(3, 'UL-3', 'add'), item(7, 'UL-7', 'add'), item(8, 'UL-8', 'remove')])
    capture(() => json(200, { ...p, applied: true, added: 1, removed: 0, skipped: 2 }))
    renderModal(p, ['UL-3', 'UL-7'], ['UL-8'])
    fireEvent.click(await screen.findByRole('button', { name: 'Apply plan' }))
    expect(
      await screen.findByText('2 changes were skipped because those tickets changed in the meantime.'),
    ).toBeInTheDocument()
  })

  it('an all-skipped preview says so and disables Apply', async () => {
    const p = preview([item(9, 'UL-9', 'skip', 'already_in_cycle')])
    renderModal(p, ['UL-9'], [])
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Nothing to apply. Every change was skipped.')).toBeInTheDocument()
    expect(within(dialog).getByText('Already in this cycle.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Apply plan' })).toBeDisabled()
  })

  it('an apply error shows the mapped copy and keeps the modal open', async () => {
    const p = preview([item(3, 'UL-3', 'add')])
    capture(() => json(409, { detail: 'past', code: 'cycle_read_only' }))
    const { onApplied, onClose } = renderModal(p, ['UL-3'], [])
    fireEvent.click(await screen.findByRole('button', { name: 'Apply plan' }))
    expect(await screen.findByText("Past cycles can't be changed.")).toBeInTheDocument()
    expect(onApplied).not.toHaveBeenCalled()
    expect(onClose).not.toHaveBeenCalled()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('a double click on Apply plan sends one apply, even before the loading state renders (WR-UI-05)', async () => {
    const p = preview([item(3, 'UL-3', 'add')])
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(async (input: unknown) => {
      bodies.push(JSON.parse(await (input as Request).clone().text()))
      return new Promise<Response>((resolve) => (release = resolve))
    })
    const { onApplied } = renderModal(p, ['UL-3'], [])
    const apply = await screen.findByRole('button', { name: 'Apply plan' })
    act(() => {
      fireEvent.click(apply)
      fireEvent.click(apply)
    })
    await waitFor(() => expect(apply).toHaveClass('ant-btn-loading'))
    fireEvent.click(apply)
    release(json(200, { ...p, applied: true }))
    expect(await screen.findByText('Plan applied: 1 added.')).toBeInTheDocument()
    // After a success the same preview can't be applied again while the modal closes.
    fireEvent.click(apply)
    await act(async () => {})
    expect(bodies).toHaveLength(1)
    expect(onApplied).toHaveBeenCalledTimes(1)
  })

  it('Back to editing closes without a request', async () => {
    const p = preview([item(3, 'UL-3', 'add')])
    const { onClose } = renderModal(p, ['UL-3'], [])
    fireEvent.click(await screen.findByRole('button', { name: 'Back to editing' }))
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
