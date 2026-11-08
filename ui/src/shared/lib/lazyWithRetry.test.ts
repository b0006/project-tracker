import { describe, expect, it, vi } from 'vitest'
import { importWithRecovery, isChunkLoadError, type RecoveryDeps } from './lazyWithRetry'

const memoryStorage = (): Storage => {
  const data = new Map<string, string>()
  return {
    get length() {
      return data.size
    },
    clear: () => data.clear(),
    getItem: (k) => data.get(k) ?? null,
    key: (i) => [...data.keys()][i] ?? null,
    removeItem: (k) => void data.delete(k),
    setItem: (k, v) => void data.set(k, v),
  }
}

const deps = (over: Partial<RecoveryDeps> = {}): RecoveryDeps & { reload: ReturnType<typeof vi.fn> } => {
  const store = memoryStorage()
  return { reload: vi.fn(), storage: () => store, now: () => 1_000_000, ...over } as never
}

const chunkError = () =>
  new TypeError('Failed to fetch dynamically imported module: https://x/assets/DocsPage-abc.js')

/** Resolves to 'pending' when the promise has not settled after a few microtasks. */
const settled = async (p: Promise<unknown>) =>
  Promise.race([p.then(() => 'resolved', () => 'rejected'), new Promise((r) => setTimeout(() => r('pending'), 10))])

describe('isChunkLoadError', () => {
  it.each([
    chunkError(),
    new TypeError('error loading dynamically imported module'),
    new TypeError('Importing a module script failed.'),
    new Error('Unable to preload CSS for /assets/DocsPage.css'),
    Object.assign(new Error('x'), { name: 'ChunkLoadError' }),
  ])('recognises %s', (error) => {
    expect(isChunkLoadError(error)).toBe(true)
  })

  it('ignores other errors', () => {
    expect(isChunkLoadError(new Error('boom'))).toBe(false)
    expect(isChunkLoadError('Failed to fetch dynamically imported module')).toBe(false)
  })
})

describe('importWithRecovery', () => {
  it('returns the module when the import works and never reloads', async () => {
    const d = deps()
    await expect(importWithRecovery(async () => 'mod', d)).resolves.toBe('mod')
    expect(d.reload).not.toHaveBeenCalled()
  })

  it('reloads once on a chunk error and leaves the promise pending', async () => {
    const d = deps()
    const p = importWithRecovery(() => Promise.reject(chunkError()), d)
    expect(await settled(p)).toBe('pending')
    expect(d.reload).toHaveBeenCalledTimes(1)
  })

  it('does not reload again within the window: the error reaches the boundary', async () => {
    const store = memoryStorage()
    const first = deps({ storage: () => store })
    void importWithRecovery(() => Promise.reject(chunkError()), first)
    await Promise.resolve()
    const second = deps({ storage: () => store, now: () => 1_000_000 + 5_000 })
    await expect(importWithRecovery(() => Promise.reject(chunkError()), second)).rejects.toThrow(
      /dynamically imported/,
    )
    expect(second.reload).not.toHaveBeenCalled()
  })

  it('reloads again after the window (a later deploy)', async () => {
    const store = memoryStorage()
    void importWithRecovery(() => Promise.reject(chunkError()), deps({ storage: () => store }))
    await Promise.resolve()
    const later = deps({ storage: () => store, now: () => 1_000_000 + 60_000 })
    const p = importWithRecovery(() => Promise.reject(chunkError()), later)
    expect(await settled(p)).toBe('pending')
    expect(later.reload).toHaveBeenCalledTimes(1)
  })

  it('never reloads when storage throws, and rethrows', async () => {
    const d = deps({
      storage: () => {
        throw new DOMException('denied', 'SecurityError')
      },
    })
    await expect(importWithRecovery(() => Promise.reject(chunkError()), d)).rejects.toThrow()
    expect(d.reload).not.toHaveBeenCalled()
  })

  it('rethrows any other error without reloading', async () => {
    const d = deps()
    await expect(importWithRecovery(() => Promise.reject(new Error('boom')), d)).rejects.toThrow(
      'boom',
    )
    expect(d.reload).not.toHaveBeenCalled()
  })
})

describe('reload guards (05-REVIEW-R2-ui IN-04)', () => {
  const chunkError = () => Promise.reject(new Error('Failed to fetch dynamically imported module: /x.js'))
  const memoryStorage = (initial: Record<string, string> = {}) => {
    const data = { ...initial }
    return {
      getItem: (k: string) => data[k] ?? null,
      setItem: (k: string, v: string) => { data[k] = v },
    } as unknown as Storage
  }

  it('does not reload while the browser is offline', async () => {
    const spy = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const reload = vi.fn()
    await expect(
      importWithRecovery(chunkError, { reload, storage: () => memoryStorage(), now: () => 1_000_000 }),
    ).rejects.toThrow()
    expect(reload).not.toHaveBeenCalled()
    spy.mockRestore()
  })

  it('still guards against a loop when the clock moved backwards', async () => {
    const reload = vi.fn()
    const storage = memoryStorage({ 'chunk-reload-at': String(1_000_000) })
    await expect(
      importWithRecovery(chunkError, { reload, storage: () => storage, now: () => 999_000 }),
    ).rejects.toThrow()
    expect(reload).not.toHaveBeenCalled()
  })

  it('recovers again after the clock jumped far backwards', async () => {
    const reload = vi.fn()
    const storage = memoryStorage({ 'chunk-reload-at': String(10_000_000) })
    void importWithRecovery(chunkError, { reload, storage: () => storage, now: () => 1_000_000 })
    await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
  })
})
