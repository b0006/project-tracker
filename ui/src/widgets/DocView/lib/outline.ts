import type { DocSectionRef } from '@/entities/Doc'

/** True when the page has an outline (any h2 or h3, UI-SPEC Contract 6). */
export const hasOutline = (sections: DocSectionRef[] | undefined) =>
  (sections ?? []).some((s) => s.level === 2 || s.level === 3)

/**
 * Put `#anchor` (percent-encoded) in the address bar with replaceState: no history entry and no
 * router navigation. The router never sees replaceState, so a `hashchange` event tells DocView,
 * which keeps its missing-section notice in step with the address bar (WR-07).
 */
export const replaceHash = (anchor: string) => {
  window.history.replaceState(window.history.state, '', `#${encodeURIComponent(anchor)}`)
  window.dispatchEvent(new Event('hashchange'))
}

/**
 * Jump to a heading of the page body at once (no animation, UI-SPEC Contract 14) and move focus
 * to it. Only an element that already exists is touched; nothing is built from the id (T-05-27).
 * Returns whether the heading was found.
 */
export const jumpToHeading = (anchor: string, within: ParentNode = document): boolean => {
  const target = document.getElementById(anchor)
  if (!target || (within !== document && !(within as Node).contains(target))) return false
  target.scrollIntoView()
  target.focus({ preventScroll: true })
  return true
}
