import {
  createApi,
  fetchBaseQuery,
  type BaseQueryFn,
  type FetchArgs,
  type FetchBaseQueryError,
} from '@reduxjs/toolkit/query/react'
import { api, API_BASE_URL } from './apiConfig'
import {
  clearAccessToken,
  getAccessToken,
  getRefreshPromise,
  isTokenExpiringSoon,
  setAccessToken,
  setRefreshPromise,
} from './tokenManager'

async function refreshAccessToken(): Promise<string | null> {
  const existing = getRefreshPromise()
  if (existing) return existing

  const p = (async () => {
    try {
      const r = await fetch(api('/auth/refresh'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      })
      if (!r.ok) {
        clearAccessToken()
        return null
      }
      const data = await r.json()
      if (data.access_token) {
        setAccessToken(data.access_token)
        return data.access_token as string
      }
      return null
    } catch {
      clearAccessToken()
      return null
    } finally {
      setRefreshPromise(null)
    }
  })()

  setRefreshPromise(p)
  return p
}

const baseQuery = fetchBaseQuery({
  baseUrl: `${API_BASE_URL}/api/v1`,
  credentials: 'include',
  prepareHeaders: (headers) => {
    const t = getAccessToken()
    if (t) headers.set('Authorization', `Bearer ${t}`)
    return headers
  },
})

const baseQueryWithReauth: BaseQueryFn<
  string | FetchArgs,
  unknown,
  FetchBaseQueryError
> = async (args, apiCtx, extra) => {
  const url = typeof args === 'string' ? args : args.url
  const isAuthEndpoint = url.includes('/auth/')

  if (!isAuthEndpoint && getAccessToken() && isTokenExpiringSoon()) {
    await refreshAccessToken()
  }

  let result = await baseQuery(args, apiCtx, extra)

  if (result.error && result.error.status === 401 && !isAuthEndpoint) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      result = await baseQuery(args, apiCtx, extra)
    } else {
      apiCtx.dispatch({ type: 'auth/sessionExpired' })
      apiCtx.dispatch(rtkApi.util.resetApiState())
    }
  }

  return result
}

export const rtkApi = createApi({
  reducerPath: 'api',
  baseQuery: baseQueryWithReauth,
  tagTypes: ['User', 'Ticket', 'TicketList', 'Comment', 'Notification', 'Attachment', 'Dashboard', 'ApiToken'],
  endpoints: () => ({}),
})
