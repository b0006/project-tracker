import { configureStore } from '@reduxjs/toolkit'
import { setupListeners } from '@reduxjs/toolkit/query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { TicketPage } from './TicketPage'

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

// AntD's Select and Typography ellipsis measure themselves; jsdom has no ResizeObserver.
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

const TICKET = {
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
}

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const Location = () => <div data-testid="location">{useLocation().pathname}</div>

let unsubscribeListeners: (() => void) | undefined

afterEach(() => {
  unsubscribeListeners?.()
  unsubscribeListeners = undefined
})

const renderAt = (path: string, role?: 'lead' | 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  // The app's focus and reconnect listeners, so a window focus refetches as in the browser.
  unsubscribeListeners = setupListeners(store.dispatch)
  if (role) {
    store.dispatch(
      setUser({
        id: role === 'lead' ? 1 : 2,
        username: role,
        name: role === 'lead' ? 'Lena' : 'Max',
        role,
        is_active: true,
        must_change_password: false,
        avatar_color: null,
      } as User),
    )
  }
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route path={RoutePaths.ticket} element={<TicketPage />} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('TicketPage /tickets/:ref', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('/tickets/42 loads the ticket, shows "UL-42 — title" and rewrites the URL to /tickets/UL-42', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, TICKET)
      return json(200, [])
    })
    renderAt('/tickets/42')

    expect(await screen.findByText('UL-42 — Fix login')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-42'))
    // The title card's Copy branch; the Development card's empty state may add a second one.
    expect(screen.getAllByRole('button', { name: /Copy branch/ }).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByTitle('feat/UL-42-fix-login')).toBeInTheDocument()
  })

  it('at 320 px the title keeps the full width and the buttons wrap below it (08-UAT seen in passing)', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, TICKET)
      return json(200, [])
    })
    renderAt('/tickets/42')
    const title = await screen.findByRole('heading', { level: 3, name: 'UL-42 — Fix login' })
    // The title may shrink below its text width and grows into the row; the row wraps, so the
    // Copy branch / Edit group drops to its own line instead of squeezing the title.
    expect(title).toHaveStyle({ minWidth: '0px', flexGrow: '1' })
    expect(title.parentElement).toHaveStyle({ display: 'flex', flexWrap: 'wrap' })
    const edit = screen.getByRole('button', { name: /Edit/ })
    expect(title.parentElement).toContainElement(edit)
  })

  it('shows the Development card second in the main column, before Attachments (U2)', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, TICKET)
      if (path.endsWith('/tickets/UL-42/development')) {
        return json(200, { ticket_key: 'UL-42', pull_requests: [], branches: [] })
      }
      return json(200, [])
    })
    renderAt('/tickets/UL-42')
    expect(await screen.findByText('No branches or pull requests yet')).toBeInTheDocument()
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map(
      (el) => el.textContent,
    )
    expect(titles.indexOf('Development')).toBeGreaterThanOrEqual(0)
    expect(titles.indexOf('Development')).toBeLessThan(titles.indexOf('Attachments'))
    expect(screen.getAllByRole('button', { name: /Copy branch/ })).toHaveLength(2)
  })

  it('shows the Docs card in the sidebar column before Activity, only when the ticket has doc links (U28)', async () => {
    const docLinks = [
      {
        path: 'tracker/architecture',
        anchor: 'data-model',
        page_title: 'Architecture: Project Tracker',
        section_heading: 'Data model',
        exists: true,
      },
    ]
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, { ...TICKET, doc_links: docLinks })
      return json(200, [])
    })
    renderAt('/tickets/UL-42')
    const row = await screen.findByRole('link', { name: 'Architecture: Project Tracker › Data model' })
    expect(row).toHaveAttribute('href', '/docs/tracker/architecture#data-model')
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map(
      (el) => el.textContent,
    )
    expect(titles.indexOf('Docs')).toBeGreaterThanOrEqual(0)
    expect(titles.indexOf('Docs')).toBeLessThan(titles.indexOf('Activity'))
  })

  it('shows no Docs card for a ticket without doc links', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/42')) return json(200, { ...TICKET, doc_links: [] })
      return json(200, [])
    })
    renderAt('/tickets/UL-42')
    expect(await screen.findByText('UL-42 — Fix login')).toBeInTheDocument()
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map(
      (el) => el.textContent,
    )
    expect(titles).toContain('Activity')
    expect(titles).not.toContain('Docs')
  })

  it('/tickets/abc shows the invalid-ref copy without calling fetch', async () => {
    renderAt('/tickets/abc')
    expect(screen.getByText("There's no ticket “abc”. Ticket keys look like UL-42.")).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 20))
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it.each(['/tickets/..%2Fhealth', '/tickets/42%2F..%2F..%2Fhealth', '/tickets/UL-42%3Fx'])(
    '%s cannot traverse: it shows the invalid-ref copy and sends no request (CR-UI-01)',
    async (path) => {
      renderAt(path)
      expect(screen.getByText(/^There's no ticket “.+”\. Ticket keys look like UL-42\.$/)).toBeInTheDocument()
      await act(async () => {})
      expect(fetchMock).not.toHaveBeenCalled()
    },
  )

  it('a 404 shows the not-found copy', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname
      if (path.endsWith('/tickets/7')) return json(404, { detail: 'Ticket not found', code: 'not_found' })
      return json(200, [])
    })
    renderAt('/tickets/UL-7')
    expect(await screen.findByText("UL-7 doesn't exist. It may have been deleted.")).toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-7')
  })
})

