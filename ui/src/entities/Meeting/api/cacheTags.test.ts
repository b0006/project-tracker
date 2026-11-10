import { configureStore } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import './cacheTags'

// Two queries that provide the Docs tags the way `entities/Doc` does (the tree, and one page by
// its path), without importing another entity: Create notes refetches them only if it
// invalidates those tags (R1 IN-05).
const probeApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    treeProbe: build.query<unknown, void>({
      query: () => '/docs/tree',
      providesTags: ['DocTree'],
    }),
    pageProbe: build.query<unknown, string>({
      query: (path) => `/docs/pages/${path}`,
      providesTags: (_r, _e, path) => [{ type: 'Doc', id: path }],
    }),
  }),
})

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const NOTES = 'meetings/2026-11-12-weekly-sync'
let notesAnswer: Response = json(200, { created: true, notes_path: NOTES })
const fetchMock = vi.fn()
const reads = (suffix: string) =>
  fetchMock.mock.calls.filter(([req]) => {
    const r = req as Request
    return r.method === 'GET' && new URL(r.url).pathname.endsWith(suffix)
  }).length

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    if (req.method === 'POST') return notesAnswer.clone()
    return json(200, {})
  })
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const setup = async () => {
  const store = configureStore({
    reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  const tree = store.dispatch(probeApi.endpoints.treeProbe.initiate())
  const page = store.dispatch(probeApi.endpoints.pageProbe.initiate(NOTES))
  const other = store.dispatch(probeApi.endpoints.pageProbe.initiate('project/sync'))
  await Promise.all([tree, page, other])
  return store
}

const createNotes = () =>
  trackerApi.endpoints.createMeetingNotes.initiate({ meetingId: 3, occurrenceDate: '2026-11-12' })

describe('Create notes refreshes the Docs caches (R1 IN-05)', () => {
  it('a new notes page refetches the Docs tree and that page, and no other page', async () => {
    notesAnswer = json(200, { created: true, notes_path: NOTES })
    const store = await setup()
    expect([reads('/docs/tree'), reads(`/${NOTES}`), reads('/project/sync')]).toEqual([1, 1, 1])
    await store.dispatch(createNotes())
    await vi.waitFor(() => expect(reads('/docs/tree')).toBe(2))
    await vi.waitFor(() => expect(reads(`/${NOTES}`)).toBe(2))
    expect(reads('/project/sync')).toBe(1)
  })

  it('a notes page that already existed refetches only that page', async () => {
    notesAnswer = json(200, { created: false, notes_path: NOTES })
    const store = await setup()
    await store.dispatch(createNotes())
    await vi.waitFor(() => expect(reads(`/${NOTES}`)).toBe(2))
    expect(reads('/docs/tree')).toBe(1)
  })

  it('a refused Create notes refreshes nothing', async () => {
    notesAnswer = json(409, { detail: 'cancelled', code: 'meeting_cancelled' })
    const store = await setup()
    await store.dispatch(createNotes())
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect([reads('/docs/tree'), reads(`/${NOTES}`)]).toEqual([1, 1])
  })
})
