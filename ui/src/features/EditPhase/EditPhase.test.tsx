import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { useGetPhaseQuery, type PhaseDetail } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken, type TicketResponse } from '@/shared/api'
import { DeletePhaseAction, PhaseStatusSelect } from './index'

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

// AntD's Select, Dropdown and Tooltip measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/**
 * Lets every pending request, state update and confirm render land before a "nothing" check.
 * Five `act` passes settle React and the RTK Query → fetch mock promise chain (microtasks only);
 * the last pass waits one timer turn too, for work AntD or rc-motion schedules with `setTimeout`.
 */
const flush = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => {})
  await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)))
}

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const ticket = (id: number, status = 'TODO') =>
  ({ id, key: `UL-${id}`, title: `Ticket ${id}`, status, priority: 'MEDIUM', assignees: [] }) as unknown as TicketResponse

const phase = (over: Partial<PhaseDetail> = {}): PhaseDetail => ({
  id: 5,
  num: '5',
  title: 'Каналы и сообщения — каналы и ЛС',
  theme: 'Каналы и сообщения',
  scope: ['каналы и ЛС'],
  is_backlog: false,
  area: 'FULLSTACK',
  status: 'TODO',
  optional: false,
  schedule: null,
  start_date: null,
  due_date: null,
  track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
  spec_labels: [],
  notes_md: null,
  goal: '',
  success_criteria: [],
  depends_on: [],
  blocks: [],
  ready: true,
  progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
  closed_at: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  revision: 7,
  tickets: [],
  ...over,
})

const lead = {
  id: 1,
  username: 'lead',
  name: 'Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

type Write = { method: string; path: string; body: unknown }

const fetchMock = vi.fn()
let gets: string[] = []
let writes: Write[] = []

beforeEach(() => {
  fetchMock.mockReset()
  gets = []
  writes = []
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

type WriteReply = { status: number; body?: unknown } | 'pending'

// Reads `currentData`, like PhasePage: during a refetch `data` is the last settled answer, while
// `currentData` is the cache entry that `updatePhase` writes its answer into.
const Harness = ({ num }: { num: string }) => {
  const { currentData: data } = useGetPhaseQuery({ num })
  if (!data) return null
  return (
    <>
      <PhaseStatusSelect phase={data} />
      <DeletePhaseAction phase={data} />
      <output aria-label="server status">{data.status}</output>
      <output aria-label="cached revision">{data.revision}</output>
    </>
  )
}

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

type PhaseReply = PhaseDetail | 'pending'

/**
 * `phases` answer GET /phases/{num} in turn (the last repeats; 'pending' never answers); `write`
 * answers PATCH and DELETE, in turn when it is a list (the last repeats).
 */
const renderHarness = (
  phases: PhaseDetail | [PhaseDetail, ...PhaseReply[]],
  write: WriteReply | WriteReply[] = { status: 200 },
) => {
  const queue: PhaseReply[] = Array.isArray(phases) ? [...phases] : [phases]
  const first = Array.isArray(phases) ? phases[0] : phases
  const writeQueue = Array.isArray(write) ? [...write] : [write]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(lead))
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'GET') {
      gets.push(path)
      if (path.startsWith('/phases/')) {
        const reply = queue.length > 1 ? queue.shift()! : queue[0]
        if (reply === 'pending') return new Promise<Response>(() => {})
        return json(200, reply)
      }
      return json(404, { detail: 'nope', code: 'not_found' })
    }
    const text = await req.clone().text()
    writes.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    const reply = writeQueue.length > 1 ? writeQueue.shift()! : writeQueue[0]
    if (reply === 'pending') return new Promise<Response>(() => {})
    if (reply.status === 204) return new Response(null, { status: 204 })
    const next = queue[0]
    return json(reply.status, reply.body ?? (next === 'pending' ? first : next))
  })
  const num = first.num
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[`/roadmap/${num}`]}>
        <App>
          <Routes>
            <Route path="/roadmap/:num" element={<Harness num={num} />} />
            <Route path="/roadmap" element={<p>Roadmap page</p>} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const statusSelect = () => screen.findByRole('combobox', { name: 'Phase status' })

const pickStatus = async (label: string) => {
  fireEvent.mouseDown(await statusSelect())
  const option = await waitFor(() => {
    const found = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.textContent === label,
    )
    expect(found).toBeDefined()
    return found as HTMLElement
  })
  fireEvent.click(option)
}

// The selected label renders inside the Select's root; the options live in a portal.
const shownStatus = () =>
  screen.queryByRole('combobox', { name: 'Phase status' })?.closest('.ant-select')?.textContent

const phaseGets = () => gets.filter((p) => p.startsWith('/phases/'))

