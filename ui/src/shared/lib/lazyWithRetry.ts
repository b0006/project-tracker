import { lazy } from 'react'

/**
 * Chunk-load recovery for lazy pages (WR-08). A deploy replaces the hashed chunks, so a tab
 * opened before it asks for a file that no longer exists and the dynamic import rejects. Instead
 * of the app-wide error screen (React.lazy caches the rejection, so every later visit fails too),
 * the page reloads once to pick up the new build.
 *
 * Loop guard: the time of the last recovery reload is kept in sessionStorage; a second chunk
 * failure within RELOAD_WINDOW_MS is rethrown to the error boundary instead of reloading again.
 * A storage that throws (private mode, blocked storage) also means no reload, never a loop.
 */

const RELOAD_KEY = 'chunk-reload-at'
const RELOAD_WINDOW_MS = 30_000

const CHUNK_ERROR =
  /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS|Loading (CSS )?chunk .* failed/i

/** True for a failed dynamic import or preload (Chrome, Firefox, Safari and Vite wordings). */
export const isChunkLoadError = (error: unknown): boolean => {
  if (!(error instanceof Error)) return false
  return error.name === 'ChunkLoadError' || CHUNK_ERROR.test(error.message)
}

export interface RecoveryDeps {
  reload: () => void
  storage: () => Storage
  now: () => number
}

const defaultDeps: RecoveryDeps = {
  reload: () => window.location.reload(),
  storage: () => window.sessionStorage,
  now: () => Date.now(),
}

/** Reload once for a chunk error; false when a recent reload already tried (or storage fails). */
const reloadOnce = (deps: RecoveryDeps): boolean => {
  // Offline: a reload cannot fetch the new build either, so let the error boundary show it.
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return false
  try {
    const store = deps.storage()
    const last = Number(store.getItem(RELOAD_KEY) ?? 0)
    // abs(): a clock moved backwards must not disable recovery for good.
    if (last && Math.abs(deps.now() - last) < RELOAD_WINDOW_MS) return false
    store.setItem(RELOAD_KEY, String(deps.now()))
  } catch {
    return false
  }
  deps.reload()
  return true
}

/**
 * Run a dynamic import; on a chunk-load failure reload the page once (the returned promise then
 * never settles, so nothing renders an error while the page goes away). Any other failure, or a
 * repeat within the window, rejects as before.
 */
export const importWithRecovery = async <T>(
  load: () => Promise<T>,
  deps: RecoveryDeps = defaultDeps,
): Promise<T> => {
  try {
    return await load()
  } catch (error) {
    if (isChunkLoadError(error) && reloadOnce(deps)) return new Promise<T>(() => {})
    throw error
  }
}

type LazyLoad = Parameters<typeof lazy>[0]

/** `React.lazy` with chunk-load recovery (see the module comment). */
export const lazyWithRetry = <L extends LazyLoad>(load: L) =>
  lazy(() => importWithRecovery(load) as ReturnType<L>)
