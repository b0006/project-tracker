import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTicketQuery, type DependencyRef } from '@/entities/Ticket'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { EditTicketDependencies } from './EditTicketDependencies'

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

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const CLOSED = new Set(['DONE', 'WONTFIX'])

const ref = (id: number, status = 'TODO', title = `Ticket ${id}`): DependencyRef => ({
  id,
  key: `UL-${id}`,
  title,
  status,
  closed: CLOSED.has(status),
})

interface Deps {
  needs: DependencyRef[]
  blocks: DependencyRef[]
}

const ticketWith = ({ needs, blocks }: Deps, status = 'TODO') => {
  const open = needs.filter((n) => !n.closed).map((n) => n.key)
  return {
    id: 42,
    key: 'UL-42',
    branch_name: 'feat/UL-42-chat',
    title: 'Chat',
    body_md: '',
    area: 'FRONTEND',
    status,
    priority: 'MEDIUM',
    type: 'TASK',
    assignees: [],
    reporter_id: 1,
    labels: [],
    due_date: null,
    created_at: '2026-11-01T10:00:00Z',
    updated_at: '2026-11-01T10:00:00Z',
    closed_at: null,
    depends_on: needs.map((n) => n.key),
    readiness: {
      ready: open.length === 0,
      blocked_by: open,
      blocks_count: blocks.filter((b) => !b.closed).length,
    },
    dependencies: { needs, blocks, ready: open.length === 0, blocked_by: open },
  }
}

const hit = (id: number, title = `Ticket ${id}`) => ({
  kind: 'ticket',
  ticket_id: id,
  ticket_key: `UL-${id}`,
  id,
  title,
  snippet: title,
  rank: 1,
  created_at: '2026-11-01T10:00:00Z',
  exact: false,
})

type Role = 'lead' | 'sublead' | 'member'

const USERS: Record<Role, Partial<User>> = {
  lead: { id: 1, username: 'lead', name: 'Lena', role: 'lead' },
  sublead: { id: 3, username: 'sub', name: 'Sam', role: 'member', can_assign: true },
  member: { id: 2, username: 'member', name: 'Max', role: 'member' },
}

// The page's wiring: the card gets the cached ticket, refetched after every link change.
const Host = () => {
  const { currentData } = useGetTicketQuery(42)
  return currentData ? <EditTicketDependencies ticket={currentData} /> : null
}

const renderCard = (role: Role = 'lead') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      is_active: true,
      must_change_password: false,
      avatar_color: null,
      ...USERS[role],
    } as User),
  )
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <Host />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

interface Call {
  method: string
  path: string
  search: string
}