describe('PhaseStatusSelect', () => {
  it('is labelled Phase status and offers To do, In progress and Done', async () => {
    renderHarness(phase())
    fireEvent.mouseDown(await statusSelect())
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent),
      ).toEqual(['To do', 'In progress', 'Done']),
    )
    expect(shownStatus()).toBe('To do')
  })

  it('PATCHes {status, revision} at once and toasts In progress', async () => {
    renderHarness([phase(), phase({ status: 'IN_PROGRESS', revision: 8 })])
    await pickStatus('In progress')
    expect(await screen.findByText('Phase 5 is now In progress.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { status: 'IN_PROGRESS', revision: 7 } },
    ])
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('marks a phase with no open tickets done with no confirm', async () => {
    renderHarness([phase({ status: 'IN_PROGRESS' }), phase({ status: 'DONE', revision: 8 })])
    await pickStatus('Done')
    expect(await screen.findByText('Phase 5 is done.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { status: 'DONE', revision: 7 } },
    ])
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('reopens a done phase with no confirm', async () => {
    renderHarness([
      phase({ status: 'DONE', progress: { done: 1, total: 4, open_tickets: 3, by_status: {} } }),
      phase({ status: 'TODO', revision: 8 }),
    ])
    await pickStatus('To do')
    expect(await screen.findByText('Phase 5 is now To do.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('asks before marking done with open tickets; Keep phase open sends nothing and reverts', async () => {
    renderHarness(
      phase({
        status: 'IN_PROGRESS',
        progress: { done: 2, total: 5, open_tickets: 3, by_status: {} },
      }),
    )
    await pickStatus('Done')
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getAllByText('Mark phase 5 done with 3 open tickets?').length).toBeGreaterThan(0)
    expect(
      within(dialog).getByText(
        'They stay in phase 5 with their current status. Move them to a later phase or close them when you can.',
      ),
    ).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep phase open' }))
    await flush()
    expect(writes).toEqual([])
    expect(shownStatus()).toBe('In progress')
  })

  it('Mark phase done sends the PATCH after the confirm', async () => {
    renderHarness([
      phase({
        status: 'IN_PROGRESS',
        progress: { done: 2, total: 5, open_tickets: 3, by_status: {} },
      }),
      phase({ status: 'DONE', revision: 8 }),
    ])
    await pickStatus('Done')
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Mark phase done' }))
    expect(await screen.findByText('Phase 5 is done.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { status: 'DONE', revision: 7 } },
    ])
  })

  it('shows the stale warning and refetches the phase on stale_phase', async () => {
    renderHarness(
      [phase(), phase({ status: 'DONE', revision: 9 })],
      { status: 409, body: { detail: 'x', code: 'stale_phase', revision: 9 } },
    )
    await pickStatus('In progress')
    expect(
      await screen.findByText(
        "Someone else changed this phase. It's reloaded; set the status again if you still need to.",
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(phaseGets().length).toBe(2))
    await waitFor(() => expect(shownStatus()).toBe('Done'))
  })

  it('shows the mapped copy for any other error and goes back to the server status', async () => {
    renderHarness(phase(), { status: 403, body: { detail: 'x', code: 'forbidden' } })
    await pickStatus('In progress')
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    await waitFor(() => expect(shownStatus()).toBe('To do'))
  })

  it('a quick second change sends the revision the first one returned', async () => {
    // The refetch after the first PATCH never answers: the lead changes again in that window.
    renderHarness(
      [phase(), 'pending'],
      [
        { status: 200, body: phase({ status: 'IN_PROGRESS', revision: 8 }) },
        { status: 200, body: phase({ status: 'TODO', revision: 9 }) },
      ],
    )
    await pickStatus('In progress')
    expect(await screen.findByText('Phase 5 is now In progress.')).toBeInTheDocument()
    await waitFor(() => expect(shownStatus()).toBe('In progress'))
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Phase status' })).toBeEnabled())
    await pickStatus('To do')
    expect(await screen.findByText('Phase 5 is now To do.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { status: 'IN_PROGRESS', revision: 7 } },
      { method: 'PATCH', path: '/phases/5', body: { status: 'TODO', revision: 8 } },
    ])
    await waitFor(() => expect(shownStatus()).toBe('To do'))
  })

  it('puts the PATCH answer into the cached phase before the refetch lands', async () => {
    // Edit phase reads the same cached phase: opened in this window it must load revision 8.
    renderHarness([phase(), 'pending'], [
      { status: 200, body: phase({ status: 'IN_PROGRESS', revision: 8 }) },
    ])
    await pickStatus('In progress')
    expect(await screen.findByText('Phase 5 is now In progress.')).toBeInTheDocument()
    await waitFor(() => expect(phaseGets()).toHaveLength(2))
    await waitFor(() =>
      expect(screen.getByRole('status', { name: 'cached revision' })).toHaveTextContent('8'),
    )
    expect(screen.getByRole('status', { name: 'server status' })).toHaveTextContent('IN_PROGRESS')
    expect(phaseGets()).toHaveLength(2)
  })

  it('asks again before Done after a quick reopen of a done phase', async () => {
    // DONE with 2 open tickets → To do succeeds, the refetch never answers, then Done again.
    const open2 = { done: 1, total: 3, open_tickets: 2, by_status: {} }
    renderHarness(
      [phase({ status: 'DONE', progress: open2 }), 'pending'],
      [{ status: 200, body: phase({ status: 'TODO', revision: 8, progress: open2 }) }],
    )
    await pickStatus('To do')
    expect(await screen.findByText('Phase 5 is now To do.')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Phase status' })).toBeEnabled())
    await pickStatus('Done')
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getAllByText('Mark phase 5 done with 2 open tickets?').length).toBeGreaterThan(0)
    expect(writes).toHaveLength(1)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep phase open' }))
    await flush()
    expect(writes).toHaveLength(1)
    expect(shownStatus()).toBe('To do')
  })

  it('shows loading while the request runs', async () => {
    renderHarness(phase(), 'pending')
    await pickStatus('In progress')
    await waitFor(() =>
      expect(document.querySelector('.ant-select-loading, .ant-select-arrow-loading')).not.toBeNull(),
    )
  })
})

const openMore = async (num = '5') => {
  fireEvent.click(await screen.findByRole('button', { name: `More actions for phase ${num}` }))
  return screen.findByRole('menu')
}

const deleteItem = (menu: HTMLElement) =>
  within(menu)
    .getAllByRole('menuitem')
    .find((el) => el.textContent === 'Delete phase') as HTMLElement

describe('DeletePhaseAction', () => {
  it('is disabled with the reason when the phase has any ticket, WONTFIX included', async () => {
    renderHarness(
      phase({
        tickets: [ticket(1), ticket(2, 'WONTFIX')],
        progress: { done: 0, total: 1, open_tickets: 1, by_status: {} },
      }),
    )
    const item = deleteItem(await openMore())
    expect(item).toHaveAttribute('aria-disabled', 'true')
    fireEvent.mouseEnter(within(item).getByText('Delete phase'))
    expect(
      await screen.findByText(
        'Move its 2 tickets to another phase or set their Phase to None first. Only an empty phase can be deleted.',
      ),
    ).toBeInTheDocument()
    fireEvent.click(item)
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(writes).toEqual([])
  })

  it('confirms, deletes, goes to the roadmap with replace and toasts', async () => {
    renderHarness(phase(), { status: 204 })
    fireEvent.click(deleteItem(await openMore()))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getAllByText('Delete phase 5?').length).toBeGreaterThan(0)
    expect(
      within(dialog).getByText(
        "It leaves the roadmap, and phases that depended on it stop waiting for it. This can't be undone.",
      ),
    ).toBeInTheDocument()
    const ok = within(dialog).getByRole('button', { name: 'Delete phase' })
    expect(ok).toHaveClass('ant-btn-dangerous')
    expect(within(dialog).getByRole('button', { name: 'Keep phase' })).toBeInTheDocument()
    fireEvent.click(ok)
    expect(await screen.findByText('Deleted phase 5.')).toBeInTheDocument()
    expect(await screen.findByText('Roadmap page')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent(/^\/roadmap$/)
    expect(writes).toEqual([{ method: 'DELETE', path: '/phases/5', body: null }])
  })

  it('Keep phase sends nothing', async () => {
    renderHarness(phase(), { status: 204 })
    fireEvent.click(deleteItem(await openMore()))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep phase' }))
    await flush()
    expect(writes).toEqual([])
    expect(screen.getByLabelText('location')).toHaveTextContent('/roadmap/5')
  })

  it('names the count from phase_has_tickets and refetches', async () => {
    renderHarness(
      [phase(), phase({ tickets: [ticket(1), ticket(2)] })],
      { status: 409, body: { detail: 'x', code: 'phase_has_tickets', count: 2 } },
    )
    fireEvent.click(deleteItem(await openMore()))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete phase' }))
    expect(
      await screen.findByText(
        'This phase has 2 tickets now. Move them or set their Phase to None, then delete it.',
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(phaseGets().length).toBe(2))
    expect(screen.getByLabelText('location')).toHaveTextContent('/roadmap/5')
  })

  it('falls back to the static line when phase_has_tickets has no usable count', async () => {
    renderHarness(phase(), {
      status: 409,
      body: { detail: 'x', code: 'phase_has_tickets', count: '<b>2</b>' },
    })
    fireEvent.click(deleteItem(await openMore()))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete phase' }))
    expect(
      await screen.findByText(
        'This phase still has tickets. Move them or set their Phase to None, then delete it.',
      ),
    ).toBeInTheDocument()
  })
})
