import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PhaseDetail } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken, type TicketResponse } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { PhasePage } from './PhasePage'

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

const ticket = (over: Partial<TicketResponse> = {}): TicketResponse => ({
  id: 42,
  key: 'UL-42',
  title: 'Send a message with a status',
  status: 'IN_PROGRESS',
  priority: 'HIGH',
  assignees: [],
  area: 'FULLSTACK',
  body_md: '',
  branch_name: 'ul-42',
  closed_at: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  due_date: null,
  labels: [],
  reporter_id: 1,
  type: 'TASK',
  cycle_key: null,
  added_mid_cycle: false,
  carry_count: 0,
  ...over,
})

const phase = (over: Partial<PhaseDetail> = {}): PhaseDetail => ({
  id: 5,
  num: '5',
  title: 'Каналы и сообщения — каналы и ЛС, отправка со статусом',
  theme: 'Каналы и сообщения',
  scope: ['каналы и ЛС', 'отправка со статусом'],
  is_backlog: false,
  area: 'FULLSTACK',
  status: 'IN_PROGRESS',
  optional: false,
  schedule: 'W3–W4 (демо 1)',
  spec_labels: ['spec:messaging'],
  notes_md: null,
  goal: 'Members **chat** in channels.',
  success_criteria: ['A member sends a message', 'History scrolls back'],
  depends_on: [{ num: '3', title: 'Auth — login, roles', status: 'DONE' }],
  blocks: [{ num: '6', title: 'Files — upload, previews', status: 'TODO' }],
  ready: true,
  progress: { done: 1, total: 3, open_tickets: 2, by_status: {} },
  closed_at: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  revision: 4,
  tickets: [
    ticket(),
    ticket({
      id: 43,
      key: 'UL-43',
      title: 'Scroll the history',
      status: 'TODO',
      readiness: { ready: false, blocked_by: ['UL-42'], blocks_count: 0 },
    }),
    ticket({ id: 44, key: 'UL-44', title: 'Channel list', status: 'DONE' }),
  ],
  ...over,
})

