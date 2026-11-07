import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Cmd/Ctrl+K toggles Quick open (UI-SPEC U3): it opens the palette, and pressing it again while
 * the palette is open closes it. The browser default (address-bar search) is suppressed.
 *
 * The palette's input takes focus as soon as it mounts, so the modal can't see what had focus
 * before. The hook remembers it when the palette opens, and `restoreFocus` (the modal's
 * afterClose) puts focus back on the Search button, or wherever the user pressed Cmd+K.
 */
export const useQuickOpenShortcut = () => {
  const [open, setOpenState] = useState(false)
  const openRef = useRef(false)
  const returnFocusRef = useRef<HTMLElement | null>(null)

  const setOpen = useCallback((next: boolean) => {
    if (next && !openRef.current) {
      const active = document.activeElement
      returnFocusRef.current = active instanceof HTMLElement && active !== document.body ? active : null
    }
    openRef.current = next
    setOpenState(next)
  }, [])

  const restoreFocus = useCallback(() => {
    const el = returnFocusRef.current
    returnFocusRef.current = null
    if (el?.isConnected) el.focus({ preventScroll: true })
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen(!openRef.current)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setOpen])

  return { open, setOpen, restoreFocus }
}
