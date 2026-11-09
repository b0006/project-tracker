import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PhaseRow } from '@/entities/Phase'
import type { Ticket } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TicketSidebar } from './TicketSidebar'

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

beforeEach(() => {
  fetchMock.mockReset()
  phaseGets.length = 0
  patches.length = 0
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
}: {
  ticket?: Ticket
  phases?: PhasesReply
  // GET /phases answers these in turn; the last one repeats.
  phaseReplies?: PhasesReply[]
  patch?: PatchReply
  role?: 'lead' | 'member'
  users?: { id: number; name: string; username: string; role: string; is_active: boolean }[]
} = {}) => {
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
      role,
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
      return json(patch.status, patch.body)
    }
    if (path === '/tickets/42/watchers') return json(200, [])
    if (path === '/users') return json(200, users)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <TicketSidebar ticket={ticket} />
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