const member = {
  id: 4,
  username: 'max',
  name: 'Max',
  role: 'member',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const lead = { ...member, id: 1, username: 'lead', name: 'Lead', role: 'lead' } as User

const fetchMock = vi.fn()
const requests: string[] = []
// Answers the last 'held' GET /phases/{num} (a reply the test releases when it wants).
let release: ((r: Response) => void) | null = null

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  release = null
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  document.title = 'Before'
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

type Reply = PhaseDetail | 'pending' | 'held' | 404 | 500

// `replies` answer GET /phases/{num} in turn; the last one repeats.
const renderPage = (url: string, replies: Reply | Reply[] = phase()) => {
  const queue = Array.isArray(replies) ? [...replies] : [replies]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(member))
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    if (path.startsWith('/phases/')) {
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') return new Promise<Response>(() => {})
      if (reply === 'held') {
        return new Promise<Response>((resolve) => {
          release = resolve
        })
      }
      if (reply === 404) return json(404, { detail: 'nope', code: 'not_found' })
      if (reply === 500) return json(500, { detail: 'boom', code: 'internal_error' })
      return json(200, reply)
    }
    if (path === '/users') return json(200, [])
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  const tree = () => (
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          <Routes>
            <Route path="/roadmap/:num" element={<PhasePage />} />
            <Route path="/roadmap" element={<p>Roadmap page</p>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>
  )
  const view = render(tree())
  // A new mount of the page against the same store (the cache entry survives the unmount for
  // `keepUnusedDataFor`), as when the user navigates away and back.
  const remount = () => {
    view.unmount()
    return render(tree())
  }
  return Object.assign(view, { store, remount })
}

const phaseRequests = () => requests.filter((p) => p.startsWith('/phases'))

describe('PhasePage', () => {
  it('renders phase 5 with goal, criteria, dependencies and the tickets table', async () => {
    renderPage('/roadmap/5')
    expect(
      await screen.findByRole('heading', { level: 3, name: '5 · Каналы и сообщения' }),
    ).toBeInTheDocument()
    expect(requests).toContain('/phases/5')
    const crumbs = document.querySelector('.ant-breadcrumb') as HTMLElement
    expect(within(crumbs).getByRole('link', { name: 'Roadmap' })).toHaveAttribute('href', '/roadmap')
    expect(within(crumbs).getByText('Phase 5')).toBeInTheDocument()
    expect(screen.getByText('каналы и ЛС, отправка со статусом')).toBeInTheDocument()
    expect(screen.getByText('chat').tagName).toBe('STRONG')
    expect(screen.getByText('A member sends a message').closest('ol')).not.toBeNull()
    expect(screen.getByRole('link', { name: 'Phase 3: Auth — login, roles' })).toHaveAttribute(
      'href',
      '/roadmap/3',
    )
    expect(screen.getByRole('link', { name: 'Phase 6: Files — upload, previews' })).toBeInTheDocument()
    const table = screen.getByRole('table')
    expect(within(table).getByRole('link', { name: 'Send a message with a status' })).toHaveAttribute(
      'href',
      '/tickets/UL-42',
    )
    for (const col of ['Key', 'Title', 'Status', 'Readiness', 'Priority', 'Difficulty', 'Assignees']) {
      expect(within(table).getByRole('columnheader', { name: col })).toBeInTheDocument()
    }
    const scrollRow = within(table).getByRole('link', { name: 'Scroll the history' }).closest('tr') as HTMLElement
    expect(within(scrollRow).getByText(/Blocked by/)).toBeInTheDocument()
    expect(within(scrollRow).getByRole('link', { name: 'UL-42' })).toHaveAttribute('href', '/tickets/UL-42')
    expect(screen.getByText('1 / 3 done · 2 open tickets')).toBeInTheDocument()
    expect(document.title).toBe(`Phase 5 · Roadmap · ${APP_NAME}`)
  })

  it.each(['..%2Fusers', '5.02', '999'])(
    'sends no request for the malformed number %s and shows the 404',
    async (raw) => {
      renderPage(`/roadmap/${raw}`)
      const shown = decodeURIComponent(raw)
      expect(await screen.findByText(`No phase ${shown}`)).toBeInTheDocument()
      expect(
        screen.getByText(
          `There's no phase ${shown} on the roadmap. It may have been renumbered or deleted.`,
        ),
      ).toBeInTheDocument()
      await new Promise((r) => setTimeout(r, 20))
      expect(requests).toEqual([])
      expect(document.title).toBe('Before')
    },
  )

  it('shows the 404 Result for a server not_found, and Go to Roadmap leaves', async () => {
    renderPage('/roadmap/77', 404)
    expect(await screen.findByText('No phase 77')).toBeInTheDocument()
    expect(phaseRequests()).toEqual(['/phases/77'])
    const go = screen.getByRole('button', { name: 'Go to Roadmap' })
    expect(go).toHaveClass('ant-btn-primary')
    fireEvent.click(go)
    expect(await screen.findByText('Roadmap page')).toBeInTheDocument()
  })

  it('keeps the breadcrumb while loading and shows a skeleton', async () => {
    renderPage('/roadmap/5', 'pending')
    expect(await screen.findByText('Phase 5')).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeNull()
    expect(document.title).toBe('Before')
  })

  it('shows the error Alert and reloads the phase', async () => {
    renderPage('/roadmap/5', [500, phase()])
    expect(await screen.findByText("Couldn't load this phase.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload phase' }))
    expect(
      await screen.findByRole('heading', { level: 3, name: '5 · Каналы и сообщения' }),
    ).toBeInTheDocument()
    expect(phaseRequests()).toEqual(['/phases/5', '/phases/5'])
  })

  it('replaces a cached phase with the 404 when a refetch says it is gone', async () => {
    const { store } = renderPage('/roadmap/5', [phase(), 404])
    expect(
      await screen.findByRole('heading', { level: 3, name: '5 · Каналы и сообщения' }),
    ).toBeInTheDocument()
    // What a focus refetch does after another lead renumbered or deleted phase 5.
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    expect(await screen.findByText('No phase 5')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 3, name: '5 · Каналы и сообщения' })).toBeNull()
    expect(phaseRequests()).toEqual(['/phases/5', '/phases/5'])
    expect(document.title).toBe('Before')
  })

  it('keeps the 404 through later refetches until one succeeds', async () => {
    const { store } = renderPage('/roadmap/5', [phase(), 404, 'held', phase({ revision: 6 })])
    const heading = () => screen.queryByRole('heading', { level: 3, name: '5 · Каналы и сообщения' })
    await waitFor(() => expect(heading()).not.toBeNull())
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    expect(await screen.findByText('No phase 5')).toBeInTheDocument()

    // A focus refetch that has not answered yet: the deleted phase must not come back.
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    await waitFor(() => expect(phaseRequests()).toHaveLength(3))
    expect(heading()).toBeNull()
    expect(screen.getByText('No phase 5')).toBeInTheDocument()

    // It then fails for another reason: still the 404, never "may be out of date".
    release?.(json(500, { detail: 'boom', code: 'internal_error' }))
    const phaseStatus = () =>
      Object.values(store.getState()[rtkApi.reducerPath].queries).find(
        (q) => q?.endpointName === 'getPhase',
      )?.status
    await waitFor(() => expect(phaseStatus()).toBe('rejected'))
    expect(heading()).toBeNull()
    expect(screen.getByText('No phase 5')).toBeInTheDocument()
    expect(screen.queryByText("Couldn't refresh this phase.")).toBeNull()
    expect(screen.queryByRole('combobox')).toBeNull()

    // A fetch that succeeds (the number exists again) shows the phase.
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    await waitFor(() => expect(heading()).not.toBeNull())
    expect(screen.queryByText('No phase 5')).toBeNull()
    expect(phaseRequests()).toHaveLength(4)
  })

  it('shows the 404 on a remount while the cached error is still the 404', async () => {
    // The lead's view, so the status Select and Edit phase would show with the stale phase.
    const { store, remount } = renderPage('/roadmap/5', [phase(), 404, 'held'])
    store.dispatch(setUser(lead))
    const heading = () => screen.queryByRole('heading', { level: 3, name: '5 · Каналы и сообщения' })
    await waitFor(() => expect(heading()).not.toBeNull())
    expect(screen.getByRole('combobox')).toBeInTheDocument()
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    expect(await screen.findByText('No phase 5')).toBeInTheDocument()

    // A focus refetch starts and does not answer; the user leaves and comes back meanwhile. The
    // new mount has no memory of the 404, but the cache still holds it as its last error, next to
    // the old phase, while the request runs.
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    await waitFor(() => expect(phaseRequests()).toHaveLength(3))
    remount()
    expect(screen.getByText('No phase 5')).toBeInTheDocument()
    expect(heading()).toBeNull()
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit phase' })).toBeNull()
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.getByText('No phase 5')).toBeInTheDocument()
    expect(heading()).toBeNull()
    expect(document.title).toBe('Before')
  })

  it('keeps the cached phase with a warning when a refetch fails for another reason', async () => {
    const { store } = renderPage('/roadmap/5', [phase(), 500, phase({ revision: 5 })])
    expect(
      await screen.findByRole('heading', { level: 3, name: '5 · Каналы и сообщения' }),
    ).toBeInTheDocument()
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Phase', id: '5' }]))
    expect(await screen.findByText("Couldn't refresh this phase.")).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 3, name: '5 · Каналы и сообщения' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload phase' }))
    await waitFor(() => expect(screen.queryByText("Couldn't refresh this phase.")).toBeNull())
    expect(phaseRequests()).toEqual(['/phases/5', '/phases/5', '/phases/5'])
  })

  it('titles a backlog phase by its number', async () => {
    renderPage(
      '/roadmap/999.4',
      phase({ num: '999.4', is_backlog: true, theme: null, scope: [], title: 'Web Push', status: 'TODO' }),
    )
    expect(await screen.findByRole('heading', { level: 3, name: '999.4 · Web Push' })).toBeInTheDocument()
    expect(document.title).toBe(`999.4 · Roadmap · ${APP_NAME}`)
  })

  it('says so when the phase has no tickets', async () => {
    renderPage(
      '/roadmap/5',
      phase({ tickets: [], progress: { done: 0, total: 0, open_tickets: 0, by_status: {} } }),
    )
    expect(
      await screen.findByText(
        'No tickets in this phase yet. Set the Phase field on a ticket to add it here.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('No tickets yet')).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('restores the previous title on unmount', async () => {
    const { unmount } = renderPage('/roadmap/5')
    await waitFor(() => expect(document.title).toBe(`Phase 5 · Roadmap · ${APP_NAME}`))
    unmount()
    expect(document.title).toBe('Before')
  })
})
