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
  getEpoch,
  getRefreshPromise,
  isTokenExpiringSoon,
  setAccessToken,
  setRefreshPromise,
  type LogoutReason,
  type RefreshResult,
} from './tokenManager'

// The refresh endpoint answers a dead session with the same `{detail, code}` body as any other
// 401. Only the two codes the Login page explains are kept; everything else is a plain expiry.
const reasonFrom = async (r: Response): Promise<LogoutReason> => {
  try {
    const body = (await r.json()) as { code?: unknown }
    if (body.code === 'session_revoked' || body.code === 'account_deactivated') return body.code
  } catch {
    // not JSON: fall through
  }
  return 'expired'
}

// Single-flight: concurrent callers (the base query, AuthGuard's boot) share one request.
export async function refreshAccessToken(): Promise<RefreshResult> {
  const existing = getRefreshPromise()
  if (existing) return existing

  // WR-33: a logout (clearAccessToken) bumps the epoch. A refresh that was already on the wire
  // then lands in a newer epoch and must not bring the session back.
  const started = getEpoch()
  let settled = false
  const p = (async (): Promise<RefreshResult> => {
    try {
      const r = await fetch(api('/auth/refresh'), {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      })
      if (!r.ok) {
        if (getEpoch() === started) clearAccessToken()
        return { token: null, reason: await reasonFrom(r) }
      }
      const data = await r.json()
      if (getEpoch() !== started) return { token: null, reason: 'expired' }
      if (data.access_token) {
        setAccessToken(data.access_token)
        return { token: data.access_token as string, reason: 'expired' }
      }
      return { token: null, reason: 'expired' }
    } catch {
      if (getEpoch() === started) clearAccessToken()
      return { token: null, reason: 'expired' }
    } finally {
      settled = true
      // Only clear the slot if it is still ours: after a logout it may hold a newer refresh.
      if (getEpoch() === started) setRefreshPromise(null)
    }
  })()

  if (!settled) setRefreshPromise(p)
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

// The calls that run without a session. Besides login, refresh and logout these are the public
// sign-in, registration and confirmation calls (Phase 5.1): a signed-in tab must never refresh
// before them, since they never need a token (RESEARCH Pitfall 10). `/auth/verify-email/resend`
// is not here: it is a signed-in call.
const SESSIONLESS_AUTH_URLS = new Set([
  '/auth/login',
  '/auth/refresh',
  '/auth/logout',
  '/auth/options',
  '/auth/email-link',
  '/auth/email-link/consume',
  '/auth/email-link/code',
  '/auth/register',
  '/auth/verify-email',
])

const baseQueryWithReauth: BaseQueryFn<
  string | FetchArgs,
  unknown,
  FetchBaseQueryError
> = async (args, apiCtx, extra) => {
  const url = typeof args === 'string' ? args : args.url
  // Exempt from the 401 → refresh → logout path below (UI-SPEC D24).
  const isAuthEndpoint = url.includes('/auth/')
  // Only these run without a session, so only these skip the proactive refresh. Everything else
  // under /auth/ (me, change-password, api-tokens) needs a live access token: an expired one
  // would 401, and the D24 exemption means nothing would refresh it (WR-UI-06).
  const isSessionlessAuth = SESSIONLESS_AUTH_URLS.has(url)

  if (!isSessionlessAuth && getAccessToken() && isTokenExpiringSoon()) {
    await refreshAccessToken()
  }

  let result = await baseQuery(args, apiCtx, extra)

  // A 403 never logs anyone out. `password_change_required` (D-14) flips the flag, and the
  // AuthGuard re-routes to /change-password. A `forbidden` re-reads /auth/me, so a user who was
  // demoted mid-session gets the right nav. The action types are plain strings: shared cannot
  // import the entities slice that handles them.
  if (result.error && result.error.status === 403) {
    const code = (result.error.data as { code?: unknown } | undefined)?.code
    if (code === 'password_change_required') {
      apiCtx.dispatch({ type: 'auth/passwordChangeRequired' })
    } else if (code === 'forbidden') {
      apiCtx.dispatch(rtkApi.util.invalidateTags(['auth']))
    }
  }

  // `/auth/*` is exempt from the refresh-and-logout path: a 400 or 401 from login, refresh or
  // change-password is an answer about that request, not a dead session (UI-SPEC D24).
  if (result.error && result.error.status === 401 && !isAuthEndpoint) {
    const { token, reason } = await refreshAccessToken()
    if (token) {
      result = await baseQuery(args, apiCtx, extra)
    } else {
      // The slice keeps `reason` for the Login banner. It never travels in the URL (D17).
      apiCtx.dispatch({ type: 'auth/sessionExpired', payload: { reason } })
      apiCtx.dispatch(rtkApi.util.resetApiState())
    }
  }

  return result
}

export const rtkApi = createApi({
  reducerPath: 'api',
  baseQuery: baseQueryWithReauth,
  // 'auth', 'users' and 'cycles' are the generated client's tags (codegen adds them too);
  // declared here so the base query can invalidate 'auth' and hand-written endpoints can
  // invalidate 'cycles'. 'github' is the generated GitHub tag; the five after it are the
  // per-surface GitHub tags that `entities/GitHub` provides through enhanceEndpoints. 'docs' is
  // the generated docs tag; 'Doc' (one page, id = its path), 'DocTree', 'DocHistory' and
  // 'DocComments' are the per-surface tags `entities/Doc` provides. 'roadmap' is the generated
  // roadmap tag; 'Roadmap' (the overview), 'Phase' (one phase, id = its number) and 'PhaseList'
  // (the phase lists) are the per-surface tags `entities/Phase` provides. 'tz' is the generated
  // ТЗ tag (nothing provides it); 'TzOverview' (the coverage overview) and 'TzItems' (the item
  // lists and single items) are the per-surface tags `entities/TzItem` provides. 'Wip' (the WIP
  // snapshot behind the board counters) and 'TeamSettings' (the runtime WIP limits, overrides and
  // their history behind the Team page control) are provided by `entities/Wip`. 'daily' is the
  // generated daily tag; 'Daily' (today's form, a day's posts and a history) is the per-surface
  // tag `entities/Daily` provides. 'meetings' is the generated meetings tag (nothing provides it
  // once `entities/Meeting` overrides every meeting endpoint); 'Meetings' (the lists), 'Meeting'
  // (one series, id = its id), 'Occurrence' (one occurrence, id = `<meeting_id>:<YYYY-MM-DD>`),
  // 'MeetingPrefs' (the reminder switches) and 'CalendarFeed' (the feed status) are the
  // per-surface tags `entities/Meeting` provides. 'TicketDeps' (Phase 9) is the dependency tree
  // and the phase graph: every ticket write and every link change invalidates it.
  tagTypes: [
    'User',
    'Ticket',
    'TicketList',
    'Comment',
    'Notification',
    'Attachment',
    'Dashboard',
    'ApiToken',
    'auth',
    'users',
    'cycles',
    'reports',
    'team',
    'github',
    'TicketDevelopment',
    'GitHubStatus',
    'GitHubJobs',
    'GitHubDeliveries',
    'GitHubUnmapped',
    'docs',
    'Doc',
    'DocTree',
    'DocHistory',
    'DocComments',
    'roadmap',
    'Roadmap',
    'Phase',
    'PhaseList',
    'tz',
    'TzOverview',
    'TzItems',
    'Wip',
    'TeamSettings',
    'daily',
    'Daily',
    'meetings',
    'Meetings',
    'Meeting',
    'Occurrence',
    'MeetingPrefs',
    'CalendarFeed',
    'TicketDeps',
  ],
  endpoints: () => ({}),
})
