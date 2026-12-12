import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, theme } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '@/app/providers/ThemeProvider'
import { authReducer } from '@/entities/User'
import type { Ticket } from '@/entities/Ticket'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { KanbanBoard } from './KanbanBoard'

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

// A GitHub tag by the text a screen reader reads (its visually hidden meaning, ui1 WR-03).
const tagNamed = (scope: Pick<typeof screen, 'getByText'>, name: string) =>
  scope.getByText(name, { selector: '[data-visually-hidden]' }).closest('.ant-tag') as HTMLElement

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

// Olya and Ivan are on the roster; id 9 is not (an unknown name reads "a teammate").
const USERS = [
  { id: 7, name: 'Olya', username: 'olya', role: 'member', is_active: true },
  { id: 8, name: 'Ivan', username: 'ivan', role: 'member', is_active: true },
]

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

// A `GET /wip` body: the review queue and the roster, in the server's order.
const wipBody = (
  review: { count: number; limit: number },
  people: { user_id: number; count: number; limit: number }[] = [],
) => ({
  limits: { person: 1, blocked_extra: 1, person_with_blocked: 2, review: review.limit },
  review: { ...review, full: review.count === review.limit, over: review.count > review.limit },
  people: people.map((p) => ({ ...p, over: p.count > p.limit })),
})

const fetchMock = vi.fn()

// The `/wip` answer for the next render; null answers 500, 'pending' never answers.
let wipResponse: unknown = wipBody({ count: 0, limit: 5 })
// The signed-in user (`GET /auth/me`); null answers 404, as in the tests that do not need one.
let meResponse: unknown = null

const serve = (patchResponse?: (body: Record<string, unknown>) => Response) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'PATCH' && patchResponse) {
      return patchResponse(JSON.parse(await req.clone().text()))
    }
    if (path === '/users') return json(200, USERS)
    if (path === '/auth/me' && meResponse) return json(200, meResponse)
    if (path === '/wip') {
      if (wipResponse === 'pending') return new Promise<Response>(() => {})
      return wipResponse === null
        ? json(500, { detail: 'boom', code: 'internal_error' })
        : json(200, wipResponse)
    }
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
  wipResponse = wipBody({ count: 0, limit: 5 })
  meResponse = null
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

