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
  let calls: Call[]
  let searchHits: ReturnType<typeof hit>[]

  beforeEach(() => {
    server = { needs: [], blocks: [] }
    calls = []
    searchHits = []
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const url = new URL(urlOf(input))
      const path = url.pathname.replace(/^\/api\/v1/, '')
      calls.push({ method: req.method, path, search: url.search })
      if (path === '/tickets/42') return json(200, ticketWith(server))
      const link = path.match(/^\/tickets\/(UL-\d+)\/dependencies\/(UL-\d+)$/)
      if (link && req.method === 'PUT') {
        const [, from, to] = link
        const id = Number(to.slice(3))
        const known = searchHits.find((h) => h.ticket_id === id)
        if (from === 'UL-42') server = { ...server, needs: [...server.needs, ref(id, 'TODO', known?.title)] }
        return json(200, { needs: server.needs, blocks: server.blocks, ready: true, blocked_by: [] })
      }
      if (path === '/search') return json(200, { items: searchHits, total: searchHits.length, limit: 20 })
      return json(200, [])
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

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
})
