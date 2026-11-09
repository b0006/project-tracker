import { describe, expect, it } from 'vitest'
import { linkDeadline, ONE_TIME_LINK_TTL_MS } from './linkExpiry'

const NOW = Date.parse('2026-11-09T12:00:00Z')

describe('linkDeadline', () => {
  it("uses the server's expiry when the clocks agree", () => {
    expect(linkDeadline('2026-11-09T12:29:30Z', NOW)).toBe(Date.parse('2026-11-09T12:29:30Z'))
  })

  it('falls back to the TTL from now when the browser clock is ahead (the link would look expired)', () => {
    expect(linkDeadline('2026-11-09T11:00:00Z', NOW)).toBe(NOW + ONE_TIME_LINK_TTL_MS)
  })

  it('caps at the TTL when the browser clock is behind (the link would look alive too long)', () => {
    expect(linkDeadline('2026-11-09T14:00:00Z', NOW)).toBe(NOW + ONE_TIME_LINK_TTL_MS)
  })

  it('falls back to the TTL for an unparsable expiry', () => {
    expect(linkDeadline('soon', NOW)).toBe(NOW + ONE_TIME_LINK_TTL_MS)
  })
})
