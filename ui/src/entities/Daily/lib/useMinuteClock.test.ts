import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MINUTE_MS, useMinuteClock } from './useMinuteClock'

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('useMinuteClock', () => {
  it('ticks once a minute with the latest onTick, and stops while disabled', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-11T09:59:00Z'))
    const first = vi.fn()
    const second = vi.fn()
    const { result, rerender } = renderHook(
      ({ enabled, onTick }) => useMinuteClock(enabled, onTick),
      { initialProps: { enabled: true, onTick: first } },
    )
    expect(result.current).toBe(new Date('2026-11-11T09:59:00Z').getTime())

    rerender({ enabled: true, onTick: second })
    act(() => {
      vi.advanceTimersByTime(MINUTE_MS)
    })
    expect(result.current).toBe(new Date('2026-11-11T10:00:00Z').getTime())
    expect(first).not.toHaveBeenCalled()
    expect(second).toHaveBeenCalledTimes(1)

    rerender({ enabled: false, onTick: second })
    act(() => {
      vi.advanceTimersByTime(5 * MINUTE_MS)
    })
    expect(second).toHaveBeenCalledTimes(1)
    expect(result.current).toBe(new Date('2026-11-11T10:00:00Z').getTime())

    rerender({ enabled: true, onTick: second })
    act(() => {
      vi.advanceTimersByTime(MINUTE_MS)
    })
    expect(second).toHaveBeenCalledTimes(2)
    expect(result.current).toBe(new Date('2026-11-11T10:06:00Z').getTime())
  })
})
