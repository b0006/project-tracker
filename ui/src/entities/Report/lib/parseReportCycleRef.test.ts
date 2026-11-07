import { describe, expect, it } from 'vitest'
import { parseReportCycleRef } from './parseReportCycleRef'

describe('parseReportCycleRef', () => {
  it('reads a missing value as this week', () => {
    expect(parseReportCycleRef(null)).toBe('current')
  })

  it('accepts current and previous in any letter case', () => {
    expect(parseReportCycleRef('current')).toBe('current')
    expect(parseReportCycleRef('Previous')).toBe('previous')
    expect(parseReportCycleRef('PREVIOUS')).toBe('previous')
  })

  it('normalises an ISO key to upper case', () => {
    expect(parseReportCycleRef('2026-W44')).toBe('2026-W44')
    expect(parseReportCycleRef('2026-w44')).toBe('2026-W44')
  })

  it('refuses next, junk and anything that could reach another path or query', () => {
    for (const bad of ['next', 'sprint', '', '2026-W4', '2026-W444', '../health', '2026-W44&x=1', ' 2026-W44']) {
      expect(parseReportCycleRef(bad)).toBeNull()
    }
  })
})
