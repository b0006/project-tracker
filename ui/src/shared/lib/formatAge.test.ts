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
    expect(formatAge(seconds, 'en')).toBe(text)
  })

  it('rounds a fractional age down, so a unit boundary is never shown early', () => {
    expect(formatAge(59.9, 'en')).toBe('59 s ago')
    expect(formatAge(119.9, 'en')).toBe('1 min ago')
  })

  it('shows a negative age (clock skew) as just now, never throwing', () => {
    expect(formatAge(-5, 'en')).toBe('0 s ago')
  })

  it('reads Russian under `ru`, with numeral agreement on the day count', () => {
    expect(formatAge(4, 'ru')).toBe('4 с назад')
    expect(formatAge(180, 'ru')).toBe('3 мин назад')
    expect(formatAge(7200, 'ru')).toBe('2 ч назад')
    expect(formatAge(86400, 'ru')).toBe('1 день назад')
    expect(formatAge(3 * 86400, 'ru')).toBe('3 дня назад')
    expect(formatAge(5 * 86400, 'ru')).toBe('5 дней назад')
    expect(formatAge(Number.NaN, 'ru')).toBe('давно')
  })

  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])(
    'returns a safe value for %s',
    (value) => {
      expect(() => formatAge(value)).not.toThrow()
      expect(formatAge(value)).toBe('a while ago')
    },
  )
})