const cycleDetail = (key: string, over: Record<string, unknown> = {}) => ({
  cycle: {
    id: Number(key.slice(-2)),
    key,
    iso_year: 2026,
    iso_week: Number(key.slice(-2)),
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
  },
  tickets: [],
  counts: { tickets: 0, done: 0, unassigned: 0 },
})

const USERS = [
  { id: 1, username: 'lead', name: 'Lena', role: 'lead', is_active: true, must_change_password: false, avatar_color: null },
  { id: 2, username: 'member', name: 'Max', role: 'member', is_active: true, must_change_password: false, avatar_color: null },
]

describe('TicketPage: cycle, badges, plan links and Take', () => {
  const fetchMock = vi.fn()
  let current: Record<string, unknown> = {}

  // `ticket` is mutable so a take can change what the next GET returns.
  const serveTicket = (over: Record<string, unknown>) => {
    current = { ...TICKET, cycle_key: null, added_mid_cycle: false, carry_count: 0, ...over }
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'POST' && path === '/tickets/UL-42/take') {
        current = { ...current, assignees: [2] }
        return json(200, current)
      }
      if (path === '/tickets/42') return json(200, current)
      if (path === '/cycles/current') return json(200, cycleDetail('2026-W46'))
      if (path === '/cycles/next') {
        return json(200, cycleDetail('2026-W47', { status: 'planned', is_current: false, is_next: true }))
      }
      if (path === '/users') return json(200, USERS)
      return json(200, [])
    })
  }

  // The sidebar's Cycle row: the label and its value, after Assignees.
  const cycleRow = () => screen.getByText('Cycle', { selector: 'span' }).parentElement as HTMLElement

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('shows the badges and a "This week · 2026-W46" link under the title', async () => {
    serveTicket({ cycle_key: '2026-W46', added_mid_cycle: true, carry_count: 2 })
    renderAt('/tickets/UL-42', 'member')
    expect(await screen.findByText('UL-42 — Fix login')).toBeInTheDocument()
    expect(screen.getByLabelText('Added mid-cycle')).toBeInTheDocument()
    expect(screen.getByLabelText('Carried over 2 times')).toBeInTheDocument()
    const links = await screen.findAllByRole('link', { name: 'This week · 2026-W46' })
    // One in the meta row under the title, one in the sidebar Cycle row.
    expect(links).toHaveLength(2)
    for (const l of links) expect(l).toHaveAttribute('href', '/cycles')
  })

  it('the sidebar Cycle row reads "This week · 2026-W46" for an active-cycle ticket', async () => {
    serveTicket({ cycle_key: '2026-W46' })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    await waitFor(() =>
      expect(within(cycleRow()).getByRole('link', { name: 'This week · 2026-W46' })).toHaveAttribute(
        'href',
        '/cycles',
      ),
    )
  })

  it('a next-week ticket links to /cycles/next, and a past key to its page', async () => {
    serveTicket({ cycle_key: '2026-W47' })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    await waitFor(() =>
      expect(within(cycleRow()).getByRole('link', { name: 'Next week · 2026-W47' })).toHaveAttribute(
        'href',
        '/cycles/next',
      ),
    )
  })

  it('a ticket in a past cycle links to that cycle by key', async () => {
    serveTicket({ cycle_key: '2026-W44', status: 'DONE', assignees: [1] })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    await waitFor(() =>
      expect(within(cycleRow()).getByRole('link', { name: '2026-W44' })).toHaveAttribute(
        'href',
        '/cycles/2026-W44',
      ),
    )
  })

  it('"Not in a cycle" for a ticket with none; a member sees no plan links', async () => {
    serveTicket({ cycle_key: null })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    expect(within(cycleRow()).getByText('Not in a cycle')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Add to this week' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Add to next week' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Remove from cycle' })).not.toBeInTheDocument()
  })

  it('a lead on an open ticket with no cycle gets Add to this week / Add to next week', async () => {
    serveTicket({ cycle_key: null })
    renderAt('/tickets/UL-42', 'lead')
    await screen.findByText('UL-42 — Fix login')
    expect(screen.getByRole('link', { name: 'Add to this week' })).toHaveAttribute(
      'href',
      '/cycles?plan=1&add=UL-42',
    )
    expect(screen.getByRole('link', { name: 'Add to next week' })).toHaveAttribute(
      'href',
      '/cycles/next?plan=1&add=UL-42',
    )
    expect(screen.queryByRole('link', { name: 'Remove from cycle' })).not.toBeInTheDocument()
  })

  it('a lead on an active-cycle ticket gets Remove from cycle', async () => {
    serveTicket({ cycle_key: '2026-W46', assignees: [1] })
    renderAt('/tickets/UL-42', 'lead')
    await screen.findByText('UL-42 — Fix login')
    expect(await screen.findByRole('link', { name: 'Remove from cycle' })).toHaveAttribute(
      'href',
      '/cycles?plan=1&remove=UL-42',
    )
    expect(screen.queryByRole('link', { name: 'Add to this week' })).not.toBeInTheDocument()
  })

  it('a lead on a next-week ticket removes it through next week\'s Plan mode', async () => {
    serveTicket({ cycle_key: '2026-W47', assignees: [1] })
    renderAt('/tickets/UL-42', 'lead')
    await screen.findByText('UL-42 — Fix login')
    expect(await screen.findByRole('link', { name: 'Remove from cycle' })).toHaveAttribute(
      'href',
      '/cycles/next?plan=1&remove=UL-42',
    )
  })

  it('a lead on a DONE ticket with no cycle gets no Add links', async () => {
    serveTicket({ cycle_key: null, status: 'DONE', assignees: [1] })
    renderAt('/tickets/UL-42', 'lead')
    await screen.findByText('UL-42 — Fix login')
    expect(screen.queryByRole('link', { name: 'Add to this week' })).not.toBeInTheDocument()
  })

  it('Take shows for an open unassigned ticket; after a take it disappears and the assignee shows', async () => {
    serveTicket({ cycle_key: '2026-W46', assignees: [] })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    const take = screen.getByRole('button', { name: 'Take UL-42' })
    // Under Watch, in the sidebar.
    const watch = screen.getByRole('button', { name: /Watch/ })
    expect(watch.compareDocumentPosition(take) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(take)
    expect(await screen.findByText('UL-42 is yours.')).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Take UL-42' })).not.toBeInTheDocument(),
    )
    // A plain member sees the assignees as a read-only list, their own name marked (SUBLEAD-05).
    const list = await screen.findByRole('list', { name: 'Assignees' })
    expect(within(list).getByRole('listitem')).toHaveTextContent('Max (you)')
  })

  it('no Take for an assigned ticket or a DONE one', async () => {
    serveTicket({ assignees: [1] })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    expect(screen.queryByRole('button', { name: 'Take UL-42' })).not.toBeInTheDocument()
  })

  it('no Take for a DONE unassigned ticket', async () => {
    serveTicket({ status: 'DONE', assignees: [] })
    renderAt('/tickets/UL-42', 'member')
    await screen.findByText('UL-42 — Fix login')
    expect(screen.queryByRole('button', { name: 'Take UL-42' })).not.toBeInTheDocument()
  })
})

