import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { authReducer } from '@/entities/User'
import type { Ticket } from '@/entities/Ticket'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { KanbanBoard } from './KanbanBoard'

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

const ticket = (id: number, over: Partial<Ticket> = {}): Ticket =>
  ({
    id,
    key: `UL-${id}`,
    title: `Ticket ${id}`,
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
    ...over,
  }) as Ticket

const W46 = {
  cycle: {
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
  },
  tickets: [],
  counts: { tickets: 0, done: 0, unassigned: 0 },
}

const fetchMock = vi.fn()

const serve = (patchResponse?: (body: Record<string, unknown>) => Response) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'PATCH' && patchResponse) {
      return patchResponse(JSON.parse(await req.clone().text()))
    }
    if (path === '/users') return json(200, [])
    if (path === '/cycles/current') return json(200, W46)
    if (path === '/cycles/next') return json(200, { ...W46, cycle: { ...W46.cycle, key: '2026-W47' } })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const renderBoard = (tickets: Ticket[]) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <ThemeProvider>
        <MemoryRouter>
          <App>
            <KanbanBoard tickets={tickets} />
          </App>
        </MemoryRouter>
      </ThemeProvider>
    </Provider>,
  )
}

const cardOf = (title: string) => screen.getByText(title).closest('.ant-card') as HTMLElement

// Picks a status in the card's Select: the same handler a drop into a column calls.
const moveTo = async (title: string, status: string) => {
  fireEvent.mouseDown(within(cardOf(title)).getByRole('combobox'))
  const option = await waitFor(() => {
    const found = [...document.querySelectorAll('.ant-select-item-option')].find(
      (o) => o.getAttribute('title') === status,
    )
    if (!found) throw new Error(`no option ${status}`)
    return found as HTMLElement
  })
  fireEvent.click(option)
}

const settle = () =>
  act(async () => {
    await new Promise((r) => setTimeout(r, 50))
  })

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('KanbanBoard: badges', () => {
  it('a card with carry_count 2 and added_mid_cycle shows both badges under the title', () => {
    serve()
    renderBoard([
      ticket(42, { cycle_key: '2026-W46', added_mid_cycle: true, carry_count: 2 }),
      ticket(43),
    ])
    const card = cardOf('Ticket 42')
    expect(within(card).getByLabelText('Added mid-cycle')).toHaveTextContent('Mid-cycle')
    expect(within(card).getByLabelText('Carried over 2 times')).toHaveTextContent('Carried ×2')
    // The badge row sits after the title link.
    const link = within(card).getByRole('link', { name: 'Ticket 42' })
    const badge = within(card).getByLabelText('Added mid-cycle')
    expect(link.compareDocumentPosition(badge) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('a card with neither renders no badge row', () => {
    serve()
    renderBoard([ticket(43)])
    const card = cardOf('Ticket 43')
    expect(within(card).queryByText('Mid-cycle')).not.toBeInTheDocument()
    expect(within(card).queryByText(/Carried/)).not.toBeInTheDocument()
  })

  it('the card header wraps its tags under the key instead of squeezing it (G-02-13)', () => {
    serve()
    renderBoard([ticket(43)])
    const key = within(cardOf('Ticket 43')).getByText('UL-43').closest('.ant-typography') as HTMLElement
    // TicketKey is the header's direct flex child, so its flex-shrink: 0 applies.
    const header = key.parentElement as HTMLElement
    expect(header).toHaveStyle({ display: 'flex', flexWrap: 'wrap' })
    expect(key).toHaveStyle({ whiteSpace: 'nowrap', flexShrink: '0' })
  })
})

describe('KanbanBoard: the auto-add toast', () => {
  it('a move into IN_PROGRESS that joins this week as mid-cycle work says so', async () => {
    serve((body) =>
      json(200, ticket(42, { status: body.status as never, cycle_key: '2026-W46', added_mid_cycle: true })),
    )
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    expect(
      await screen.findByText('UL-42 → IN_PROGRESS. Added to this week as mid-cycle work.'),
    ).toBeInTheDocument()
  })

  it('added_mid_cycle false says only "Added to this week."', async () => {
    serve((body) =>
      json(200, ticket(42, { status: body.status as never, cycle_key: '2026-W46', added_mid_cycle: false })),
    )
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    expect(await screen.findByText('UL-42 → IN_PROGRESS. Added to this week.')).toBeInTheDocument()
    expect(screen.queryByText(/mid-cycle work/)).not.toBeInTheDocument()
  })

  it('an unchanged cycle toasts just the move', async () => {
    serve((body) =>
      json(200, ticket(42, { status: body.status as never, cycle_key: '2026-W46', added_mid_cycle: true })),
    )
    renderBoard([ticket(42, { cycle_key: '2026-W46', added_mid_cycle: true })])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    expect(await screen.findByText('UL-42 → IN_PROGRESS')).toBeInTheDocument()
    expect(screen.queryByText(/Added to this week/)).not.toBeInTheDocument()
  })
})
