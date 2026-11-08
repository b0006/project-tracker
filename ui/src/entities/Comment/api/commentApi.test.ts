import { configureStore } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import { commentApi } from './commentApi'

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

describe('commentApi cache tags', () => {
  // UI2-CR-01: a comment moves the author's last active day and may mention someone.
  it.each([
    ['addComment', () => commentApi.endpoints.addComment.initiate({ ticketId: 9, body_md: 'hi @bob' })],
    ['editComment', () => commentApi.endpoints.editComment.initiate({ id: 3, ticketId: 9, body_md: 'x' })],
    ['deleteComment', () => commentApi.endpoints.deleteComment.initiate({ id: 3, ticketId: 9 })],
  ])('%s refetches the team views', async (_name, write) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const subs = [
      store.dispatch(trackerApi.endpoints.teamStatus.initiate()),
      store.dispatch(trackerApi.endpoints.getMyWork.initiate()),
    ]
    await Promise.all(subs)
    gets.length = 0
    await store.dispatch(write() as never)
    await vi.waitFor(() =>
      expect([...gets].filter((g) => !g.startsWith('/tickets') && !g.startsWith('/comments')).sort()).toEqual([
        '/me/work',
        '/team/status',
      ]),
    )
    subs.forEach((s) => s.unsubscribe())
  })

  // A stand-in for entities/Ticket's getTicket (same tag), without importing another entity.
  const ticketProbe = rtkApi.injectEndpoints({
    endpoints: (b) => ({
      probeTicket: b.query<unknown, number>({
        query: (id) => `/tickets/${id}`,
        providesTags: (_r, _e, id) => [{ type: 'Ticket', id }],
      }),
    }),
  })

  // RESEARCH Q11: the ticket's doc_links come from its comments too, so an edit or a delete
  // refetches the ticket (as add already did).
  it.each([
    ['addComment', () => commentApi.endpoints.addComment.initiate({ ticketId: 9, body_md: 'hi' })],
    ['editComment', () => commentApi.endpoints.editComment.initiate({ id: 3, ticketId: 9, body_md: 'x' })],
    ['deleteComment', () => commentApi.endpoints.deleteComment.initiate({ id: 3, ticketId: 9 })],
  ])('%s refetches the ticket, so its Docs card follows the comment', async (_name, write) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    const sub = store.dispatch(ticketProbe.endpoints.probeTicket.initiate(9))
    await sub
    gets.length = 0
    await store.dispatch(write() as never)
    await vi.waitFor(() => expect(gets).toContain('/tickets/9'))
    sub.unsubscribe()
  })
})
