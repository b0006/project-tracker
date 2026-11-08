import { configureStore } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
// Both barrels register their enhanceEndpoints: the GitHub tags (TicketDevelopment, the map) and
// the users tags (createUser, patchUser).
import '@/entities/GitHub'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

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
    if (req.method !== 'GET') return json(200, {})
    gets.push(path)
    if (path.endsWith('/development')) return json(200, { ticket_key: 'UL-42', pull_requests: [], branches: [] })
    return json(200, {})
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

// The views that resolve PR authors and Reviews requested on read from the handles
// (`github_service._authors`, `review_requests_for`), plus `me`.
const WATCHED = ['/auth/me', '/me/work', '/team/status', '/tickets/UL-42/development']

const subscribe = (store: ReturnType<typeof makeStore>) => [
  store.dispatch(trackerApi.endpoints.me.initiate()),
  store.dispatch(trackerApi.endpoints.getMyWork.initiate()),
  store.dispatch(trackerApi.endpoints.teamStatus.initiate()),
  store.dispatch(trackerApi.endpoints.getTicketDevelopment.initiate({ ticketRef: 'UL-42' })),
]

const countOf = (path: string) => gets.filter((p) => p === path).length

describe('GitHub handle cache tags (ui1 WR-02, ui2 IN-04)', () => {
  it('a map refetches me, My work, the Team page and the Development cards', async () => {
    const store = makeStore()
    const subs = subscribe(store)
    await Promise.all(subs)
    expect(WATCHED.map(countOf)).toEqual([1, 1, 1, 1])

    await store.dispatch(
      trackerApi.endpoints.mapUnmappedAccount.initiate({
        accountId: 7,
        mapUnmappedRequest: { user_id: 1 } as never,
      }),
    )
    await vi.waitFor(() => expect(WATCHED.map(countOf)).toEqual([2, 2, 2, 2]))
    subs.forEach((s) => s.unsubscribe())
  })

  it('a patched handle refetches me, My work, the Team page and the Development cards', async () => {
    const store = makeStore()
    const subs = subscribe(store)
    await Promise.all(subs)

    await store.dispatch(
      trackerApi.endpoints.patchUser.initiate({
        userId: 1,
        userPatchRequest: { github_login: 'lena-dev' } as never,
      }),
    )
    await vi.waitFor(() => expect(WATCHED.map(countOf)).toEqual([2, 2, 2, 2]))
    subs.forEach((s) => s.unsubscribe())
  })

  it('a created account refetches My work, the Team page and the Development cards, not me', async () => {
    const store = makeStore()
    const subs = subscribe(store)
    await Promise.all(subs)

    await store.dispatch(
      trackerApi.endpoints.createUser.initiate({
        userCreateRequest: { username: 'ivan', name: 'Ivan', github_login: 'ivan-dev' } as never,
      }),
    )
    await vi.waitFor(() => expect(WATCHED.map(countOf)).toEqual([1, 2, 2, 2]))
    subs.forEach((s) => s.unsubscribe())
  })
})
