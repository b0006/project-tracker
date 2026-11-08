import { configureStore } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import './cacheTags'

// A query that provides `Ticket` the way the ticket page's getTicket does, without importing
// another entity: a doc write refetches it only if the write invalidates `Ticket` (IN-01, R2 WR-03).
const probeApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    ticketProbe: build.query<unknown, void>({
      query: () => '/tickets/UL-1',
      providesTags: [{ type: 'Ticket', id: 1 }],
    }),
  }),
})

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const page = { id: 12, path: 'product/login-flow', title: 'Login flow', archived: false }

const fetchMock = vi.fn()
const ticketReads = () =>
  fetchMock.mock.calls.filter(([req]) => new URL((req as Request).url).pathname.endsWith('/tickets/UL-1'))
    .length

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname
    if (path.endsWith('/tickets/UL-1')) return json(200, { id: 1 })
    if (req.method === 'PUT') return json(200, { changed: true, page })
    return json(200, page)
  })
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const writes = {
  create: () =>
    trackerApi.endpoints.createDocPage.initiate({
      docCreateRequest: { path: page.path, title: page.title, body_md: '' } as never,
    }),
  save: () =>
    trackerApi.endpoints.saveDocPage.initiate({ pageId: 12, docSaveRequest: {} as never }),
  archive: () => trackerApi.endpoints.archiveDocPage.initiate({ pageId: 12 }),
  unarchive: () => trackerApi.endpoints.unarchiveDocPage.initiate({ pageId: 12 }),
}

describe('doc writes refresh the ticket Docs card', () => {
  it.each(Object.keys(writes) as (keyof typeof writes)[])(
    '%s invalidates Ticket, so a mounted ticket query refetches',
    async (name) => {
      const store = configureStore({
        reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
        middleware: (gDM) => gDM().concat(rtkApi.middleware),
      })
      const sub = store.dispatch(probeApi.endpoints.ticketProbe.initiate())
      await sub
      expect(ticketReads()).toBe(1)
      await store.dispatch(writes[name]())
      await vi.waitFor(() => expect(ticketReads()).toBe(2))
      sub.unsubscribe()
    },
  )
})
