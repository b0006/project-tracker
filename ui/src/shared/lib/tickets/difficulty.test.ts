import { describe, expect, it } from 'vitest'
import { difficultyOf, difficultyRank } from './difficulty'

describe('difficultyOf', () => {
  it('reads the size label among other labels', () => {
    expect(difficultyOf(['spec:login', 'size:M', 'bug'])).toBe('M')
  })

  it('ignores case and surrounding spaces', () => {
    expect(difficultyOf(['Size: s'])).toBe('S')
  })

  it('takes the first known size and skips unknown ones', () => {
    expect(difficultyOf(['size:huge', 'size:L', 'size:S'])).toBe('L')
  })

  it('is null without a size label', () => {
    expect(difficultyOf(['spec:login'])).toBeNull()
    expect(difficultyOf([])).toBeNull()
    expect(difficultyOf(undefined)).toBeNull()
  })
})

describe('difficultyRank', () => {
  it('orders XS < S < M < L < XL, then no size', () => {
    const labels = [[], ['size:XL'], ['size:M'], ['size:XS'], ['size:L'], ['size:S']]
    const sorted = [...labels].sort((a, b) => difficultyRank(a) - difficultyRank(b))
    expect(sorted.map((l) => difficultyOf(l))).toEqual(['XS', 'S', 'M', 'L', 'XL', null])
  })
})
