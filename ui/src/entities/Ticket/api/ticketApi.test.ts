import { configureStore } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import { ticketApi } from './ticketApi'

// A stand-in for the dashboard query (same tag), so this test needs no other entity.
const probe = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    probeDashboard: b.query<unknown, void>({
      query: () => '/dashboard',
      providesTags: [{ type: 'Dashboard', id: 'ME' }],
    }),
  }),
})

const json = (status: number, body: unknown) =>
  new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const fetchMock = vi.fn()
const gets: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  gets.length = 0
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'DELETE') return new Response(null, { status: 204 })
    gets.push(path)
    if (path === '/dashboard') return json(200, {})
    return json(200, { cycle: { key: '2026-W46' }, tickets: [], counts: { tickets: 0, done: 0, unassigned: 0 } })
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('ticketApi cache tags', () => {
  // A delete can take a ticket out of a cycle, the Unassigned card and the dashboard (WR-UI-06).
  it('deleteTicket refetches the cycle views and the dashboard', async () => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const subs = [
      store.dispatch(trackerApi.endpoints.getCycle.initiate({ cycle: 'current' })),
      store.dispatch(trackerApi.endpoints.cycleUnassigned.initiate({ cycle: 'current' })),
      store.dispatch(probe.endpoints.probeDashboard.initiate()),
    ]
    await Promise.all(subs)
    expect([...gets].sort()).toEqual(['/cycles/current', '/cycles/current/unassigned', '/dashboard'])

    gets.length = 0
    await store.dispatch(ticketApi.endpoints.deleteTicket.initiate(9))
    await vi.waitFor(() =>
      expect([...gets].sort()).toEqual(['/cycles/current', '/cycles/current/unassigned', '/dashboard']),
    )
    subs.forEach((s) => s.unsubscribe())
  })

  // UI2-CR-01: every ticket write can change who runs what, Free, stuck flags and progress, so
  // the Team page and My work (tag 'team') refetch instead of showing a cached view.
  it.each([
    ['createTicket', () => ticketApi.endpoints.createTicket.initiate({ title: 'x', area: 'FRONTEND' } as never)],
    ['patchTicket', () => ticketApi.endpoints.patchTicket.initiate({ id: 9, patch: { status: 'DONE' } as never })],
    ['deleteTicket', () => ticketApi.endpoints.deleteTicket.initiate(9)],
    ['bulkPatchTickets', () => ticketApi.endpoints.bulkPatchTickets.initiate([])],
  ])('%s refetches the team views', async (_name, write) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const subs = [
      store.dispatch(trackerApi.endpoints.teamStatus.initiate()),
      store.dispatch(trackerApi.endpoints.getMyWork.initiate()),
      store.dispatch(trackerApi.endpoints.specProgress.initiate()),
    ]
    await Promise.all(subs)
    gets.length = 0
    await store.dispatch(write() as never)
    await vi.waitFor(() =>
      expect([...gets].filter((g) => !g.startsWith('/tickets')).sort()).toEqual(
        ['/me/work', '/specs/progress', '/team/status'],
      ),
    )
    subs.forEach((s) => s.unsubscribe())
  })
})

describe('dependency links (Phase 9 D-19)', () => {
  const link = { ticket: { id: 42, key: 'UL-42' }, dependsOn: { id: 7, key: 'UL-7' } }

  it.each([
    ['addDependency', 'PUT', () => ticketApi.endpoints.addDependency.initiate(link)],
    ['removeDependency', 'DELETE', () => ticketApi.endpoints.removeDependency.initiate(link)],
  ])('%s sends %s to the one link and refetches both tickets and the history', async (_n, method, write) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const subs = [
      store.dispatch(ticketApi.endpoints.getTicket.initiate(42)),
      store.dispatch(ticketApi.endpoints.getTicket.initiate(7)),
      store.dispatch(ticketApi.endpoints.listEvents.initiate(42)),
    ]
    await Promise.all(subs)
    gets.length = 0
    fetchMock.mockClear()
    await store.dispatch(write() as never)
    const sent = fetchMock.mock.calls.map(([r]) => r as Request)
    expect(sent[0].method).toBe(method)
    expect(new URL(sent[0].url).pathname).toBe('/api/v1/tickets/UL-42/dependencies/UL-7')
    await vi.waitFor(() =>
      expect([...gets].sort()).toEqual(
        expect.arrayContaining(['/tickets/42', '/tickets/42/events', '/tickets/7']),
      ),
    )
    subs.forEach((s) => s.unsubscribe())
  })
})

// WR-01: a ticket answer embeds its neighbours' status and readiness, so a status edit or a
// delete of UL-7 refetches UL-12's open page and drops its cached copy (Back reads it fresh).
describe('a neighbour write refreshes the ticket page (WR-01)', () => {
  it.each([
    ['patchTicket', () => ticketApi.endpoints.patchTicket.initiate({ id: 7, patch: { status: 'DONE' } as never })],
    ['deleteTicket', () => ticketApi.endpoints.deleteTicket.initiate(7)],
  ])('%s of UL-7 refetches UL-12, open or cached', async (_n, write) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const open = store.dispatch(ticketApi.endpoints.getTicket.initiate(12))
    const cached = store.dispatch(ticketApi.endpoints.getTicket.initiate(13))
    await Promise.all([open, cached])
    cached.unsubscribe() // UL-13 is the page the user left: cached, nobody watching
    gets.length = 0
    await store.dispatch(write() as never)
    await vi.waitFor(() => expect(gets).toContain('/tickets/12'))
    expect(ticketApi.endpoints.getTicket.select(13)(store.getState()).status).toBe('uninitialized')

    gets.length = 0
    const back = store.dispatch(ticketApi.endpoints.getTicket.initiate(13))
    await back
    expect(gets).toContain('/tickets/13')
    back.unsubscribe()
    open.unsubscribe()
  })
})
