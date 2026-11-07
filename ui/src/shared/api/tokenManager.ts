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
// The in-flight refresh, shared so concurrent 401s refresh once.
let refreshPromise: Promise<RefreshResult> | null = null
// Session epoch: bumped whenever the token is cleared (logout, a dead session). A refresh that
// started in an older epoch must not re-arm the token when it lands late (WR-33).
let epoch = 0

export function setAccessToken(token: string | null): void {
  accessToken = token
  if (token) {
    try {
      const payload = decodeJwtPayload(token)
      tokenExpiresAt = payload.exp * 1000
    } catch {
      tokenExpiresAt = null
    }
  } else {
    tokenExpiresAt = null
  }
}

export function getAccessToken(): string | null {
  return accessToken
}

export function clearAccessToken(): void {
  accessToken = null
  tokenExpiresAt = null
  refreshPromise = null
  epoch++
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

function decodeJwtPayload(token: string): JwtPayload {
  const parts = token.split('.')
  if (parts.length !== 3) throw new Error('Invalid JWT format')
  const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(base64))
}
