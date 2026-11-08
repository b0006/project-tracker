import { describe, expect, it } from 'vitest'
import { formatAge } from './formatAge'

describe('formatAge', () => {
  it.each([
    [0, '0 s ago'],
    [4, '4 s ago'],
    [59, '59 s ago'],
    [60, '1 min ago'],
    [180, '3 min ago'],
    [3599, '59 min ago'],
    [3600, '1 h ago'],
    [7200, '2 h ago'],
    [86399, '23 h ago'],
    [86400, '1 day ago'],
    [3 * 86400, '3 days ago'],
  ])('%s s → %s', (seconds, text) => {
    expect(formatAge(seconds)).toBe(text)
  })

  it('rounds a fractional age down, so a unit boundary is never shown early', () => {
    expect(formatAge(59.9)).toBe('59 s ago')
    expect(formatAge(119.9)).toBe('1 min ago')
  })

  it('shows a negative age (clock skew) as just now, never throwing', () => {
    expect(formatAge(-5)).toBe('0 s ago')
  })

  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])(
    'returns a safe value for %s',
    (value) => {
      expect(() => formatAge(value)).not.toThrow()
      expect(formatAge(value)).toBe('a while ago')
    },
  )
})
