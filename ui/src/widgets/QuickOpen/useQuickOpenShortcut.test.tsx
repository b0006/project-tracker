import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { useQuickOpenShortcut } from './useQuickOpenShortcut'

const press = (init: KeyboardEventInit) =>
  act(() => {
    window.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init }))
  })

describe('useQuickOpenShortcut', () => {
  it('Cmd+K and Ctrl+K toggle Quick open, so pressing it again while open closes it', () => {
    const { result } = renderHook(() => useQuickOpenShortcut())
    expect(result.current.open).toBe(false)
    press({ key: 'k', metaKey: true })
    expect(result.current.open).toBe(true)
    press({ key: 'k', ctrlKey: true })
    expect(result.current.open).toBe(false)
    press({ key: 'K', ctrlKey: true, shiftKey: false })
    expect(result.current.open).toBe(true)
  })

  it('ignores a plain k and other shortcuts', () => {
    const { result } = renderHook(() => useQuickOpenShortcut())
    press({ key: 'k' })
    press({ key: 'j', metaKey: true })
    expect(result.current.open).toBe(false)
  })

  it('prevents the browser default for the shortcut', () => {
    renderHook(() => useQuickOpenShortcut())
    const e = new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, cancelable: true })
    act(() => {
      window.dispatchEvent(e)
    })
    expect(e.defaultPrevented).toBe(true)
  })
})

describe('useQuickOpenShortcut inside another modal (WR-UI-04)', () => {
  it('does nothing while focus is inside another modal or drawer, and leaves the key alone', () => {
    const { result } = renderHook(() => useQuickOpenShortcut())
    for (const markup of [
      '<div class="ant-modal-wrap"><div role="dialog"><input /></div></div>',
      '<div class="ant-drawer"><textarea></textarea></div>',
    ]) {
      const host = document.createElement('div')
      host.innerHTML = markup
      document.body.appendChild(host)
      const field = host.querySelector('input, textarea') as HTMLElement
      field.focus()
      const e = new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true, cancelable: true })
      act(() => {
        field.dispatchEvent(e)
      })
      expect(result.current.open).toBe(false)
      expect(e.defaultPrevented).toBe(false)
      host.remove()
    }
  })

  it('still closes the palette from inside the palette', () => {
    const { result } = renderHook(() => useQuickOpenShortcut())
    press({ key: 'k', metaKey: true })
    expect(result.current.open).toBe(true)
    const host = document.createElement('div')
    host.innerHTML = '<div class="ant-modal-wrap"><div role="dialog"><input /></div></div>'
    document.body.appendChild(host)
    const field = host.querySelector('input') as HTMLElement
    field.focus()
    act(() => {
      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, bubbles: true, cancelable: true }))
    })
    expect(result.current.open).toBe(false)
    host.remove()
  })
})

describe('useQuickOpenShortcut focus return', () => {
  it('restoreFocus puts focus back where it was when the palette opened', () => {
    const button = document.createElement('button')
    document.body.appendChild(button)
    button.focus()
    const { result } = renderHook(() => useQuickOpenShortcut())
    press({ key: 'k', ctrlKey: true })
    const other = document.createElement('input')
    document.body.appendChild(other)
    other.focus()
    press({ key: 'k', ctrlKey: true })
    act(() => result.current.restoreFocus())
    expect(button).toHaveFocus()
    button.remove()
    other.remove()
  })
})
