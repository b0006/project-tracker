/**
 * The react-router `location.key` of the browser history entry the user is on now, which can be
 * ahead of the rendered location: `BrowserRouter` updates `window.history` at once but commits
 * the new location inside `startTransition`, and a lazy page keeps the old one on screen while
 * its chunk loads. A timer armed on one entry can check it to see that a navigation has started
 * since, before React has committed it.
 *
 * `BrowserRouter` keeps `{usr, key, idx}` in `window.history.state` (only `idx` on an entry it
 * did not create, whose key is `'default'`, as react-router reads it). Any other router (the
 * `MemoryRouter` of the tests) never writes there, so `committedKey`, the rendered location's
 * key, is the answer.
 */
export const historyEntryKey = (committedKey: string): string => {
  const state: unknown = window.history.state
  if (state === null || typeof state !== 'object' || !('idx' in state)) return committedKey
  if (typeof state.idx !== 'number') return committedKey
  const key = 'key' in state ? state.key : undefined
  return typeof key === 'string' && key !== '' ? key : 'default'
}