describe('KanbanBoard: the PR badge (D-25, U8)', () => {
  it('a card with a pr summary shows the badge in the badge row after TicketBadges', () => {
    serve()
    renderBoard([
      ticket(42, {
        carry_count: 1,
        pr: { count: 1, state: 'open', review: 'changes_requested', ci: 'failure' },
      }),
    ])
    const card = cardOf('Ticket 42')
    const pr = tagNamed(within(card), 'Pull request: open, changes requested, CI failing')
    expect(pr).toHaveTextContent('PR open')
    expect(within(card).getByText('CI failing')).toBeInTheDocument()
    const carried = within(card).getByLabelText('Carried over 1 time')
    expect(carried.compareDocumentPosition(pr) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('a pr summary alone opens the badge row; a card without one keeps no badge row', () => {
    serve()
    renderBoard([
      ticket(42, { pr: { count: 1, state: 'draft', review: 'none', ci: 'none' } }),
      ticket(43, { pr: null }),
    ])
    expect(tagNamed(within(cardOf('Ticket 42')), 'Pull request: draft')).toHaveTextContent(
      'Draft PR',
    )
    const plain = cardOf('Ticket 43')
    expect(within(plain).queryByLabelText(/^Pull request/)).not.toBeInTheDocument()
    // The title link's next sibling is the status row, not an empty badge row.
    const link = within(plain).getByRole('link', { name: 'Ticket 43' })
    expect(link.nextElementSibling?.querySelector('.ant-select')).not.toBeNull()
  })

  it('a pointer drag that starts on the badge still starts the card drag (backstop)', async () => {
    serve()
    renderBoard([ticket(42, { pr: { count: 1, state: 'open', review: 'none', ci: 'none' } })])
    const card = cardOf('Ticket 42')
    const badge = tagNamed(within(card), 'Pull request: open')
    expect(card).toHaveStyle({ cursor: 'grab' })
    const init = { isPrimary: true, button: 0, pointerId: 1 }
    await act(async () => {
      fireEvent.pointerDown(badge, { ...init, clientX: 10, clientY: 10 })
    })
    await act(async () => {
      fireEvent.pointerMove(document, { ...init, clientX: 40, clientY: 40 })
    })
    // dnd-kit's PointerSensor activated (distance 5 px): the card is being dragged.
    await waitFor(() => expect(cardOf('Ticket 42')).toHaveStyle({ cursor: 'grabbing' }))
    await act(async () => {
      fireEvent.pointerUp(document, { ...init, clientX: 40, clientY: 40 })
    })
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

// The header of a column, found from its status tag.
const headerOf = (status: string) =>
  screen.getByText(status, { selector: '.ant-tag' }).parentElement?.parentElement as HTMLElement

describe('KanbanBoard: the WIP column counters (D-05, UI-SPEC §2)', () => {
  it('the In review header reads the team-wide review queue against its limit from GET /wip', async () => {
    wipResponse = wipBody({ count: 3, limit: 5 })
    serve()
    renderBoard([1, 2, 3].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    expect(await within(headerOf('IN_REVIEW')).findByText('3 / 5')).toBeInTheDocument()
  })
})

describe('KanbanBoard: full, over and over WIP (D-03, D-05, UI-SPEC U3-U5, §12)', () => {
  const token = theme.getDesignToken()
  const reviewCounter = (name: string) => within(headerOf('IN_REVIEW')).findByRole('img', { name })
  const warningIcon = (status: string) => headerOf(status).querySelector('.anticon-warning')

  it('below the limit: 3 / 5 in secondary text, "Review queue: 3 of 5." on hover, no icon', async () => {
    wipResponse = wipBody({ count: 3, limit: 5 })
    serve()
    renderBoard([1, 2, 3].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    const counter = await reviewCounter('In review: 3 of 5.')
    expect(within(counter).getByText('3 / 5')).toHaveStyle({ color: token.colorTextSecondary })
    expect(warningIcon('IN_REVIEW')).toBeNull()
    fireEvent.mouseEnter(counter)
    expect(await screen.findByText('Review queue: 3 of 5.')).toBeInTheDocument()
  })

  it('exactly full: 5 / 5 in warning text with the full tooltip and no icon', async () => {
    wipResponse = wipBody({ count: 5, limit: 5 })
    serve()
    renderBoard([1, 2, 3, 4, 5].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    const counter = await reviewCounter('In review: 5 of 5, full.')
    expect(within(counter).getByText('5 / 5')).toHaveStyle({ color: token.colorWarningText })
    expect(warningIcon('IN_REVIEW')).toBeNull()
    fireEvent.mouseEnter(counter)
    expect(
      await screen.findByText('Review queue is full (5/5). Review before starting new work.'),
    ).toBeInTheDocument()
  })

  it('over: 6 / 5 in the error colour with an aria-hidden warning icon and the over tooltip', async () => {
    wipResponse = wipBody({ count: 6, limit: 5 })
    serve()
    renderBoard([1, 2, 3, 4, 5, 6].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    const counter = await reviewCounter('In review: 6 of 5, over the limit.')
    expect(within(counter).getByText('6 / 5')).toHaveStyle({ color: token.colorError })
    expect(warningIcon('IN_REVIEW')).toHaveAttribute('aria-hidden', 'true')
    fireEvent.mouseEnter(counter)
    expect(
      await screen.findByText('Review queue is over its limit (6/5). Review first.'),
    ).toBeInTheDocument()
  })

  it('the tooltip opens on keyboard focus of the counter too', async () => {
    wipResponse = wipBody({ count: 6, limit: 5 })
    serve()
    renderBoard([ticket(1, { status: 'IN_REVIEW' })])
    const counter = await reviewCounter(/^In review: 6 of 5, over the limit\./)
    expect(counter).toHaveAttribute('tabindex', '0')
    fireEvent.focus(counter)
    expect(
      await screen.findByText('Review queue is over its limit (6/5). Review first.'),
    ).toBeInTheDocument()
  })

  it('a filtered board that shows fewer review cards says the count is team-wide', async () => {
    wipResponse = wipBody({ count: 6, limit: 5 })
    serve()
    renderBoard([1, 2].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    const counter = await reviewCounter(
      'In review: 6 of 5, over the limit. Team-wide count. This board shows 2 with your filters.',
    )
    fireEvent.mouseEnter(counter)
    expect(
      await screen.findByText('Team-wide count. This board shows 2 with your filters.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Review queue is over its limit (6/5). Review first.')).toBeInTheDocument()
  })

  it('In progress keeps the visible count and names only the people over WIP, in roster order', async () => {
    wipResponse = wipBody({ count: 0, limit: 5 }, [
      { user_id: 7, count: 2, limit: 1 },
      { user_id: 8, count: 1, limit: 1 },
      { user_id: 9, count: 3, limit: 2 },
    ])
    serve()
    renderBoard([1, 2, 3, 4].map((id) => ticket(id, { status: 'IN_PROGRESS' })))
    const counter = await within(headerOf('IN_PROGRESS')).findByRole('img', {
      name: 'In progress: 4 tickets. Over WIP: Olya 2/1, a teammate 3/2.',
    })
    expect(within(counter).getByText('4')).toHaveStyle({ color: token.colorError })
    expect(counter).toHaveAttribute('tabindex', '0')
    expect(warningIcon('IN_PROGRESS')).toHaveAttribute('aria-hidden', 'true')
    fireEvent.mouseEnter(counter)
    expect(await screen.findByText('Over WIP: Olya 2/1, a teammate 3/2.')).toBeInTheDocument()
    expect(screen.queryByText(/Ivan/)).not.toBeInTheDocument()
  })

  it('nobody over WIP: the In progress count is plain, with no icon, tooltip or tab stop', async () => {
    wipResponse = wipBody({ count: 0, limit: 5 }, [{ user_id: 8, count: 1, limit: 1 }])
    serve()
    renderBoard([1, 2].map((id) => ticket(id, { status: 'IN_PROGRESS' })))
    await settle()
    const header = headerOf('IN_PROGRESS')
    expect(within(header).getByText('2')).toBeInTheDocument()
    expect(within(header).queryByRole('img')).toBeNull()
    expect(header.querySelector('[tabindex]')).toBeNull()
    expect(warningIcon('IN_PROGRESS')).toBeNull()
  })

  it('GET /wip failing leaves the plain visible counts and no error text', async () => {
    wipResponse = null
    serve()
    renderBoard([1, 2].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    await settle()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([r]) => (r as Request).url.endsWith('/wip'))).toBe(true),
    )
    await settle()
    const header = headerOf('IN_REVIEW')
    expect(within(header).getByText('2')).toBeInTheDocument()
    expect(within(header).queryByText(/\//)).toBeNull()
    expect(screen.queryByText(/went wrong|error/i)).toBeNull()
  })

  it('GET /wip still loading shows the plain visible counts', async () => {
    wipResponse = 'pending'
    serve()
    renderBoard([1, 2].map((id) => ticket(id, { status: 'IN_REVIEW' })))
    await settle()
    const header = headerOf('IN_REVIEW')
    expect(within(header).getByText('2')).toBeInTheDocument()
    expect(within(header).queryByRole('img')).toBeNull()
  })
})

describe('KanbanBoard: the WIP warning toast (D-06, D-07, UI-SPEC §3, U6, U7)', () => {
  const ACTOR = 'WIP warning: you now have 2 tickets in progress (limit 1). Finish or move one before starting another.'
  const person = (user_id: number, name: string) => ({ kind: 'person', user_id, name, count: 2, limit: 1 })
  const patches = () => fetchMock.mock.calls.filter(([req]) => (req as Request).method === 'PATCH')
  const wipGets = () =>
    fetchMock.mock.calls.filter(([req]) => new URL((req as Request).url).pathname.endsWith('/wip'))
      .length
  // The toast a line belongs to, with its lines in order.
  const toastOf = async (firstLine: string) => {
    const first = await screen.findByText(firstLine)
    const toast = first.closest('.ant-message-notice') as HTMLElement
    return { toast, lines: [...toast.querySelectorAll('.ant-flex > span')].map((l) => l.textContent) }
  }

  beforeEach(() => {
    meResponse = USERS[0]
  })

  it('a move into IN_PROGRESS over my limit: one warning toast, the moved line first, nothing reverted', async () => {
    serve((body) =>
      json(200, { ...ticket(42, { status: body.status as never }), wip_warnings: [person(7, 'Olya')] }),
    )
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    const { toast, lines } = await toastOf('UL-42 → IN_PROGRESS. Saved.')
    expect(toast).toHaveClass('ant-message-notice-warning')
    expect(lines).toEqual(['UL-42 → IN_PROGRESS. Saved.', ACTOR])
    expect(document.querySelectorAll('.ant-message-notice')).toHaveLength(1)
    await settle()
    // One PATCH to the new status and no undo request; the card's Select stays usable.
    expect(patches()).toHaveLength(1)
    expect(JSON.parse(await (patches()[0][0] as Request).clone().text())).toEqual({ status: 'IN_PROGRESS' })
    expect(within(cardOf('Ticket 42')).getByRole('combobox')).toBeEnabled()
  })

  it('keeps the "Added to this week as mid-cycle work." suffix on line 1', async () => {
    serve((body) =>
      json(200, {
        ...ticket(42, { status: body.status as never, cycle_key: '2026-W46', added_mid_cycle: true }),
        wip_warnings: [person(7, 'Olya')],
      }),
    )
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    const line = 'UL-42 → IN_PROGRESS. Saved. Added to this week as mid-cycle work.'
    const { lines } = await toastOf(line)
    expect(lines).toEqual([line, ACTOR])
  })

  it("several warnings: one toast, one line each, in the server's order (actor first)", async () => {
    serve((body) =>
      json(200, {
        ...ticket(42, { status: body.status as never }),
        wip_warnings: [person(7, 'Olya'), person(8, 'Ivan')],
      }),
    )
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    const { lines } = await toastOf('UL-42 → IN_PROGRESS. Saved.')
    expect(lines).toEqual([
      'UL-42 → IN_PROGRESS. Saved.',
      ACTOR,
      'WIP warning: Ivan now has 2 tickets in progress (limit 1).',
    ])
    expect(document.querySelectorAll('.ant-message-notice')).toHaveLength(1)
  })

  it.each([
    ['an empty list', { wip_warnings: [] }],
    ['no field', {}],
  ])('%s of warnings keeps the success toast', async (_label, extra) => {
    serve((body) => json(200, { ...ticket(42, { status: body.status as never }), ...extra }))
    renderBoard([ticket(42)])
    await settle()
    await moveTo('Ticket 42', 'IN_PROGRESS')
    const { toast } = await toastOf('UL-42 → IN_PROGRESS')
    expect(toast).toHaveClass('ant-message-notice-success')
    expect(screen.queryByText(/WIP warning/)).not.toBeInTheDocument()
  })

  it('a move refetches GET /wip, so the counters show the next answer (U44)', async () => {
    serve((body) => json(200, { ...ticket(42, { status: body.status as never }), wip_warnings: [] }))
    renderBoard([1, 2, 3].map((id) => ticket(id, { status: 'IN_REVIEW' })).concat(ticket(42)))
    expect(await within(headerOf('IN_REVIEW')).findByText('0 / 5')).toBeInTheDocument()
    const before = wipGets()
    wipResponse = wipBody({ count: 4, limit: 5 })
    await moveTo('Ticket 42', 'IN_PROGRESS')
    expect(await within(headerOf('IN_REVIEW')).findByText('4 / 5')).toBeInTheDocument()
    expect(wipGets()).toBeGreaterThan(before)
  })
})

describe('KanbanBoard: phone width', () => {
  it('scrolls its columns sideways in their own box, so the page never does', async () => {
    renderBoard([])
    const box = await screen.findByRole('region', { name: 'Board columns' })
    expect(box.style.overflowX).toBe('auto')
    expect(box.style.maxWidth).toBe('100%')
    const grid = box.firstElementChild as HTMLElement
    expect(grid.style.gridTemplateColumns).toBe('repeat(4, minmax(220px, 1fr))')
  })
})
