import { describe, expect, it } from 'vitest'
import { barSpan, buildScale, dayOffset, todayOffset } from './timelineScale'

const w = (start_date: string | null, due_date: string | null) => ({ start_date, due_date })

describe('buildScale', () => {
  it('spans whole weeks from the first start to the last due date', () => {
    const scale = buildScale(
      [w('2026-11-09', '2026-11-20'), w('2026-11-25', '2026-12-04'), w(null, null)],
      '2026-11-18',
    )!
    expect(scale.days).toBe(28)
    expect(scale.weeks).toEqual([
      { day: '2026-11-09', label: 'Nov 9' },
      { day: '2026-11-16', label: '16' },
      { day: '2026-11-23', label: '23' },
      { day: '2026-11-30', label: '30' },
    ])
  })

  it('starts on the Monday of a mid-week start and names each new month', () => {
    const scale = buildScale([w('2026-11-26', '2026-12-08')], '2026-11-26')!
    expect(scale.weeks.map((x) => x.label)).toEqual(['Nov 23', '30', 'Dec 7'])
  })

  it('crosses a new year', () => {
    const scale = buildScale([w('2026-12-21', '2027-01-15')], '2026-12-21')!
    expect(scale.weeks.map((x) => x.label)).toEqual(['Dec 21', '28', 'Jan 4', '11'])
  })

  it('stretches to a today that is near, and ignores one that is far', () => {
    const windows = [w('2026-11-09', '2026-11-20')]
    expect(buildScale(windows, '2026-11-30')!.weeks).toHaveLength(4)
    expect(buildScale(windows, '2026-11-02')!.weeks[0].day).toBe('2026-11-02')
    expect(buildScale(windows, '2027-03-01')!.weeks).toHaveLength(2)
    expect(buildScale(windows, 'soon')!.weeks).toHaveLength(2)
  })

  it('is null without a real window', () => {
    expect(buildScale([], '2026-11-18')).toBeNull()
    expect(buildScale([w(null, null), w('2026-11-09', null)], '2026-11-18')).toBeNull()
    expect(buildScale([w('nope', '2026-11-20')], '2026-11-18')).toBeNull()
  })
})

describe('positions', () => {
  const scale = buildScale([w('2026-11-09', '2026-11-22')], '2026-11-09')! // 14 days

  it('places a day by its start', () => {
    expect(dayOffset(scale, '2026-11-09')).toBe(0)
    expect(dayOffset(scale, '2026-11-16')).toBe(50)
    expect(dayOffset(scale, 'x')).toBeNull()
  })

  it('draws a bar through the end of its due day', () => {
    expect(barSpan(scale, '2026-11-09', '2026-11-22')).toEqual({ left: 0, width: 100 })
    const week1 = barSpan(scale, '2026-11-09', '2026-11-15')!
    expect(week1.left).toBe(0)
    expect(week1.width).toBeCloseTo(50)
    const oneDay = barSpan(scale, '2026-11-16', '2026-11-16')!
    expect(oneDay.width).toBeCloseTo(100 / 14)
  })

  it('clips a bar that leaves the scale', () => {
    expect(barSpan(scale, '2026-11-02', '2026-11-30')).toEqual({ left: 0, width: 100 })
  })

  it('puts the today line in the middle of today, or nowhere off the scale', () => {
    expect(todayOffset(scale, '2026-11-09')).toBeCloseTo(50 / 14)
    expect(todayOffset(scale, '2026-11-22')).toBeCloseTo(100 - 50 / 14)
    expect(todayOffset(scale, '2026-11-23')).toBeNull()
    expect(todayOffset(scale, '2026-11-08')).toBeNull()
  })
})
