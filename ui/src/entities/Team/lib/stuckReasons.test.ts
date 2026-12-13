import { describe, expect, it } from 'vitest'
import { blockerDayLabel, showsAgeReason } from './stuckReasons'

describe('showsAgeReason (U30)', () => {
  it('shows the age flag for the age reason', () => {
    expect(showsAgeReason({ reasons: ['age'], stuck_days: 4 })).toBe(true)
    expect(showsAgeReason({ reasons: ['age', 'daily_blocker'], stuck_days: 4 })).toBe(true)
  })

  it('hides it for a daily-blocker-only row, whatever stuck_days says', () => {
    expect(showsAgeReason({ reasons: ['daily_blocker'], stuck_days: 1 })).toBe(false)
    expect(showsAgeReason({ reasons: ['daily_blocker'], stuck_days: null })).toBe(false)
  })

  it('falls back to stuck_days when reasons is absent or empty (a server before 5.4)', () => {
    expect(showsAgeReason({ stuck_days: 3 })).toBe(true)
    expect(showsAgeReason({ reasons: [], stuck_days: 3 })).toBe(true)
    expect(showsAgeReason({ stuck_days: null })).toBe(false)
  })
})

describe('blockerDayLabel', () => {
  it('says today / yesterday from the server day, and a short date further back', () => {
    expect(blockerDayLabel('2026-11-12', '2026-11-12')).toBe('today')
    expect(blockerDayLabel('2026-11-11', '2026-11-12')).toBe('yesterday')
    expect(blockerDayLabel('2026-11-09', '2026-11-12')).toBe('Mon, Nov 9')
  })

  it('shows the raw day without a server day', () => {
    expect(blockerDayLabel('2026-11-11', undefined)).toBe('2026-11-11')
  })

  it('words today and yesterday in the active language', () => {
    expect(blockerDayLabel('2026-11-12', '2026-11-12', 'ru')).toBe('сегодня')
    expect(blockerDayLabel('2026-11-11', '2026-11-12', 'ru')).toBe('вчера')
    // Since 13-16 the weekday/month words read in the language too; the digits stay data.
    expect(blockerDayLabel('2026-11-09', '2026-11-12', 'ru')).toBe('пн, 9 нояб.')
    expect(blockerDayLabel('2026-11-09', '2026-11-12', 'en')).toBe('Mon, Nov 9')
  })
})
