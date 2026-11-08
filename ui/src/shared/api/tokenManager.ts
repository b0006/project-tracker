/**
 * Access-token store: memory-only. Refresh token lives in an HTTP-only cookie (set by the API).
 *
 * Memory-only is the XSS-resistant pattern: even if attacker JS runs in the page,
 * it can't pull the refresh token, and the access token is wiped on hard reload.
 *
 * Forked from Skuware ui/src/shared/api/tokenManager.ts.
 */

interface JwtPayload {
  exp: number
  iat: number
  sub: string
  username: string
  name: string
  // Only on a token issued by spending a sign-in link (Phase 5.1, D-10).
  amr?: unknown
  auth_time?: unknown
}

/** The server's fresh-link window (D-10): 15 minutes from the link sign-in. */
export const LINK_WINDOW_MS = 15 * 60 * 1000

/** An open fresh-link window and the moment it closes. */
export interface LinkSession {
  until: Date
}

/** Why a session ended, as the Login page explains it (UI-SPEC §6). */
export type LogoutReason = 'session_revoked' | 'account_deactivated' | 'expired'

/** A refresh either yields a token or says why it could not. */
export interface RefreshResult {
  token: string | null
  reason: LogoutReason
}

let accessToken: string | null = null
let tokenExpiresAt: number | null = null
// Client clock minus server clock, measured when the token is set (a token is set straight after
// the server minted it, so its `iat` is the server's "now"). The link window is server time, and a
// device whose clock is off would otherwise open or close it at the wrong moment.
let clockOffsetMs = 0
// The in-flight refresh, shared so concurrent 401s refresh once.
let refreshPromise: Promise<RefreshResult> | null = null
// Session epoch: bumped whenever the token is cleared (logout, a dead session). A refresh that
// started in an older epoch must not re-arm the token when it lands late (WR-33).
let epoch = 0
// Notified whenever the access token is set or cleared (useLinkSession re-reads the window).
const listeners = new Set<() => void>()

function notify(): void {
  for (const listener of listeners) listener()
}

export function subscribeAccessToken(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function setAccessToken(token: string | null): void {
  accessToken = token
  if (token) {
    try {
      const payload = decodeJwtPayload(token)
      tokenExpiresAt = payload.exp * 1000
      clockOffsetMs = typeof payload.iat === 'number' ? Date.now() - payload.iat * 1000 : 0
    } catch {
      tokenExpiresAt = null
      clockOffsetMs = 0
    }
  } else {
    tokenExpiresAt = null
    clockOffsetMs = 0
  }
  notify()
}

export function getAccessToken(): string | null {
  return accessToken
}

export function clearAccessToken(): void {
  accessToken = null
  tokenExpiresAt = null
  clockOffsetMs = 0
  refreshPromise = null
  epoch++
  notify()
}

export function getEpoch(): number {
  return epoch
}

export function isTokenExpiringSoon(bufferMs = 60_000): boolean {
  if (!tokenExpiresAt) return true
  return Date.now() + bufferMs >= tokenExpiresAt
}

export function setRefreshPromise(p: Promise<RefreshResult> | null): void {
  refreshPromise = p
}

export function getRefreshPromise(): Promise<RefreshResult> | null {
  return refreshPromise
}

/**
 * The fresh-link window of the current access token, or null (D-10, U10). The payload is decoded
 * without verification, for display only: the server decides whether the current password may
 * be skipped. Nothing read here is stored. Refreshed tokens carry no `amr`, so a reload ends the
 * window in the UI exactly as it does on the server. `until` is on the client's clock: the
 * server's `auth_time` shifted by the offset measured when the token was set.
 */
export function getLinkSession(now = Date.now()): LinkSession | null {
  if (!accessToken) return null
  try {
    const payload = decodeJwtPayload(accessToken)
    if (payload.amr !== 'link' || typeof payload.auth_time !== 'number') return null
    const until = payload.auth_time * 1000 + LINK_WINDOW_MS + clockOffsetMs
    return until > now ? { until: new Date(until) } : null
  } catch {
    return null
  }
}

function decodeJwtPayload(token: string): JwtPayload {
  const parts = token.split('.')
  if (parts.length !== 3) throw new Error('Invalid JWT format')
  const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(base64))
}
