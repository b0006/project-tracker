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

let accessToken: string | null = null
let tokenExpiresAt: number | null = null
let refreshPromise: Promise<string | null> | null = null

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
}

export function isTokenExpiringSoon(bufferMs = 60_000): boolean {
  if (!tokenExpiresAt) return true
  return Date.now() + bufferMs >= tokenExpiresAt
}

export function setRefreshPromise(p: Promise<string | null> | null): void {
  refreshPromise = p
}

export function getRefreshPromise(): Promise<string | null> | null {
  return refreshPromise
}

function decodeJwtPayload(token: string): JwtPayload {
  const parts = token.split('.')
  if (parts.length !== 3) throw new Error('Invalid JWT format')
  const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
  return JSON.parse(atob(base64))
}
