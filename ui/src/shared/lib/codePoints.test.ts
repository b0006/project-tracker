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

describe('the cut keeps whole graphemes (R2 IN-03)', () => {
  const family = '👨\u200d👩\u200d👧' // 5 code points, one grapheme
  const flag = '🇷🇺' // 2 code points, one grapheme

  it.each([
    ['a ZWJ family across the limit', `ab${family}`, 4, 'ab'],
    ['a flag across the limit', `abc${flag}`, 4, 'abc'],
    ['a skin tone across the limit', 'ab👍🏽', 3, 'ab'],
    ['a whole family inside the limit', `a${family}b`, 6, `a${family}`],
  ])('%s', (_what, text, max, out) => {
    expect(clipCodePoints(text, max)).toBe(out)
    expect(codePointLength(clipCodePoints(text, max))).toBeLessThanOrEqual(max)
  })
})