describe('TicketPage: label errors (WR-R2-01)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('a label change the server refuses shows the label limits, not a bare "Update failed"', async () => {
    const patches: unknown[] = []
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        patches.push(await req.json())
        return json(422, { detail: 'A ticket can have at most 20 labels.', code: 'invalid_labels' })
      }
      if (path === '/tickets/42') return json(200, { ...TICKET, labels: ['alpha', 'beta'] })
      return json(200, [])
    })
    renderAt('/tickets/42', 'member')
    await screen.findByText('UL-42 — Fix login')
    const alpha = await screen.findByTitle('alpha')
    const remove = alpha.querySelector('.ant-select-selection-item-remove') as HTMLElement
    fireEvent.click(remove)
    expect(
      await screen.findByText('A ticket can have at most 20 labels, each up to 50 characters long.'),
    ).toBeInTheDocument()
    expect(patches).toEqual([{ labels: ['beta'] }])
    expect(screen.queryByText('Update failed')).not.toBeInTheDocument()
  })
})

describe('TicketPage: the ТЗ card (D-10, D-14, U18, U21)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const TZ_ITEM = {
    code: 'TZ-CHAT-03',
    optional: false,
    required: true,
    section: 'CHAT',
    section_title: 'Чат',
    spec_line: null,
    status: 'NOT_STARTED',
    status_set_at: null,
    suggested_status: 'NOT_STARTED',
    suggestion_differs: false,
    text: 'Создание каналов и личных сообщений',
    tickets: [],
  }

  it('sits under the sidebar, before Docs and Activity', async () => {
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (path === '/tickets/42') {
        return json(200, {
          ...TICKET,
          tz_refs: [],
          tz_items: [],
          doc_links: [
            { path: 'tracker/a', anchor: null, page_title: 'A', section_heading: null, exists: true },
          ],
        })
      }
      if (path === '/tz/items') return json(200, { items: [TZ_ITEM] })
      return json(200, [])
    })
    renderAt('/tickets/UL-42', 'member')
    expect(await screen.findByText('No ТЗ items linked yet.')).toBeInTheDocument()
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map(
      (el) => el.textContent,
    )
    expect(titles.indexOf('ТЗ')).toBeGreaterThanOrEqual(0)
    expect(titles.indexOf('ТЗ')).toBeLessThan(titles.indexOf('Docs'))
    expect(titles.indexOf('Docs')).toBeLessThan(titles.indexOf('Activity'))
    // Under the sidebar: after its Phase field.
    const phase = screen.getByRole('combobox', { name: 'Phase' })
    const tzPicker = screen.getByRole('combobox', { name: 'Link a ТЗ item' })
    expect(phase.compareDocumentPosition(tzPicker) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('a member links TZ-CHAT-03: one PATCH, the row from the answer, "linked TZ-CHAT-03" in Activity', async () => {
    let server: Record<string, unknown> = { ...TICKET, tz_refs: [], tz_items: [] }
    let events: unknown[] = []
    const patches: unknown[] = []
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        const body = (await req.json()) as { tz_refs: string[] }
        patches.push(body)
        server = {
          ...server,
          tz_refs: body.tz_refs,
          tz_items: [{ code: 'TZ-CHAT-03', section: 'CHAT', text: TZ_ITEM.text, status: 'NOT_STARTED' }],
        }
        events = [
          {
            id: 9,
            ticket_id: 42,
            ticket_key: 'UL-42',
            actor_id: 2,
            kind: 'TZ_CHANGE',
            payload_json: { added: ['TZ-CHAT-03'], removed: [] },
            created_at: '2026-11-09T10:00:00Z',
          },
        ]
        return json(200, server)
      }
      if (path === '/tickets/42') return json(200, server)
      if (path === '/tickets/42/events') return json(200, events)
      if (path === '/tz/items') return json(200, { items: [TZ_ITEM] })
      if (path === '/users') return json(200, USERS)
      return json(200, [])
    })
    renderAt('/tickets/UL-42', 'member')
    const tzPicker = await screen.findByRole('combobox', { name: 'Link a ТЗ item' })
    await waitFor(() => expect(tzPicker).not.toBeDisabled())
    fireEvent.mouseDown(tzPicker)
    let option: Element | undefined
    await waitFor(() => {
      option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
        o.textContent?.startsWith('TZ-CHAT-03 · '),
      )
      expect(option).toBeDefined()
    })
    fireEvent.click(option as HTMLElement)
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-03'] }]))
    expect(await screen.findByRole('link', { name: 'TZ-CHAT-03' })).toHaveAttribute(
      'href',
      '/tz?item=TZ-CHAT-03',
    )
    // The PATCH refreshes the ticket's activity tag, so the line shows without a reload.
    expect(await screen.findByText('linked TZ-CHAT-03')).toBeInTheDocument()
  })

  it("refetches the ticket on window focus, so a pick keeps a teammate's MCP link (WR-01)", async () => {
    const TZ_04 = { ...TZ_ITEM, code: 'TZ-CHAT-04', text: 'Поиск по сообщениям' }
    const row = (item: typeof TZ_ITEM) => ({
      code: item.code,
      section: 'CHAT',
      text: item.text,
      status: 'NOT_STARTED',
    })
    let server: Record<string, unknown> = { ...TICKET, tz_refs: [], tz_items: [] }
    let events: unknown[] = []
    let gets = 0
    const patches: unknown[] = []
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        const body = (await req.json()) as { tz_refs: string[] }
        patches.push(body)
        server = {
          ...server,
          tz_refs: body.tz_refs,
          tz_items: [TZ_ITEM, TZ_04].filter((i) => body.tz_refs.includes(i.code)).map(row),
        }
        return json(200, server)
      }
      if (path === '/tickets/42') {
        gets += 1
        return json(200, server)
      }
      if (path === '/tickets/42/events') return json(200, events)
      if (path === '/tz/items') return json(200, { items: [TZ_ITEM, TZ_04] })
      if (path === '/users') return json(200, USERS)
      return json(200, [])
    })
    renderAt('/tickets/UL-42', 'member')
    const tzPicker = await screen.findByRole('combobox', { name: 'Link a ТЗ item' })
    await waitFor(() => expect(tzPicker).not.toBeDisabled())
    // A teammate's AI client links TZ-CHAT-04 over MCP while the page sits in another tab.
    server = { ...server, tz_refs: ['TZ-CHAT-04'], tz_items: [row(TZ_04)] }
    events = [
      {
        id: 9,
        ticket_id: 42,
        ticket_key: 'UL-42',
        actor_id: 2,
        kind: 'TZ_CHANGE',
        payload_json: { added: ['TZ-CHAT-04'], removed: [] },
        created_at: '2026-11-09T10:00:00Z',
      },
    ]
    const before = gets
    act(() => {
      window.dispatchEvent(new Event('focus'))
    })
    await waitFor(() => expect(gets).toBeGreaterThan(before))
    expect(await screen.findByRole('link', { name: 'TZ-CHAT-04' })).toBeInTheDocument()
    // The Activity card refetches too, so the change has its line (R2 IN-03).
    expect(await screen.findByText('linked TZ-CHAT-04')).toBeInTheDocument()
    fireEvent.mouseDown(tzPicker)
    let option: Element | undefined
    await waitFor(() => {
      option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
        o.textContent?.startsWith('TZ-CHAT-03 · '),
      )
      expect(option).toBeDefined()
    })
    fireEvent.click(option as HTMLElement)
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-04', 'TZ-CHAT-03'] }]))
  })
})

