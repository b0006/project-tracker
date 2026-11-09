import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MINUTE_MS, useMinuteClock } from './useMinuteClock'

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('useMinuteClock', () => {
  it('ticks at once, then once a minute with the latest onTick, and stops while disabled', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-11T09:59:00Z'))
    const first = vi.fn()
    const second = vi.fn()
    const { result, rerender } = renderHook(
      ({ enabled, onTick }) => useMinuteClock(enabled, onTick),
      { initialProps: { enabled: true, onTick: first } },
    )
    expect(result.current).toBe(new Date('2026-11-11T09:59:00Z').getTime())
    // The tick on activation.
    act(() => {
      vi.advanceTimersByTime(0)
    })
    expect(first).toHaveBeenCalledTimes(1)

    rerender({ enabled: true, onTick: second })
    act(() => {
      vi.advanceTimersByTime(MINUTE_MS)
    })
    expect(result.current).toBe(new Date('2026-11-11T10:00:00Z').getTime())
    expect(first).toHaveBeenCalledTimes(1)
    expect(second).toHaveBeenCalledTimes(1)

    rerender({ enabled: false, onTick: second })
    act(() => {
      vi.advanceTimersByTime(5 * MINUTE_MS)
    })
    expect(second).toHaveBeenCalledTimes(1)
    expect(result.current).toBe(new Date('2026-11-11T10:00:00Z').getTime())
  })

  it('refreshes now at once when it is enabled again, not a minute later (R3 IN-02)', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-11-11T09:55:00Z'))
    const onTick = vi.fn()
    const { result, rerender } = renderHook(
      ({ enabled }) => useMinuteClock(enabled, onTick),
      { initialProps: { enabled: false } },
    )
    vi.setSystemTime(new Date('2026-11-11T10:30:00Z'))
    act(() => {
      vi.advanceTimersByTime(MINUTE_MS)
    })
    expect(onTick).not.toHaveBeenCalled()

    rerender({ enabled: true })
    act(() => {
      vi.advanceTimersByTime(0)
    })
    expect(result.current).toBe(new Date('2026-11-11T10:31:00Z').getTime())
    expect(onTick).toHaveBeenCalledTimes(1)
  })
})
