import { describe, expect, it } from 'vitest'
import { githubProfileUrl, isValidGithubHandle, normalizeGithubHandle } from './githubHandle'

describe('githubHandle', () => {
  it('trims and strips one leading @', () => {
    expect(normalizeGithubHandle(' @Ivan-Dev ')).toBe('Ivan-Dev')
    expect(normalizeGithubHandle('ivan')).toBe('ivan')
    expect(normalizeGithubHandle('   ')).toBe('')
    expect(normalizeGithubHandle(undefined)).toBe('')
  })

  it("follows GitHub's username rule", () => {
    for (const ok of ['a', 'Ivan-Dev', 'a1-b2-c3', 'a'.repeat(39)]) expect(isValidGithubHandle(ok)).toBe(true)
    for (const bad of ['', '-a', 'a-', 'a--b', 'a_b', 'a.b', 'a b', 'a'.repeat(40), '@@a']) {
      expect(isValidGithubHandle(bad)).toBe(false)
    }
  })

  it('builds a profile link only for a valid login', () => {
    expect(githubProfileUrl('boris-gh')).toBe('https://github.com/boris-gh')
    expect(githubProfileUrl('evil/../x')).toBeNull()
    expect(githubProfileUrl(null)).toBeNull()
  })
})
