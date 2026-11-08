import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  clearAccessToken,
  getLinkSession,
  LINK_WINDOW_MS,
  setAccessToken,
  subscribeAccessToken,
} from './tokenManager'

// An unsigned test JWT with a base64url payload (no padding, `-`/`_` instead of `+`/`/`).
const b64url = (o: object) =>
  btoa(JSON.stringify(o)).replace(/=+$/, '').replace(/\+/g, '-').replace(/\//g, '_')
const jwt = (payload: object) => `${b64url({ alg: 'none' })}.${b64url(payload)}.sig`

const NOW = Date.UTC(2026, 10, 13, 13, 20, 0)
const nowSec = Math.floor(NOW / 1000)
const base = { sub: '3', username: 'andrey', exp: nowSec + 3600, iat: nowSec }

describe('getLinkSession', () => {
  // By default the token is set at NOW on a client whose clock agrees with the server's: iat is
  // NOW, so the measured offset is zero.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(NOW)
  })
  afterEach(() => {
    clearAccessToken()
    vi.useRealTimers()
  })

  it('is null without a token', () => {
    expect(getLinkSession(NOW)).toBeNull()
  })

  it('is null for a token without amr (a password sign-in or a refresh)', () => {
    setAccessToken(jwt(base))
    expect(getLinkSession(NOW)).toBeNull()
  })

  it('is null for a token with another amr', () => {
    setAccessToken(jwt({ ...base, amr: 'pwd', auth_time: nowSec - 60 }))
    expect(getLinkSession(NOW)).toBeNull()
  })

  it('is null when auth_time is not a number', () => {
    setAccessToken(jwt({ ...base, amr: 'link', auth_time: '2026-11-13T13:19:00Z' }))
    expect(getLinkSession(NOW)).toBeNull()
  })

  it('is null once the 15-minute window has passed', () => {
    setAccessToken(jwt({ ...base, amr: 'link', auth_time: nowSec - 15 * 60 }))
    expect(getLinkSession(NOW)).toBeNull()
  })

  it('returns the end of an open window: auth_time plus 15 minutes', () => {
    setAccessToken(jwt({ ...base, amr: 'link', auth_time: nowSec - 60 }))
    expect(getLinkSession(NOW)).toEqual({ until: new Date((nowSec - 60) * 1000 + LINK_WINDOW_MS) })
  })

  it('decodes a base64url payload with - and _ in it', () => {
    // "~~~" is "fn5+" in base64, so the base64url payload holds a `-`.
    const token = jwt({ ...base, name: '~~~>>>???', amr: 'link', auth_time: nowSec })
    expect(token.split('.')[1]).toMatch(/[-_]/)
    setAccessToken(token)
    expect(getLinkSession(NOW)?.until.getTime()).toBe(nowSec * 1000 + LINK_WINDOW_MS)
  })

  it('a client clock 20 minutes ahead still sees the window open straight after a link sign-in', () => {
    const ahead = NOW + 20 * 60 * 1000
    vi.setSystemTime(ahead)
    // Minted now on the server: iat = auth_time = server now.
    setAccessToken(jwt({ ...base, iat: nowSec, amr: 'link', auth_time: nowSec }))
    expect(getLinkSession(ahead + 60_000)).toEqual({
      until: new Date(nowSec * 1000 + LINK_WINDOW_MS + 20 * 60 * 1000),
    })
    // And it closes 15 minutes later on the client's own clock.
    expect(getLinkSession(ahead + LINK_WINDOW_MS)).toBeNull()
  })

  it('a client clock 10 minutes behind closes the window when the server does', () => {
    const behind = NOW - 10 * 60 * 1000
    vi.setSystemTime(behind)
    setAccessToken(jwt({ ...base, iat: nowSec, amr: 'link', auth_time: nowSec }))
    expect(getLinkSession(behind + LINK_WINDOW_MS - 1000)).not.toBeNull()
    expect(getLinkSession(behind + LINK_WINDOW_MS)).toBeNull()
  })

  it('a token without iat uses no offset', () => {
    vi.setSystemTime(NOW + 20 * 60 * 1000)
    const noIat: Record<string, unknown> = { ...base, amr: 'link', auth_time: nowSec }
    delete noIat.iat
    setAccessToken(jwt(noIat))
    expect(getLinkSession(NOW)?.until.getTime()).toBe(nowSec * 1000 + LINK_WINDOW_MS)
  })

  it('is null for a malformed token', () => {
    setAccessToken('not-a-jwt')
    expect(getLinkSession(NOW)).toBeNull()
  })
})

describe('subscribeAccessToken', () => {
  afterEach(() => clearAccessToken())

  it('notifies on set and clear until unsubscribed', () => {
    const listener = vi.fn()
    const unsubscribe = subscribeAccessToken(listener)
    setAccessToken(jwt(base))
    clearAccessToken()
    expect(listener).toHaveBeenCalledTimes(2)
    unsubscribe()
    setAccessToken(jwt(base))
    expect(listener).toHaveBeenCalledTimes(2)
  })
})
