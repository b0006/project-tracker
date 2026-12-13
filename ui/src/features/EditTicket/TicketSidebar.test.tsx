import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import type { ReactNode } from 'react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PhaseRow } from '@/entities/Phase'
import {
  assigneesForbidden,
  selfAssignStale,
  useGetTicketQuery,
  type Ticket,
} from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TicketSidebar } from './TicketSidebar'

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

// AntD's Select measures itself; jsdom has no ResizeObserver.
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

const phase = (id: number, num: string, over: Partial<PhaseRow> = {}): PhaseRow => {
  const backlog = num.startsWith('999.')
  return {
    id,
    num,
    title: backlog ? `Отложено ${num}` : `Тема ${num} — объём ${num}`,
    theme: backlog ? null : `Тема ${num}`,
    scope: backlog ? [] : [`объём ${num}`],
    is_backlog: backlog,
    area: 'FULLSTACK',
    status: 'TODO',
    optional: false,
    schedule: null,
    start_date: null,
    due_date: null,
    track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
    spec_labels: [],
    notes_md: null,
    depends_on: [],
    blocks: [],
    ready: true,
    progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
    closed_at: null,
    revision: 1,
    ...over,
  }
}

// Sent out of order on purpose: the Select sorts by number, never as floats.
const PHASES: PhaseRow[] = [
  phase(60, '6'),
  phase(510, '5.10'),
  phase(9910, '999.10'),
  phase(59, '5.9', { status: 'DONE' }),
  phase(50, '5'),
  phase(992, '999.2'),
]

const TICKET: Ticket = {
  id: 42,
  key: 'UL-42',
  branch_name: 'feat/UL-42-fix-login',
  title: 'Fix login',
  body_md: '',
  area: 'FRONTEND',
  status: 'TODO',
  priority: 'MEDIUM',
  type: 'TASK',
  assignees: [],
  reporter_id: 1,
  labels: [],
  due_date: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  closed_at: null,
  cycle_key: null,
  added_mid_cycle: false,
  carry_count: 0,
  phase: { id: 50, num: '5', title: 'Тема 5 — объём 5' },
}

type PhasesReply = PhaseRow[] | 'pending' | 500
type PatchReply = { status: number; body: unknown }

const fetchMock = vi.fn()
const phaseGets: string[] = []
const patches: unknown[] = []
const meGets: string[] = []
const ticketGets: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  phaseGets.length = 0
  patches.length = 0
  meGets.length = 0
  ticketGets.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const renderSidebar = ({
  ticket = TICKET,
  phases = PHASES,
  phaseReplies,
  patch = { status: 200, body: TICKET },
  role = 'member',
  users = [],
  takeSlot,
  meAfter,
  server,
}: {
  ticket?: Ticket
  phases?: PhasesReply
  // GET /phases answers these in turn; the last one repeats.
  phaseReplies?: PhasesReply[]
  patch?: PatchReply | PatchReply[]
  // A sub-lead is a member with `can_assign` (D-01).
  role?: 'lead' | 'member' | 'sub-lead'
  users?: { id: number; name: string; username: string; role: string; is_active: boolean }[]
  takeSlot?: ReactNode
  // What a refetched /auth/me answers (default: the signed-in user as seeded).
  meAfter?: Partial<User>
  // What GET /tickets/42 answers (default: `ticket`), the member path's fresh read (WR-02).
  server?: Ticket
} = {}) => {
  const patchQueue = Array.isArray(patch) ? [...patch] : [patch]
  const queue: PhasesReply[] = phaseReplies ? [...phaseReplies] : [phases]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: role === 'lead' ? 1 : 4,
      username: role,
      name: role === 'lead' ? 'Lena' : 'Max',
      role: role === 'lead' ? 'lead' : 'member',
      can_assign: role === 'sub-lead',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (path === '/phases') {
      phaseGets.push(url.search)
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, { phases: reply })
    }
    if (path === '/tickets/42' && req.method === 'PATCH') {
      patches.push(await req.clone().json())
      const reply = patchQueue.length > 1 ? patchQueue.shift()! : patchQueue[0]
      return json(reply.status, reply.body)
    }
    if (path === '/auth/me') {
      meGets.push(path)
      return json(200, { ...store.getState().auth.user, ...meAfter })
    }
    if (path === '/tickets/42' && req.method === 'GET') {
      ticketGets.push(path)
      return json(200, server ?? ticket)
    }
    if (path === '/tickets/42/watchers') return json(200, [])
    if (path === '/users') return json(200, users)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <TicketSidebar ticket={ticket} takeSlot={takeSlot} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const phaseSelect = () => screen.getByRole('combobox', { name: 'Phase' })
