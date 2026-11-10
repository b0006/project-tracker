import { describe, expect, it } from 'vitest'
import { clipCodePoints, codePointCount, codePointLength } from './codePoints'

describe('code point lengths, as the server counts them (Phase 7 R1 IN-05)', () => {
  it('an emoji is one character, as in Python', () => {
    expect('🙂'.length).toBe(2)
    expect(codePointLength('🙂')).toBe(1)
    expect(codePointLength('Привет 🙂')).toBe(8)
    expect(codePointLength('')).toBe(0)
  })

  it('clips by code points, never inside a surrogate pair', () => {
    expect(clipCodePoints('🙂🙂🙂', 2)).toBe('🙂🙂')
    expect(clipCodePoints('abc', 5)).toBe('abc')
  })

  it('the AntD count config counts and cuts by code points', () => {
    const count = codePointCount(3)
    expect(count.max).toBe(3)
    expect(count.strategy('🙂🙂')).toBe(2)
    expect(count.exceedFormatter('🙂🙂🙂🙂', { max: 3 })).toBe('🙂🙂🙂')
  })
})
