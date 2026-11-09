import { describe, expect, it } from 'vitest'
import { linkDeadline, ONE_TIME_LINK_SLACK_MS, ONE_TIME_LINK_TTL_MS } from './linkExpiry'

const NOW = Date.parse('2026-11-09T12:00:00Z')
const FLOOR = NOW + ONE_TIME_LINK_TTL_MS - ONE_TIME_LINK_SLACK_MS

describe('linkDeadline', () => {
  it("uses the server's expiry when the clocks agree (only the round trip is shaved off)", () => {
    expect(linkDeadline('2026-11-09T12:29:50Z', NOW)).toBe(Date.parse('2026-11-09T12:29:50Z'))
  })

  it('never gives a fresh link less than the TTL minus the slack when the browser runs 25 minutes fast', () => {
    // R2-WR-02: the server's 12:30 expiry read on a browser 25 minutes ahead is "5 minutes left".
    const deadline = linkDeadline('2026-11-09T12:05:00Z', NOW)
    expect(deadline).toBe(FLOOR)
    expect(deadline - NOW).toBeGreaterThanOrEqual(ONE_TIME_LINK_TTL_MS - ONE_TIME_LINK_SLACK_MS)
  })

  it('falls back to the TTL minus the slack when the browser clock is ahead by more than the TTL', () => {
    expect(linkDeadline('2026-11-09T11:00:00Z', NOW)).toBe(FLOOR)
  })

  it('caps below the TTL when the browser clock is behind (the link would look alive too long)', () => {
    expect(linkDeadline('2026-11-09T12:35:00Z', NOW)).toBe(FLOOR)
    expect(linkDeadline('2026-11-09T14:00:00Z', NOW)).toBe(FLOOR)
  })

  it('falls back to the TTL minus the slack for an unparsable expiry', () => {
    expect(linkDeadline('soon', NOW)).toBe(FLOOR)
  })
})