// The selected label renders inside the Select's root; the options live in a portal.
const shownPhase = () => phaseSelect().closest('.ant-select')?.textContent

const openPhases = async () => {
  await waitFor(() => expect(phaseSelect()).not.toBeDisabled())
  fireEvent.mouseDown(phaseSelect())
  await waitFor(() =>
    expect(document.querySelectorAll('.ant-select-item-option').length).toBeGreaterThan(0),
  )
}

const optionTexts = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)

const pickPhase = async (text: string) => {
  await openPhases()
  const option = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
    (o) => o.textContent === text,
  )
  expect(option).toBeDefined()
  fireEvent.click(option as HTMLElement)
}

describe('TicketSidebar: Phase field (D-05, U25)', () => {
  it('shows the ticket phase and a View phase link to it', async () => {
    renderSidebar()
    await waitFor(() => expect(shownPhase()).toContain('5 · Тема 5'))
    expect(screen.getByText('Phase')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View phase 5' })).toHaveAttribute(
      'href',
      '/roadmap/5',
    )
    expect(phaseGets).toEqual(['?view=all'])
  })

  it('sits right after Cycle and before Reporter', async () => {
    renderSidebar()
    await waitFor(() => expect(shownPhase()).toContain('5 · Тема 5'))
    const labels = Array.from(document.querySelectorAll('.ant-typography-secondary')).map(
      (el) => el.textContent,
    )
    expect(labels.indexOf('Phase')).toBe(labels.indexOf('Reporter') - 1)
    expect(labels.indexOf('Assignees')).toBeLessThan(labels.indexOf('Phase'))
  })

  it('lists None, then Phases and Backlog in number order, Done phases marked', async () => {
    renderSidebar()
    await openPhases()
    expect(optionTexts()).toEqual([
      'None',
      '5 · Тема 5',
      '5.9 · Тема 5.9 · Done',
      '5.10 · Тема 5.10',
      '6 · Тема 6',
      '999.2 · Отложено 999.2',
      '999.10 · Отложено 999.10',
    ])
    const groups = Array.from(document.querySelectorAll('.ant-select-item-group')).map(
      (g) => g.textContent,
    )
    expect(groups).toEqual(['Phases', 'Backlog'])
    const five = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.textContent === '5.10 · Тема 5.10',
    )
    expect(five).toHaveAttribute('title', 'Тема 5.10 — объём 5.10')
  })

  it('PATCHes the picked phase id at once, with no success toast', async () => {
    renderSidebar()
    await pickPhase('6 · Тема 6')
    await waitFor(() => expect(patches).toEqual([{ phase_id: 60 }]))
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  it('PATCHes phase_id null for None', async () => {
    renderSidebar()
    await pickPhase('None')
    await waitFor(() => expect(patches).toEqual([{ phase_id: null }]))
  })

  it('shows None and no View phase link for a ticket in no phase', async () => {
    renderSidebar({ ticket: { ...TICKET, phase: null } })
    await waitFor(() => expect(shownPhase()).toBe('None'))
    expect(screen.queryByRole('link', { name: /View phase/ })).toBeNull()
  })

  it('finds a phase by typing part of its label', async () => {
    renderSidebar()
    await openPhases()
    fireEvent.change(phaseSelect(), { target: { value: '999.1' } })
    await waitFor(() => expect(optionTexts()).toEqual(['999.10 · Отложено 999.10']))
  })

  it('is loading and disabled while the options load, the View phase link already there', async () => {
    renderSidebar({ phases: 'pending' })
    await waitFor(() => expect(phaseGets).toHaveLength(1))
    expect(phaseSelect()).toBeDisabled()
    expect(phaseSelect().closest('.ant-select')?.querySelector('.anticon-loading')).not.toBeNull()
    // The ticket's own phase names the value until the list arrives.
    expect(shownPhase()).toContain('5 · Тема 5 — объём 5')
    expect(screen.getByRole('link', { name: 'View phase 5' })).toHaveAttribute(
      'href',
      '/roadmap/5',
    )
  })

  it('says the options failed and reloads them on Reload phases', async () => {
    renderSidebar({ phaseReplies: [500, PHASES] })
    expect(await screen.findByText("Couldn't load phases")).toBeInTheDocument()
    expect(phaseSelect()).toBeDisabled()
    expect(screen.getByRole('link', { name: 'View phase 5' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload phases' }))
    await waitFor(() => expect(shownPhase()).toContain('5 · Тема 5'))
    expect(phaseGets).toHaveLength(2)
    expect(screen.queryByText("Couldn't load phases")).toBeNull()
    expect(screen.queryByRole('button', { name: 'Reload phases' })).toBeNull()
  })

  it('toasts the not-found line and refetches the options when the phase was deleted', async () => {
    renderSidebar({
      patch: {
        status: 422,
        body: { detail: 'That phase does not exist.', code: 'unknown_phases', ids: [60] },
      },
    })
    await pickPhase('6 · Тема 6')
    expect(
      await screen.findByText("We couldn't find that. It may have been deleted."),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Depends on/)).toBeNull()
    await waitFor(() => expect(phaseGets.length).toBeGreaterThanOrEqual(2))
  })

  it('toasts Update failed for an unmapped failure', async () => {
    renderSidebar({ patch: { status: 500, body: { detail: 'boom', code: 'internal_error' } } })
    await pickPhase('6 · Тема 6')
    expect(await screen.findByText('Update failed')).toBeInTheDocument()
  })

  it('toasts the mapped line for a code with its own copy', async () => {
    renderSidebar({ patch: { status: 403, body: { detail: 'no', code: 'forbidden' } } })
    await pickPhase('6 · Тема 6')
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
  })

  it('works the same for a lead', async () => {
    renderSidebar({ role: 'lead' })
    await pickPhase('999.2 · Отложено 999.2')
    await waitFor(() => expect(patches).toEqual([{ phase_id: 992 }]))
  })

  it('shows a phase title with markup as literal text in the options', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    renderSidebar({
      ticket: { ...TICKET, phase: null },
      phases: [phase(70, '7', { title: `${evil} — x`, theme: evil }), phase(993, '999.3', { title: evil })],
    })
    await openPhases()
    expect(optionTexts()).toEqual(['None', `7 · ${evil}`, `999.3 · ${evil}`])
    expect(document.querySelector('img')).toBeNull()
  })
})

describe('TicketSidebar: the WIP warning toast (D-06, D-07, UI-SPEC §3, U6, U7)', () => {
  // The member signed in by renderSidebar is Max (id 4).
  const BOB = { id: 5, name: 'Bob', username: 'bob', role: 'member', is_active: true }
  const ACTOR = 'WIP warning: you now have 2 tickets in progress (limit 1). Finish or move one before starting another.'
  const answer = (over: Partial<Ticket>, wip_warnings: unknown[]) => ({
    status: 200,
    body: { ...TICKET, ...over, wip_warnings },
  })
  const fieldSelect = (label: string) =>
    within(screen.getByText(label).parentElement as HTMLElement).getByRole('combobox')
  const pick = async (label: string, title: string) => {
    fireEvent.mouseDown(fieldSelect(label))
    const option = await waitFor(() => {
      const found = [...document.querySelectorAll('.ant-select-item-option')].find(
        (o) => o.getAttribute('title') === title,
      )
      if (!found) throw new Error(`no option ${title}`)
      return found as HTMLElement
    })
    fireEvent.click(option)
  }
  const toastLines = async (firstLine: string) => {
    const toast = (await screen.findByText(firstLine)).closest('.ant-message-notice') as HTMLElement
    expect(toast).toHaveClass('ant-message-notice-warning')
    expect(document.querySelectorAll('.ant-message-notice')).toHaveLength(1)
    return [...toast.querySelectorAll('.ant-flex > span')].map((l) => l.textContent)
  }

  it('a status change over my limit: one warning toast, the saved line first, then mine', async () => {
    renderSidebar({
      patch: answer({ status: 'IN_PROGRESS', assignees: [4] }, [
        { kind: 'person', user_id: 4, name: 'Max', count: 2, limit: 1 },
      ]),
    })
    await pick('Status', 'IN_PROGRESS')
    expect(await toastLines('UL-42 → IN_PROGRESS. Saved.')).toEqual(['UL-42 → IN_PROGRESS. Saved.', ACTOR])
    expect(patches).toEqual([{ status: 'IN_PROGRESS' }])
    expect(fieldSelect('Status')).toBeEnabled()
  })

  it('a status change that adds the ticket to the week keeps the week suffix on line 1', async () => {
    renderSidebar({
      patch: answer(
        { status: 'IN_PROGRESS', assignees: [4], cycle_key: '2026-W46', added_mid_cycle: true },
        [{ kind: 'person', user_id: 4, name: 'Max', count: 2, limit: 1 }],
      ),
    })
    await pick('Status', 'IN_PROGRESS')
    const line = 'UL-42 → IN_PROGRESS. Saved. Added to this week as mid-cycle work.'
    expect(await toastLines(line)).toEqual([line, ACTOR])
  })

  it('adding Bob over his limit names him in the third person', async () => {
    renderSidebar({
      // Only a lead or a sub-lead gets the picker that adds someone else (D-01).
      role: 'sub-lead',
      users: [BOB],
      ticket: { ...TICKET, status: 'IN_PROGRESS' },
      patch: answer({ status: 'IN_PROGRESS', assignees: [5] }, [
        { kind: 'person', user_id: 5, name: 'Robert', count: 2, limit: 1 },
      ]),
    })
    await pick('Assignees', 'Bob')
    expect(await toastLines('UL-42: assignees saved.')).toEqual([
      'UL-42: assignees saved.',
      'WIP warning: Bob now has 2 tickets in progress (limit 1).',
    ])
    expect(patches).toEqual([{ assignees: [5] }])
  })

  it('moving into IN_REVIEW over the review limit reads the review line', async () => {
    renderSidebar({
      patch: answer({ status: 'IN_REVIEW' }, [
        { kind: 'review', user_id: null, name: null, count: 6, limit: 5 },
      ]),
    })
    await pick('Status', 'IN_REVIEW')
    expect(await toastLines('UL-42 → IN_REVIEW. Saved.')).toEqual([
      'UL-42 → IN_REVIEW. Saved.',
      'WIP warning: review queue is over its limit (6/5). Review first.',
    ])
  })

  it('no warnings: the save stays silent, as before', async () => {
    renderSidebar({ patch: answer({ status: 'IN_PROGRESS' }, []) })
    await pick('Status', 'IN_PROGRESS')
    await waitFor(() => expect(patches).toEqual([{ status: 'IN_PROGRESS' }]))
    await new Promise((r) => setTimeout(r, 50))
    expect(document.querySelector('.ant-message-notice')).toBeNull()
    expect(screen.queryByText(/WIP warning/)).toBeNull()
  })
})

// The page's wiring: the sidebar gets the cached ticket, which each PATCH answer replaces.
const CachedSidebar = () => {
  const { currentData } = useGetTicketQuery(42)
  return currentData ? <TicketSidebar ticket={currentData} /> : null
}

describe('TicketSidebar: Assignees and Labels keep a quick second pick (R2 WR-03, R3 IN-01)', () => {
  let server: Ticket
  let releases: (() => void)[]
  let holdPatches: boolean
  let ticketGets: number

  const renderCached = () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    store.dispatch(
      setUser({
        id: 4,
        username: 'member',
        name: 'Max',
        role: 'member',
        // A sub-lead: the picker that adds other people is theirs (D-01).
        can_assign: true,
        is_active: true,
        must_change_password: false,
        avatar_color: null,
      } as User),
    )
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (path === '/tickets/42' && req.method === 'PATCH') {
        const body = (await req.clone().json()) as Partial<Ticket>
        patches.push(body)
        // The server refuses a label over 50 characters, and then changes nothing.
        const refused = body.labels?.some((l) => l.length > 50) ?? false
        if (!refused) server = { ...server, ...body }
        const answer = server
        // Each answer waits for its release, as on a slow link.
        if (holdPatches) await new Promise<void>((r) => releases.push(r))
        if (refused) return json(422, { detail: 'no', code: 'invalid_labels' })
        return json(200, answer)
      }
      if (path === '/tickets/42') {
        ticketGets += 1
        return json(200, server)
      }
      if (path === '/phases') return json(200, { phases: PHASES })
      if (path === '/tickets/42/watchers') return json(200, [])
      if (path === '/users') {
        return json(200, [
          { id: 7, username: 'alice', name: 'Alice', role: 'member', is_active: true },
          { id: 8, username: 'bob', name: 'Bob', role: 'member', is_active: true },
        ])
      }
      return json(404, { detail: 'nope', code: 'not_found' })
    })
    return render(
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <CachedSidebar />
          </App>
        </MemoryRouter>
      </Provider>,
    )
  }

  beforeEach(() => {
    server = { ...TICKET, assignees: [], labels: [] }
    releases = []
    holdPatches = true
    ticketGets = 0
  })

  afterEach(() => {
    releases.forEach((r) => r())
  })

  // The field is busy while its Select shows its own list; once that goes, the Select shows the
  // cached ticket in the same render.
  const settled = async (name: string) => {
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name }).closest('[aria-busy="true"]')).toBeNull(),
    )
    await act(async () => {})
  }

  const shown = (name: string) =>
    Array.from(
      screen
        .getByRole('combobox', { name })
        .closest('.ant-select')
        ?.querySelectorAll('.ant-select-selection-item-content') ?? [],
    ).map((el) => el.textContent)

  it('a second assignee picked while the first PATCH runs is sent with the first', async () => {
    renderCached()
    const assignees = await screen.findByRole('combobox', { name: 'Assignees' })
    fireEvent.mouseDown(assignees)
    const option = async (name: string) => {
      let found: Element | undefined
      await waitFor(() => {
        found = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
          (o) => o.textContent === name,
        )
        expect(found).toBeDefined()
      })
      return found as HTMLElement
    }
    fireEvent.click(await option('Alice'))
    await waitFor(() => expect(patches).toEqual([{ assignees: [7] }]))
    expect(shown('Assignees')).toEqual(['Alice'])
    // The first answer has not come back; the dropdown is still open. The second pick shows at
    // once and waits for the first PATCH: one PATCH runs at a time.
    fireEvent.click(await option('Bob'))
    await waitFor(() => expect(shown('Assignees')).toEqual(['Alice', 'Bob']))
    expect(patches).toHaveLength(1)
    expect(assignees.closest('[aria-busy="true"]')).not.toBeNull()

    // The first answer lands; the second pick goes out, built on the first.
    holdPatches = false
    await act(async () => {
      releases[0]()
    })
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ assignees: [7, 8] })
    await waitFor(() => expect(shown('Assignees')).toEqual(['Alice', 'Bob']))
    // The Select is back on the cached ticket (its own list goes a macrotask after the last
    // answer), and that holds both.
    await settled('Assignees')
    expect(shown('Assignees')).toEqual(['Alice', 'Bob'])
    expect(server.assignees).toEqual([7, 8])
  })

  it('a second label typed while the first PATCH runs is sent with the first', async () => {
    renderCached()
    const labels = await screen.findByRole('combobox', { name: 'Labels' })
    fireEvent.change(labels, { target: { value: 'bug,' } })
    await waitFor(() => expect(patches).toEqual([{ labels: ['bug'] }]))
    expect(shown('Labels')).toEqual(['bug'])
    fireEvent.change(labels, { target: { value: 'ui,' } })
    await waitFor(() => expect(shown('Labels')).toEqual(['bug', 'ui']))
    expect(patches).toHaveLength(1)
    holdPatches = false
    releases.forEach((r) => r())
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ labels: ['bug', 'ui'] })
    await waitFor(() => expect(server.labels).toEqual(['bug', 'ui']))
    await settled('Labels')
    expect(shown('Labels')).toEqual(['bug', 'ui'])
  })

  const LONG = 'x'.repeat(51)

  it("a refused pick toasts why, and the Select shows the server's list again", async () => {
    server = { ...server, labels: ['bug'] }
    renderCached()
    const labels = await screen.findByRole('combobox', { name: 'Labels' })
    await waitFor(() => expect(shown('Labels')).toEqual(['bug']))
    const gets = ticketGets
    fireEvent.change(labels, { target: { value: `${LONG},` } })
    await waitFor(() => expect(patches).toEqual([{ labels: ['bug', LONG] }]))
    expect(shown('Labels')).toEqual(['bug', LONG])
    holdPatches = false
    releases.forEach((r) => r())
    expect(
      await screen.findByText('A ticket can have at most 20 labels, each up to 50 characters long.'),
    ).toBeInTheDocument()
    // The own list goes; the failure's refetch brings the server's ticket, which is unchanged.
    await waitFor(() => expect(ticketGets).toBe(gets + 1))
    await settled('Labels')
    expect(shown('Labels')).toEqual(['bug'])
    expect(patches).toHaveLength(1)
    expect(server.labels).toEqual(['bug'])
  })

  it('a valid pick made while a refused one runs goes through without the refused entry', async () => {
    renderCached()
    const labels = await screen.findByRole('combobox', { name: 'Labels' })
    fireEvent.change(labels, { target: { value: `${LONG},` } })
    await waitFor(() => expect(patches).toEqual([{ labels: [LONG] }]))
    // A valid label while the refused PATCH runs: it waits, shown on top of the first.
    fireEvent.change(labels, { target: { value: 'ui,' } })
    await waitFor(() => expect(shown('Labels')).toEqual([LONG, 'ui']))
    expect(patches).toHaveLength(1)
    // The first PATCH is refused: its label leaves the list, and the second pick goes out alone.
    holdPatches = false
    releases.forEach((r) => r())
    expect(
      await screen.findByText('A ticket can have at most 20 labels, each up to 50 characters long.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ labels: ['ui'] })
    await waitFor(() => expect(server.labels).toEqual(['ui']))
    await settled('Labels')
    expect(shown('Labels')).toEqual(['ui'])
    expect(patches).toHaveLength(2)
  })
})

