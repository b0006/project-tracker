import { configureStore, type Middleware, type UnknownAction } from '@reduxjs/toolkit'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { refreshAccessToken, rtkApi } from './rtkApi'
import { trackerApi } from './generated/trackerApi'
import { clearAccessToken, getAccessToken, getRefreshPromise, setAccessToken } from './tokenManager'

// A probe endpoint on a non-auth path, so the 401 → refresh path applies to it.
const probeApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    probe: build.query<unknown, void>({ query: () => '/tickets' }),
  }),
})

// Any path through the real base query, for the public /auth/* calls the generated client does
// not have yet (`/auth/register` arrives with 05.1-16).
const rawApi = rtkApi.injectEndpoints({
  endpoints: (build) => ({
    raw: build.mutation<unknown, { url: string; method: string }>({
      query: ({ url, method }) => ({ url, method, body: method === 'GET' ? undefined : {} }),
    }),
  }),
})

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

// A JWT whose exp is far away, so the base query does not pre-refresh before the request.
const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const setup = () => {
  const actions: UnknownAction[] = []
  const recorder: Middleware = () => (next) => (action) => {
    actions.push(action as UnknownAction)
    return next(action)
  }
  const store = configureStore({
    reducer: { [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware, recorder),
  })
  const types = () => actions.map((a) => a.type)
  return { store, actions, types }
}

const urlOf = (call: unknown[]) => {
  const input = call[0]
  return input instanceof Request ? input.url : String(input)
}

describe('baseQueryWithReauth', () => {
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

  it('a 403 password_change_required dispatches auth/passwordChangeRequired', async () => {
    fetchMock.mockResolvedValue(
      json(403, { detail: 'Set your own password first.', code: 'password_change_required' }),
    )
    const { store, types } = setup()
    await store.dispatch(probeApi.endpoints.probe.initiate())
    expect(types()).toContain('auth/passwordChangeRequired')
    expect(types()).not.toContain('auth/sessionExpired')
  })

  it('a 403 forbidden re-reads /auth/me by invalidating the auth tag', async () => {
    fetchMock.mockResolvedValue(json(403, { detail: 'Only a lead can do that.', code: 'forbidden' }))
    const { store, actions, types } = setup()
    await store.dispatch(probeApi.endpoints.probe.initiate())
    expect(actions.some((a) => rtkApi.util.invalidateTags.match(a))).toBe(true)
    expect(types()).not.toContain('auth/passwordChangeRequired')
  })

  it.each([
    ['session_revoked', 'session_revoked'],
    ['account_deactivated', 'account_deactivated'],
    ['invalid_token', 'expired'],
  ])('a failed refresh with code %s ends the session with reason %s', async (code, reason) => {
    fetchMock.mockImplementation(async (...call: unknown[]) =>
      urlOf(call).includes('/auth/refresh')
        ? json(401, { detail: 'x', code })
        : json(401, { detail: 'x', code: 'session_revoked' }),
    )
    const { store, actions } = setup()
    await store.dispatch(probeApi.endpoints.probe.initiate())
    const ended = actions.find((a) => a.type === 'auth/sessionExpired')
    expect(ended).toMatchObject({ payload: { reason } })
  })

  it('a refresh that never answers ends the session as expired', async () => {
    fetchMock.mockImplementation(async (...call: unknown[]) => {
      if (urlOf(call).includes('/auth/refresh')) throw new TypeError('Failed to fetch')
      return json(401, { detail: 'x', code: 'invalid_token' })
    })
    const { store, actions } = setup()
    await store.dispatch(probeApi.endpoints.probe.initiate())
    expect(actions.find((a) => a.type === 'auth/sessionExpired')).toMatchObject({
      payload: { reason: 'expired' },
    })
  })

  it('a 400 from /auth/change-password neither refreshes nor ends the session', async () => {
    fetchMock.mockResolvedValue(
      json(400, { detail: 'That password is incorrect.', code: 'invalid_current_password' }),
    )
    const { store, types } = setup()
    const res = await store.dispatch(
      trackerApi.endpoints.changePassword.initiate({
        changePasswordRequest: { current_password: 'wrong', new_password: 'a-new-password' },
      }),
    )
    expect(res.error).toMatchObject({ status: 400, data: { code: 'invalid_current_password' } })
    expect(types()).not.toContain('auth/sessionExpired')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls.some((c) => urlOf(c).includes('/auth/refresh'))).toBe(false)
  })

  it('an expiring token is refreshed before change-password, which then carries the new token (WR-UI-06)', async () => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    const expiring = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 10 })}.old`
    const fresh = freshToken()
    setAccessToken(expiring)
    fetchMock.mockImplementation(async (...call: unknown[]) =>
      urlOf(call).includes('/auth/refresh')
        ? json(200, { access_token: fresh, expires_in: 3600 })
        : json(200, { access_token: freshToken(), expires_in: 3600, user: {} }),
    )
    const { store } = setup()
    await store.dispatch(
      trackerApi.endpoints.changePassword.initiate({
        changePasswordRequest: { current_password: 'old-password-1', new_password: 'a-new-password' },
      }),
    )
    const urls = fetchMock.mock.calls.map(urlOf)
    expect(urls[0]).toContain('/auth/refresh')
    expect(urls[1]).toContain('/auth/change-password')
    const sent = fetchMock.mock.calls[1][0] as Request
    expect(sent.headers.get('Authorization')).toBe(`Bearer ${fresh}`)
  })

  it('login, refresh and logout never trigger a proactive refresh', async () => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    setAccessToken(`${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 10 })}.old`)
    fetchMock.mockImplementation(async () => json(200, {}))
    const { store } = setup()
    await store.dispatch(trackerApi.endpoints.logout.initiate())
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(urlOf(fetchMock.mock.calls[0])).toContain('/auth/logout')
  })

  it.each([
    ['GET', '/auth/options'],
    ['POST', '/auth/email-link'],
    ['POST', '/auth/email-link/consume'],
    ['POST', '/auth/email-link/code'],
    ['POST', '/auth/register'],
    ['POST', '/auth/verify-email'],
  ])('a public %s %s never triggers a proactive refresh (Pitfall 10)', async (method, url) => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    setAccessToken(`${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 10 })}.old`)
    fetchMock.mockImplementation(async () => json(200, {}))
    const { store } = setup()
    await store.dispatch(rawApi.endpoints.raw.initiate({ url, method }))
    expect(fetchMock.mock.calls.map(urlOf)).toEqual([expect.stringMatching(new RegExp(`/api/v1${url}$`))])
  })

  it.each([
    ['GET', '/auth/me'],
    ['POST', '/auth/verify-email/resend'],
  ])('a session-bound %s %s still refreshes an expiring token first', async (method, url) => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    setAccessToken(`${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 10 })}.old`)
    fetchMock.mockImplementation(async (...call: unknown[]) =>
      urlOf(call).includes('/auth/refresh')
        ? json(200, { access_token: freshToken(), expires_in: 3600 })
        : json(200, {}),
    )
    const { store } = setup()
    await store.dispatch(rawApi.endpoints.raw.initiate({ url, method }))
    const urls = fetchMock.mock.calls.map(urlOf)
    expect(urls).toHaveLength(2)
    expect(urls[0]).toContain('/auth/refresh')
    expect(urls[1]).toMatch(new RegExp(`/api/v1${url}$`))
  })

  it('a refresh that lands after a logout does not re-arm the token (WR-33 epoch guard)', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementationOnce(
      () => new Promise<Response>((resolve) => (release = resolve)),
    )
    const late = refreshAccessToken()
    clearAccessToken() // the user logged out meanwhile

    // A new refresh after the logout gets its own request and keeps its slot.
    fetchMock.mockImplementationOnce(() => new Promise<Response>(() => {}))
    void refreshAccessToken()
    expect(fetchMock).toHaveBeenCalledTimes(2)

    release(json(200, { access_token: freshToken(), expires_in: 3600 }))
    await expect(late).resolves.toEqual({ token: null, reason: 'expired' })
    expect(getAccessToken()).toBeNull()
    // The late one's cleanup did not drop the newer in-flight refresh: a third caller still
    // joins it instead of sending another request.
    expect(getRefreshPromise()).not.toBeNull()
    void refreshAccessToken()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})
