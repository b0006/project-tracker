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

/** The element with this exact id inside `scope`, compared as a string (no selector is built). */
const findById = (anchor: string, scope: ParentNode): HTMLElement | null => {
  for (const el of scope.querySelectorAll<HTMLElement>('[id]')) if (el.id === anchor) return el
  return null
}

/**
 * Jump to a heading of the page body at once (no animation, UI-SPEC Contract 14) and move focus
 * to it. Only an element that already exists is touched; nothing is built from the id (T-05-27).
 * The search stays inside the page view (`within`, by default DocView's `[data-doc-body]`), so a
 * heading slugged like an app id (`root`) still finds the heading, never the app's element (IN-07).
 * Returns whether the heading was found.
 */
export const jumpToHeading = (anchor: string, within?: ParentNode): boolean => {
  const scope = within ?? document.querySelector('[data-doc-body]') ?? document
  const target = findById(anchor, scope)
  if (!target) return false
  target.scrollIntoView()
  target.focus({ preventScroll: true })
  return true
}
