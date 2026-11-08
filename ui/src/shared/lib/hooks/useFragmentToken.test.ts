import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { captureFragmentToken, useFragmentToken } from './useFragmentToken'

const openAt = (url: string) => window.history.replaceState(null, '', url)

// A same-document fragment navigation, as the browser does when a link is opened in this tab.
const navigateFragment = (url: string) => {
  window.history.pushState(null, '', url)
  window.dispatchEvent(new HashChangeEvent('hashchange'))
}

describe('useFragmentToken', () => {
  afterEach(() => {
    localStorage.clear()
    sessionStorage.clear()
    openAt('/')
  })

  it('captureFragmentToken strips the fragment synchronously and the hook gets the token once', () => {
    openAt('/signin/link#cap123')
    captureFragmentToken()
    // Before React renders anything, the URL no longer holds the token.
    expect(window.location.href).not.toContain('cap123')
    expect(window.location.pathname).toBe('/signin/link')

    const first = renderHook(() => useFragmentToken())
    expect(first.result.current).toBe('cap123')
    first.unmount()

    // The slot is emptied on commit: a later mount (a reload, a remount) does not get it again.
    const second = renderHook(() => useFragmentToken())
    expect(second.result.current).toBeNull()

    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('cap123')
  })

  it('captureFragmentToken works on /verify-email too', () => {
    openAt('/verify-email#v-cap')
    captureFragmentToken()
    expect(window.location.hash).toBe('')
    expect(renderHook(() => useFragmentToken()).result.current).toBe('v-cap')
  })

  it('captureFragmentToken treats a trailing slash on the link paths the same', () => {
    openAt('/signin/link/#slash-tok')
    captureFragmentToken()
    expect(window.location.href).not.toContain('slash-tok')
    expect(renderHook(() => useFragmentToken()).result.current).toBe('slash-tok')
    openAt('/verify-email/#v-slash')
    captureFragmentToken()
    expect(window.location.hash).toBe('')
    expect(renderHook(() => useFragmentToken()).result.current).toBe('v-slash')
  })

  it('captureFragmentToken leaves other pages alone', () => {
    openAt('/settings#password')
    captureFragmentToken()
    expect(window.location.hash).toBe('#password')
    openAt('/login#x')
    captureFragmentToken()
    expect(window.location.hash).toBe('#x')
  })

  it('without capture the hook reads the fragment and clears it before paint', () => {
    openAt('/signin/link#direct')
    const { result } = renderHook(() => useFragmentToken())
    expect(result.current).toBe('direct')
    expect(window.location.hash).toBe('')
  })

  it('a link opened again in the same tab yields its new token and leaves no fragment in history', () => {
    openAt('/signin/link')
    const { result } = renderHook(() => useFragmentToken())
    expect(result.current).toBeNull()

    act(() => navigateFragment('/signin/link#fresh1'))
    expect(result.current).toBe('fresh1')
    expect(window.location.href).not.toContain('fresh1')

    act(() => navigateFragment('/signin/link#fresh2'))
    expect(result.current).toBe('fresh2')
    expect(window.location.hash).toBe('')
  })

  it('a hashchange to an empty fragment keeps the current token', () => {
    openAt('/signin/link#keep')
    const { result } = renderHook(() => useFragmentToken())
    act(() => navigateFragment('/signin/link#'))
    expect(result.current).toBe('keep')
  })

  it('stops listening after unmount', () => {
    openAt('/signin/link')
    const { unmount } = renderHook(() => useFragmentToken())
    unmount()
    navigateFragment('/signin/link#later')
    // Nobody is there to clear it; the next mount (or capture) will.
    expect(window.location.hash).toBe('#later')
  })
})
