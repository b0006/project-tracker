import { describe, expect, it } from 'vitest'
import { safeGithubUrl } from './safeGithubUrl'

describe('safeGithubUrl', () => {
  it('keeps an https URL on github.com', () => {
    expect(safeGithubUrl('https://github.com/a/b/pull/1')).toBe('https://github.com/a/b/pull/1')
  })

  it.each([
    ['http, not https', 'http://github.com/a/b/pull/1'],
    ['a look-alike host', 'https://github.com.evil.test/a/b/pull/1'],
    ['a subdomain', 'https://gist.github.com/a/1'],
    ['another host', 'https://evil.test/github.com/a'],
    ['credentials before the host', 'https://github.com@evil.test/a'],
    ['a user on github.com', 'https://user:pw@github.com/a'],
    ['a port', 'https://github.com:8443/a'],
    ['javascript:', 'javascript:alert(1)'],
    ['protocol-relative', '//github.com/x'],
    ['a relative path', '/tickets/UL-1'],
    ['an empty string', ''],
  ])('refuses %s', (_label, url) => {
    expect(safeGithubUrl(url)).toBeNull()
  })

  it('refuses null and undefined', () => {
    expect(safeGithubUrl(null)).toBeNull()
    expect(safeGithubUrl(undefined)).toBeNull()
  })
})