describe('TicketPage: the Dependencies card (Phase 9 D-10, UI-SPEC P4)', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it("renders the ticket's needs from its own answer, under the sidebar and before the ТЗ card", async () => {
    const needs = [{ id: 7, key: 'UL-7', title: 'Login API', status: 'IN_PROGRESS', closed: false }]
    fetchMock.mockImplementation(async (input: unknown) => {
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (path === '/tickets/42') {
        return json(200, {
          ...TICKET,
          depends_on: ['UL-7'],
          readiness: { ready: false, blocked_by: ['UL-7'], blocks_count: 0 },
          dependencies: { needs, blocks: [], ready: false, blocked_by: ['UL-7'] },
        })
      }
      return json(200, [])
    })
    renderAt('/tickets/UL-42', 'member')
    const list = await screen.findByRole('list', { name: 'Needs' })
    expect(within(list).getByRole('link', { name: 'Login API' })).toHaveAttribute('href', '/tickets/UL-7')
    expect(within(list).getByRole('img', { name: 'Open' })).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([r]) => urlOf(r).includes('/dependencies'))).toBe(false)
    const titles = Array.from(document.querySelectorAll('.ant-card-head-title')).map(
      (el) => el.textContent,
    )
    expect(titles.indexOf('Dependencies')).toBeGreaterThanOrEqual(0)
    expect(titles.indexOf('Dependencies')).toBeLessThan(titles.indexOf('ТЗ'))
    const phase = screen.getByRole('combobox', { name: 'Phase' })
    expect(phase.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