describe('EditTicketDependencies (Phase 9 D-02, D-07, D-12, UI-SPEC Contract 3)', () => {
  const fetchMock = vi.fn()
  let server: Deps
  let status: string
  let calls: Call[]
  let searchHits: ReturnType<typeof hit>[]
  let failSearch: boolean
  // The next link write answers this error instead (the server keeps its state).
  let nextError: { status: number; body: Record<string, unknown> } | null
  // While true, every link write waits until its release is called.
  let holdWrites: boolean
  let releases: (() => void)[]
  // The tree answers per direction; `treeFail` answers 500, `holdTree` waits for a release.
  let trees: Record<string, unknown>
  let treeFail: boolean
  let holdTree: boolean

  const titleOf = (id: number) => searchHits.find((h) => h.ticket_id === id)?.title

  beforeEach(() => {
    server = { needs: [], blocks: [] }
    status = 'TODO'
    calls = []
    searchHits = []
    failSearch = false
    nextError = null
    holdWrites = false
    releases = []
    trees = {}
    treeFail = false
    holdTree = false
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const url = new URL(urlOf(input))
      const path = url.pathname.replace(/^\/api\/v1/, '')
      calls.push({ method: req.method, path, search: url.search })
      if (path === '/tickets/42') return json(200, ticketWith(server, status))
      if (path === '/tickets/UL-42/dependencies/tree') {
        if (holdTree) await new Promise<void>((r) => releases.push(r))
        if (treeFail) return json(500, { detail: 'boom', code: 'internal' })
        return json(200, trees[url.searchParams.get('direction') ?? ''])
      }
      if (path === '/auth/me') return json(200, { is_active: true, must_change_password: false, ...USERS.member })
      const link = path.match(/^\/tickets\/(UL-\d+)\/dependencies\/(UL-\d+)$/)
      if (link) {
        if (holdWrites) await new Promise<void>((r) => releases.push(r))
        if (nextError) {
          const { status: code, body } = nextError
          nextError = null
          return json(code, body)
        }
        const [, from, to] = link
        const other = Number((from === 'UL-42' ? to : from).slice(3))
        if (req.method === 'PUT') {
          const row = ref(other, 'TODO', titleOf(other))
          server = from === 'UL-42'
            ? { ...server, needs: [...server.needs, row] }
            : { ...server, blocks: [...server.blocks, row] }
          return json(200, { needs: server.needs, blocks: server.blocks, ready: true, blocked_by: [] })
        }
        if (req.method === 'DELETE') {
          server = from === 'UL-42'
            ? { ...server, needs: server.needs.filter((n) => n.id !== other) }
            : { ...server, blocks: server.blocks.filter((b) => b.id !== other) }
          return new Response(null, { status: 204 })
        }
      }
      if (path === '/search') {
        if (failSearch) return json(500, { detail: 'boom', code: 'internal' })
        return json(200, { items: searchHits, total: searchHits.length, limit: 20 })
      }
      return json(200, [])
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    releases.forEach((r) => r())
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const ticketGets = () => calls.filter((c) => c.method === 'GET' && c.path === '/tickets/42').length
  const sent = (method: string, path: string) =>
    calls.filter((c) => c.method === method && c.path === path).length

  const options = () => Array.from(document.querySelectorAll('.ant-select-item-option'))

  const pickOption = async (key: string) => {
    let option: Element | undefined
    await waitFor(() => {
      option = options().find((o) => o.textContent?.startsWith(`${key} · `))
      expect(option).toBeDefined()
    })
    fireEvent.click(option as HTMLElement)
  }

  it('tracer: a lead adds a need in two clicks', async () => {
    searchHits = [hit(57, 'Message search')]
    renderCard('lead')

    expect(await screen.findByText('Needs nothing. This ticket can start any time.')).toBeInTheDocument()
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('Dependencies')

    fireEvent.click(screen.getByRole('button', { name: 'Needs: add a ticket UL-42 needs' }))
    const picker = screen.getByRole('combobox', { name: 'Find a ticket UL-42 needs' })
    await waitFor(() => expect(picker).toHaveFocus())
    expect(picker).toHaveAttribute('aria-expanded', 'true')

    fireEvent.change(picker, { target: { value: '57' } })
    await waitFor(() =>
      expect(calls.some((c) => c.path === '/search' && c.search === '?q=57&limit=20')).toBe(true),
    )
    await pickOption('UL-57')

    await waitFor(() =>
      expect(calls.some((c) => c.method === 'PUT' && c.path === '/tickets/UL-42/dependencies/UL-57')).toBe(
        true,
      ),
    )
    const list = await screen.findByRole('list', { name: 'Needs' })
    expect(within(list).getByRole('img', { name: 'Open' })).toBeInTheDocument()
    expect(within(list).getByText('UL-57')).toBeInTheDocument()
    expect(within(list).getByText('TODO')).toBeInTheDocument()
    expect(within(list).getByRole('link', { name: 'Message search' })).toHaveAttribute(
      'href',
      '/tickets/UL-57',
    )
    // The picker stays, open and cleared, for the next pick.
    const after = screen.getByRole('combobox', { name: 'Find a ticket UL-42 needs' })
    expect(after).toHaveValue('')
    await waitFor(() => expect(after).toHaveAttribute('aria-expanded', 'true'))
  })
  const openPicker = async (name: RegExp | string) => {
    fireEvent.click(await screen.findByRole('button', { name }))
    return screen.getByRole('combobox', { name: /^Find a ticket/ })
  }

  const popupText = () => document.querySelector('.ant-select-dropdown')?.textContent ?? ''

  it('the first line reads Blocked by with every open need as a link (no +n)', async () => {
    server = { needs: [ref(7), ref(8), ref(9, 'DONE')], blocks: [] }
    renderCard('member')
    const tag = (await screen.findByText(/^Blocked by/)).closest('.ant-tag') as HTMLElement
    expect(tag.textContent).toBe('Blocked by UL-7, UL-8')
    expect(within(tag).getByRole('link', { name: 'UL-7: Ticket 7' })).toHaveAttribute('href', '/tickets/UL-7')
    expect(within(tag).getByRole('link', { name: 'UL-8: Ticket 8' })).toHaveAttribute('href', '/tickets/UL-8')
    // The readiness line comes before the lists.
    const needs = screen.getByRole('list', { name: 'Needs' })
    expect(tag.compareDocumentPosition(needs) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('a closed ticket shows no readiness line, but its lists still show', async () => {
    server = { needs: [ref(7)], blocks: [ref(57)] }
    status = 'DONE'
    renderCard('lead')
    expect(await screen.findByRole('list', { name: 'Needs' })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Blocks' })).toBeInTheDocument()
    expect(screen.queryByText(/^Blocked by/)).not.toBeInTheDocument()
    expect(screen.queryByText(/^Blocks \d/)).not.toBeInTheDocument()
    expect(screen.queryByText('Ready')).not.toBeInTheDocument()
  })

  it('orders needs open first, then closed, each by key number', async () => {
    server = { needs: [ref(9, 'DONE'), ref(12), ref(3, 'WONTFIX'), ref(8, 'IN_PROGRESS')], blocks: [] }
    renderCard('member')
    const list = await screen.findByRole('list', { name: 'Needs' })
    const keys = within(list).getAllByRole('listitem').map((li) => li.querySelector('code')?.textContent)
    expect(keys).toEqual(['UL-8', 'UL-12', 'UL-3', 'UL-9'])
    expect(within(list).getAllByRole('img', { name: 'Open' })).toHaveLength(2)
    expect(within(list).getByRole('img', { name: 'Closed' })).toBeInTheDocument()
  })

  it("a WONTFIX need shows the won't fix mark and tag, and no WONTFIX status tag", async () => {
    server = { needs: [ref(3, 'WONTFIX')], blocks: [] }
    renderCard('member')
    const list = await screen.findByRole('list', { name: 'Needs' })
    expect(within(list).getByRole('img', { name: "Closed, won't fix" })).toBeInTheDocument()
    expect(within(list).getByText("won't fix")).toBeInTheDocument()
    expect(within(list).queryByText('WONTFIX')).not.toBeInTheDocument()
  })

  it('Blocks rows list each ticket with its status; empty groups read their lines', async () => {
    server = { needs: [], blocks: [ref(57, 'IN_PROGRESS', 'Search UI')] }
    renderCard('member')
    const blocks = await screen.findByRole('list', { name: 'Blocks' })
    expect(within(blocks).getByText('UL-57')).toBeInTheDocument()
    expect(within(blocks).getByText('IN_PROGRESS')).toBeInTheDocument()
    expect(within(blocks).queryByRole('img')).not.toBeInTheDocument()
    expect(within(blocks).getByRole('link', { name: 'Search UI' })).toHaveAttribute('href', '/tickets/UL-57')
    expect(screen.getByText('Needs nothing. This ticket can start any time.')).toBeInTheDocument()
  })

  it('an empty Blocks group reads its line', async () => {
    renderCard('member')
    expect(await screen.findByText('No ticket needs this one.')).toBeInTheDocument()
  })

  it('+ Blocks picking UL-60 sends PUT /tickets/UL-60/dependencies/UL-42', async () => {
    searchHits = [hit(60, 'Deploy')]
    renderCard('lead')
    const picker = await openPicker('Blocks: add a ticket that needs UL-42')
    expect(picker).toHaveAccessibleName('Find a ticket that needs UL-42')
    fireEvent.change(picker, { target: { value: 'deploy' } })
    await pickOption('UL-60')
    await waitFor(() => expect(sent('PUT', '/tickets/UL-60/dependencies/UL-42')).toBe(1))
    const blocks = await screen.findByRole('list', { name: 'Blocks' })
    expect(within(blocks).getByText('UL-60')).toBeInTheDocument()
  })

  it('both pickers leave out the ticket itself and every key in Needs or Blocks', async () => {
    server = { needs: [ref(7)], blocks: [ref(57)] }
    searchHits = [hit(42), hit(7), hit(57), hit(61)]
    renderCard('lead')
    for (const name of ['Needs: add a ticket UL-42 needs', 'Blocks: add a ticket that needs UL-42']) {
      const picker = await openPicker(name)
      fireEvent.change(picker, { target: { value: 'ticket' } })
      await waitFor(() => expect(options().map((o) => o.textContent)).toEqual(['UL-61 · Ticket 61']))
      fireEvent.keyDown(picker, { key: 'Escape' })
      await waitFor(() => expect(screen.queryByRole('combobox')).not.toBeInTheDocument())
    }
  })

  it('Esc folds the picker back and focus returns to its + button', async () => {
    renderCard('lead')
    const picker = await openPicker('Needs: add a ticket UL-42 needs')
    fireEvent.keyDown(picker, { key: 'Escape' })
    const button = await screen.findByRole('button', { name: 'Needs: add a ticket UL-42 needs' })
    await waitFor(() => expect(button).toHaveFocus())
  })

  it('blur with an empty search folds the picker back', async () => {
    renderCard('lead')
    const picker = await openPicker('Needs: add a ticket UL-42 needs')
    fireEvent.blur(picker)
    expect(await screen.findByRole('button', { name: 'Needs: add a ticket UL-42 needs' })).toBeInTheDocument()
  })

  it('picker states: a hint before typing, No ticket matches, and a failed search', async () => {
    renderCard('lead')
    const picker = await openPicker('Needs: add a ticket UL-42 needs')
    await waitFor(() => expect(popupText()).toContain('Type a key like UL-42 or words from the title.'))
    fireEvent.change(picker, { target: { value: 'nothing' } })
    await waitFor(() => expect(popupText()).toContain('No ticket matches.'))
    failSearch = true
    fireEvent.change(picker, { target: { value: 'boom' } })
    await waitFor(() => expect(popupText()).toContain("Couldn't search. Try again."))
  })

  it('× on a Needs row sends DELETE /tickets/UL-42/dependencies/UL-7 and focus moves to the next ×', async () => {
    server = { needs: [ref(7), ref(8)], blocks: [] }
    renderCard('lead')
    const remove = await screen.findByRole('button', { name: 'Remove UL-7 from what UL-42 needs' })
    expect(remove).toHaveAttribute('title', 'Remove from Needs')
    fireEvent.click(remove)
    await waitFor(() => expect(sent('DELETE', '/tickets/UL-42/dependencies/UL-7')).toBe(1))
    const next = screen.getByRole('button', { name: 'Remove UL-8 from what UL-42 needs' })
    await waitFor(() => expect(next).toHaveFocus())
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Remove UL-7 from what UL-42 needs' })).not.toBeInTheDocument(),
    )
    // The last row: focus moves to the group's + button.
    fireEvent.click(screen.getByRole('button', { name: 'Remove UL-8 from what UL-42 needs' }))
    await waitFor(() => expect(sent('DELETE', '/tickets/UL-42/dependencies/UL-8')).toBe(1))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Needs: add a ticket UL-42 needs' })).toHaveFocus(),
    )
  })

  it('× on a Blocks row sends DELETE /tickets/UL-57/dependencies/UL-42', async () => {
    server = { needs: [], blocks: [ref(57)] }
    renderCard('lead')
    const remove = await screen.findByRole('button', { name: 'Remove UL-42 from what UL-57 needs' })
    expect(remove).toHaveAttribute('title', 'Remove from Blocks')
    fireEvent.click(remove)
    await waitFor(() => expect(sent('DELETE', '/tickets/UL-57/dependencies/UL-42')).toBe(1))
    expect(await screen.findByText('No ticket needs this one.')).toBeInTheDocument()
  })

  it('a sub-lead sees the controls; a plain member sees the rows but no controls', async () => {
    server = { needs: [ref(7)], blocks: [ref(57)] }
    const sub = renderCard('sublead')
    expect(await screen.findByRole('button', { name: 'Needs: add a ticket UL-42 needs' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Blocks: add a ticket that needs UL-42' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Remove UL-7 from what UL-42 needs' })).toBeInTheDocument()
    sub.unmount()

    renderCard('member')
    expect(await screen.findByRole('list', { name: 'Needs' })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Blocks' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Needs: add/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Blocks: add/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Remove/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(screen.queryByText(/lead or a sub-lead/)).not.toBeInTheDocument()
  })

  it('a double click on × sends one DELETE; while it runs the body is busy and the rest disabled', async () => {
    server = { needs: [ref(7), ref(8)], blocks: [ref(57)] }
    holdWrites = true
    const { container } = renderCard('lead')
    const remove = await screen.findByRole('button', { name: 'Remove UL-7 from what UL-42 needs' })
    fireEvent.click(remove)
    fireEvent.click(remove)
    await waitFor(() => expect(container.querySelector('[aria-busy="true"]')).not.toBeNull())
    expect(remove).toHaveClass('ant-btn-loading')
    expect(screen.getByRole('button', { name: 'Remove UL-8 from what UL-42 needs' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Remove UL-42 from what UL-57 needs' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Needs: add a ticket UL-42 needs' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Blocks: add a ticket that needs UL-42' })).toBeDisabled()
    releases.forEach((r) => r())
    holdWrites = false
    await waitFor(() => expect(container.querySelector('[aria-busy="true"]')).toBeNull())
    expect(sent('DELETE', '/tickets/UL-42/dependencies/UL-7')).toBe(1)
  })

  it('a pick while a request runs is ignored and keeps the search text (IN-02)', async () => {
    searchHits = [hit(57, 'Message search')]
    holdWrites = true
    renderCard('lead')
    const picker = await openPicker('Needs: add a ticket UL-42 needs')
    fireEvent.change(picker, { target: { value: '57' } })
    await pickOption('UL-57')
    await waitFor(() => expect(sent('PUT', '/tickets/UL-42/dependencies/UL-57')).toBe(1))
    // The PUT is still running: a second pick must not vanish into the card's one-at-a-time guard.
    fireEvent.change(picker, { target: { value: '57' } })
    await pickOption('UL-57')
    expect(picker).toHaveValue('57')
    expect(sent('PUT', '/tickets/UL-42/dependencies/UL-57')).toBe(1)
    releases.forEach((r) => r())
    holdWrites = false
  })

  it('a forbidden answer toasts the dependency line, reads /auth/me once and drops to the read-only card', async () => {
    server = { needs: [ref(7)], blocks: [] }
    renderCard('sublead')
    const before = await screen.findByRole('button', { name: 'Remove UL-7 from what UL-42 needs' })
    const gets = ticketGets()
    nextError = { status: 403, body: { detail: 'raw detail', code: 'forbidden' } }
    fireEvent.click(before)
    expect(await screen.findByText('Only a lead or a sub-lead can change dependencies.')).toBeInTheDocument()
    expect(screen.queryByText('raw detail')).not.toBeInTheDocument()
    await waitFor(() => expect(sent('GET', '/auth/me')).toBe(1))
    await waitFor(() => expect(ticketGets()).toBeGreaterThan(gets))
    // /auth/me answered a plain member: the controls disappear.
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: /^Remove/ })).not.toBeInTheDocument(),
    )
    expect(sent('GET', '/auth/me')).toBe(1)
  })

  it('a dependency_cycle answer toasts the loop line with the path, and the ticket refetches', async () => {
    searchHits = [hit(12)]
    renderCard('lead')
    await screen.findByText('Needs nothing. This ticket can start any time.')
    const gets = ticketGets()
    const picker = await openPicker('Needs: add a ticket UL-42 needs')
    fireEvent.change(picker, { target: { value: '12' } })
    nextError = {
      status: 422,
      body: { detail: 'raw detail', code: 'dependency_cycle', path: ['UL-12', 'UL-9', 'UL-12'] },
    }
    await pickOption('UL-12')
    expect(
      await screen.findByText('That would make tickets wait on each other in a loop: UL-12 → UL-9 → UL-12'),
    ).toBeInTheDocument()
    await waitFor(() => expect(ticketGets()).toBeGreaterThan(gets))
    expect(sent('GET', '/auth/me')).toBe(0)
  })

  it('unknown_ticket_keys toasts the card-local line plus the keys', async () => {
    server = { needs: [ref(99)], blocks: [] }
    renderCard('lead')
    nextError = { status: 422, body: { detail: 'x', code: 'unknown_ticket_keys', keys: ['UL-99'] } }
    fireEvent.click(await screen.findByRole('button', { name: 'Remove UL-99 from what UL-42 needs' }))
    expect(
      await screen.findByText(
        "Some of these tickets don't exist anymore. Reload the page and try again. UL-99",
      ),
    ).toBeInTheDocument()
  })

  it('with 30 needs, + Needs is disabled with the cap line under it', async () => {
    server = { needs: Array.from({ length: 30 }, (_, i) => ref(100 + i)), blocks: [] }
    renderCard('lead')
    expect(await screen.findByRole('button', { name: 'Needs: add a ticket UL-42 needs' })).toBeDisabled()
    expect(screen.getByText('A ticket can need up to 30 other tickets.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Blocks: add a ticket that needs UL-42' })).not.toBeDisabled()
  })
  const treeNode = (id: number, children: unknown[] = [], over: Record<string, unknown> = {}) => ({
    id,
    key: `UL-${id}`,
    title: `Ticket ${id}`,
    status: 'TODO',
    closed: false,
    repeat: false,
    children,
    ...over,
  })
  const treeOf = (direction: string, nodes: unknown[]) => ({
    root: { id: 42, key: 'UL-42', title: 'Chat', status: 'TODO', closed: false },
    direction,
    nodes,
    truncated: false,
    max_depth: 30,
    max_nodes: 200,
  })
  const treeCalls = () => calls.filter((c) => c.path === '/tickets/UL-42/dependencies/tree')

  it('no Show tree when both lists are empty', async () => {
    renderCard('member')
    await screen.findByText('No ticket needs this one.')
    expect(screen.queryByRole('button', { name: 'Show tree' })).not.toBeInTheDocument()
  })

  it('Show tree fetches the Needs tree, expanded on level 1; Blocks refetches and resets; Expand all / Collapse all', async () => {
    server = { needs: [ref(9)], blocks: [ref(57)] }
    trees = {
      needs: treeOf('needs', [treeNode(9, [treeNode(4, [treeNode(2)])])]),
      blocks: treeOf('blocks', [treeNode(57, [treeNode(60)])]),
    }
    renderCard('member')
    const toggle = await screen.findByRole('button', { name: 'Show tree' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(treeCalls()).toHaveLength(0)
    fireEvent.click(toggle)
    const hide = screen.getByRole('button', { name: 'Hide tree' })
    expect(hide).toHaveAttribute('aria-expanded', 'true')
    const region = await screen.findByRole('region', { name: 'Dependency tree' })
    expect(document.getElementById(hide.getAttribute('aria-controls') ?? '')).toContainElement(region)
    expect(treeCalls()[0].search).toBe('?direction=needs')
    expect(within(region).getByText('UL-4')).toBeInTheDocument()
    expect(within(region).queryByText('UL-2')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Expand all' }))
    expect(within(region).getByText('UL-2')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Collapse all' }))
    await waitFor(() => expect(within(region).queryByText('UL-4')).not.toBeInTheDocument())

    fireEvent.click(screen.getByRole('radio', { name: 'Blocks' }))
    await waitFor(() => expect(treeCalls().some((c) => c.search === '?direction=blocks')).toBe(true))
    const blocks = await screen.findByRole('region', { name: 'Dependency tree' })
    // Level 1 expanded again for the new direction.
    expect(await within(blocks).findByText('UL-60')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Hide tree' }))
    expect(screen.queryByRole('region', { name: 'Dependency tree' })).not.toBeInTheDocument()
  })

  it('starts on Blocks when the ticket needs nothing', async () => {
    server = { needs: [], blocks: [ref(57)] }
    trees = { blocks: treeOf('blocks', [treeNode(57)]) }
    renderCard('member')
    fireEvent.click(await screen.findByRole('button', { name: 'Show tree' }))
    await waitFor(() => expect(treeCalls()[0]?.search).toBe('?direction=blocks'))
    expect(screen.getByRole('radio', { name: 'Blocks' })).toBeChecked()
  })

  it('shows Loading the tree… while it loads, and a failed load offers Try again', async () => {
    server = { needs: [ref(9)], blocks: [] }
    trees = { needs: treeOf('needs', [treeNode(9)]) }
    holdTree = true
    treeFail = true
    renderCard('member')
    fireEvent.click(await screen.findByRole('button', { name: 'Show tree' }))
    expect(await screen.findByText('Loading the tree…')).toBeInTheDocument()
    releases.forEach((r) => r())
    holdTree = false
    expect(await screen.findByText("Couldn't load the tree.")).toBeInTheDocument()
    treeFail = false
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    const region = await screen.findByRole('region', { name: 'Dependency tree' })
    expect(within(region).getByText('UL-9')).toBeInTheDocument()
  })
})