describe('TicketSidebar: a plain member assigns or unassigns only themselves (SUBLEAD-05, UI-SPEC §5)', () => {
  // The member signed in by renderSidebar is Max (id 4).
  const BOB = { id: 5, name: 'Bob', username: 'bob', role: 'member', is_active: true }
  const FORBIDDEN = { status: 403, body: { detail: 'no', code: 'forbidden' } }
  const assigneesList = () => screen.getByRole('list', { name: 'Assignees' })
  const listNames = () => within(assigneesList()).getAllByRole('listitem').map((i) => i.textContent)

  it('sees the assignees as a list, no picker, and Assign me adds only them', async () => {
    renderSidebar({
      users: [BOB],
      ticket: { ...TICKET, assignees: [5] },
      patch: { status: 200, body: { ...TICKET, assignees: [5, 4] } },
    })
    await waitFor(() => expect(listNames()).toEqual(['Bob']))
    expect(screen.queryByRole('combobox', { name: 'Assignees' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Assign me to UL-42' }))
    await waitFor(() => expect(patches).toEqual([{ assignees: [5, 4] }]))
    expect(screen.queryByRole('button', { name: /Unassign me/ })).toBeNull()
  })

  it('marks their own tag and Unassign me sends the list without them', async () => {
    renderSidebar({
      users: [BOB],
      ticket: { ...TICKET, assignees: [5, 4] },
      patch: { status: 200, body: { ...TICKET, assignees: [5] } },
    })
    await waitFor(() => expect(listNames()).toEqual(['Bob', 'Max (you)']))
    expect(screen.queryByRole('button', { name: /^Assign me/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Unassign me from UL-42' }))
    await waitFor(() => expect(patches).toEqual([{ assignees: [5] }]))
  })

  it('offers no Assign me while Take is offered on an open unassigned ticket', async () => {
    renderSidebar({ takeSlot: <button type="button">Take UL-42</button> })
    expect(await screen.findByText('Unassigned')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take UL-42' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Assign me/ })).toBeNull()
    expect(screen.queryByRole('list', { name: 'Assignees' })).toBeNull()
  })

  it('without Take and with nobody assigned: Unassigned and Assign me', async () => {
    renderSidebar({ patch: { status: 200, body: { ...TICKET, assignees: [4] } } })
    expect(await screen.findByText('Unassigned')).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Assignees' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Assign me to UL-42' }))
    await waitFor(() => expect(patches).toEqual([{ assignees: [4] }]))
    // A save without WIP warnings stays silent.
    await new Promise((r) => setTimeout(r, 50))
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  it('a double click sends one PATCH, the block busy while it runs', async () => {
    renderSidebar({ patch: { status: 200, body: { ...TICKET, assignees: [4] } } })
    const button = await screen.findByRole('button', { name: 'Assign me to UL-42' })
    fireEvent.click(button)
    fireEvent.click(button)
    expect(button.closest('[aria-busy="true"]')).not.toBeNull()
    await waitFor(() => expect(patches).toHaveLength(1))
    await waitFor(() => expect(button.closest('[aria-busy="true"]')).toBeNull())
    expect(patches).toHaveLength(1)
  })

  it("Assign me and Unassign me build on the server's current list, read first (WR-02)", async () => {
    const ANN = { id: 7, name: 'Ann', username: 'ann', role: 'member', is_active: true }
    // The page loaded UL-42 as [Bob]; a sub-lead has since added Ann.
    renderSidebar({
      users: [BOB, ANN],
      ticket: { ...TICKET, assignees: [5] },
      server: { ...TICKET, assignees: [5, 7] },
      patch: { status: 200, body: { ...TICKET, assignees: [5, 7, 4] } },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Assign me to UL-42' }))
    await waitFor(() => expect(patches).toEqual([{ assignees: [5, 7, 4] }]))
    expect(ticketGets).toHaveLength(1)
  })

  it('Unassign me drops only the viewer from the fresh list', async () => {
    renderSidebar({
      users: [BOB],
      ticket: { ...TICKET, assignees: [5, 4] },
      // A sub-lead took Bob off meanwhile.
      server: { ...TICKET, assignees: [4] },
      patch: { status: 200, body: { ...TICKET, assignees: [] } },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Unassign me from UL-42' }))
    await waitFor(() => expect(patches).toEqual([{ assignees: [] }]))
  })

  it('a forbidden answer says the ticket changed, never the role, and leaves /auth/me alone', async () => {
    renderSidebar({ users: [BOB], ticket: { ...TICKET, assignees: [5] }, patch: FORBIDDEN })
    fireEvent.click(await screen.findByRole('button', { name: 'Assign me to UL-42' }))
    expect(await screen.findByText(selfAssignStale('en'))).toBeInTheDocument()
    expect(screen.queryByText(assigneesForbidden('en'))).toBeNull()
    expect(screen.queryByText('Only a lead can do that.')).toBeNull()
    await new Promise((r) => setTimeout(r, 50))
    expect(meGets).toHaveLength(0)
  })

  it('a sub-lead whose flag was removed meanwhile drops to the member controls', async () => {
    renderSidebar({ role: 'sub-lead', users: [BOB], patch: FORBIDDEN, meAfter: { can_assign: false } })
    const picker = await screen.findByRole('combobox', { name: 'Assignees' })
    fireEvent.mouseDown(picker)
    const bob = await waitFor(() => {
      const found = [...document.querySelectorAll('.ant-select-item-option')].find(
        (o) => o.getAttribute('title') === 'Bob',
      )
      if (!found) throw new Error('no option Bob')
      return found as HTMLElement
    })
    fireEvent.click(bob)
    expect(await screen.findByText(assigneesForbidden('en'))).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('combobox', { name: 'Assignees' })).toBeNull())
    expect(screen.getByRole('button', { name: 'Assign me to UL-42' })).toBeInTheDocument()
    expect(meGets).toHaveLength(1)
  })

  it('a refused member change reloads the ticket, so the list shows the server state', async () => {
    let server: Ticket = { ...TICKET, assignees: [5] }
    let gets = 0
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    store.dispatch(
      setUser({
        id: 4,
        username: 'member',
        name: 'Max',
        role: 'member',
        is_active: true,
        must_change_password: false,
        avatar_color: null,
      } as User),
    )
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      if (path === '/tickets/42' && req.method === 'PATCH') {
        patches.push(await req.clone().json())
        // Meanwhile a lead put Alice on it too; the member's list was stale.
        server = { ...server, assignees: [5, 7] }
        return json(403, { detail: 'no', code: 'forbidden' })
      }
      if (path === '/tickets/42') {
        gets += 1
        return json(200, server)
      }
      if (path === '/auth/me') {
        meGets.push(path)
        return json(200, store.getState().auth.user)
      }
      if (path === '/phases') return json(200, { phases: PHASES })
      if (path === '/tickets/42/watchers') return json(200, [])
      if (path === '/users') {
        return json(200, [BOB, { id: 7, username: 'alice', name: 'Alice', role: 'member', is_active: true }])
      }
      return json(404, { detail: 'nope', code: 'not_found' })
    })
    render(
      <Provider store={store}>
        <MemoryRouter>
          <App>
            <CachedSidebar />
          </App>
        </MemoryRouter>
      </Provider>,
    )
    await waitFor(() => expect(listNames()).toEqual(['Bob']))
    const before = gets
    fireEvent.click(screen.getByRole('button', { name: 'Assign me to UL-42' }))
    expect(await screen.findByText(selfAssignStale('en'))).toBeInTheDocument()
    // The fresh read before the PATCH, then the reload after the refusal.
    await waitFor(() => expect(gets).toBeGreaterThan(before + 1))
    await waitFor(() => expect(listNames()).toEqual(['Bob', 'Alice']))
    expect(patches).toEqual([{ assignees: [5, 4] }])
    expect(meGets).toHaveLength(0)
  })

  it.each([
    ['lead', 'lead'],
    ['sub-lead', 'sub-lead'],
  ] as const)('a %s keeps the picker and sees no list or member button', async (_, role) => {
    renderSidebar({ role, ticket: { ...TICKET, assignees: [5] }, users: [BOB] })
    expect(await screen.findByRole('combobox', { name: 'Assignees' })).toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Assignees' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Assign me|Unassign me/ })).toBeNull()
  })

  it('a long name stays inside its tag', async () => {
    const long = 'Константин Константинопольский-Длинноимённый'.repeat(3)
    renderSidebar({ users: [{ ...BOB, name: long }], ticket: { ...TICKET, assignees: [5] } })
    await waitFor(() => expect(listNames()).toEqual([long]))
    const tag = within(assigneesList()).getByRole('listitem')
    expect(tag).toHaveStyle({ maxWidth: '100%', textOverflow: 'ellipsis' })
    expect(tag).toHaveAttribute('title', long)
  })
})
