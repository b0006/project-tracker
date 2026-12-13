import { afterEach, describe, expect, it } from 'vitest'
import {
  formatDayShort,
  formatTeamTime,
  isAfterDueOnWeekday,
  isDay,
  isWeekday,
  shiftDay,
  teamToday,
  teamZoneLabel,
} from './teamTime'

const ORIGINAL_TZ = process.env.TZ

afterEach(() => {
  if (ORIGINAL_TZ === undefined) delete process.env.TZ
  else process.env.TZ = ORIGINAL_TZ
})

describe('formatTeamTime', () => {
  it('shows a server timestamp in the team zone, 24-hour', () => {
    expect(formatTeamTime('2026-11-10T07:42:00Z', 'Europe/Moscow')).toBe('10:42')
    expect(formatTeamTime('2026-11-10T10:00:00Z', 'Europe/Moscow')).toBe('13:00')
    expect(formatTeamTime('2026-11-10T21:05:00Z', 'Europe/Moscow')).toBe('00:05')
  })

  it('reads the same in a browser at America/Chicago', () => {
    process.env.TZ = 'America/Chicago'
    // The process zone really moved: a plain local format would read 01:42.
    expect(new Date('2026-11-10T07:42:00Z').getHours()).toBe(1)
    expect(formatTeamTime('2026-11-10T07:42:00Z', 'Europe/Moscow')).toBe('10:42')
    expect(formatTeamTime('2026-11-10T10:00:00Z', 'Europe/Moscow')).toBe('13:00')
  })

  it('falls back to the browser zone without a tz, and returns junk unchanged', () => {
    process.env.TZ = 'UTC'
    expect(formatTeamTime('2026-11-10T07:42:00Z')).toBe('07:42')
    expect(formatTeamTime('2026-11-10T07:42:00Z', '')).toBe('07:42')
    expect(formatTeamTime('not a time', 'Europe/Moscow')).toBe('not a time')
  })

  it('falls back to the browser zone, never throws, for a zone Intl rejects', () => {
    process.env.TZ = 'UTC'
    expect(() => formatTeamTime('2026-11-10T07:42:00Z', 'Mars/Olympus_Mons')).not.toThrow()
    expect(formatTeamTime('2026-11-10T07:42:00Z', 'Mars/Olympus_Mons')).toBe('07:42')
  })
})

describe('teamZoneLabel', () => {
  it('names the zone by its last IANA segment', () => {
    expect(teamZoneLabel('Europe/Moscow')).toBe('Moscow')
    expect(teamZoneLabel('America/New_York')).toBe('New York')
    expect(teamZoneLabel('America/Argentina/Buenos_Aires')).toBe('Buenos Aires')
    expect(teamZoneLabel('UTC')).toBe('UTC')
    expect(teamZoneLabel('')).toBe('')
    expect(teamZoneLabel(undefined)).toBe('')
  })
})

describe('formatDayShort', () => {
  it('formats a server day as weekday, month and day', () => {
    expect(formatDayShort('2026-11-11', undefined, 'en')).toBe('Wed, Nov 11')
    expect(formatDayShort('2026-11-14', undefined, 'en')).toBe('Sat, Nov 14')
  })

  it('defaults to the English words (no drift for callers that pass no language)', () => {
    expect(formatDayShort('2026-11-11')).toBe('Wed, Nov 11')
  })

  it('never shifts the day in a browser west of UTC', () => {
    process.env.TZ = 'America/Chicago'
    expect(formatDayShort('2026-11-11', undefined, 'en')).toBe('Wed, Nov 11')
  })

  it("adds the year only when today's year differs", () => {
    expect(formatDayShort('2025-12-29', '2026-01-05', 'en')).toBe('Mon, Dec 29, 2025')
    expect(formatDayShort('2026-01-02', '2026-01-05', 'en')).toBe('Fri, Jan 2')
    expect(formatDayShort('2025-12-29', 'junk', 'en')).toBe('Mon, Dec 29')
  })

  it('reads Russian weekday and month words under ru, the digits kept', () => {
    expect(formatDayShort('2026-11-11', undefined, 'ru')).toBe('ср, 11 нояб.')
    expect(formatDayShort('2025-12-29', '2026-01-05', 'ru')).toBe('пн, 29 дек., 2025')
    expect(formatDayShort('soon', undefined, 'ru')).toBe('soon')
  })

  it('returns a malformed day unchanged', () => {
    expect(formatDayShort('2026-02-30', undefined, 'en')).toBe('2026-02-30')
    expect(formatDayShort('soon', undefined, 'en')).toBe('soon')
  })
})

describe('isAfterDueOnWeekday', () => {
  const due = '2026-11-11T10:00:00Z'

  it('is false before the due time and true from it on a weekday', () => {
    expect(isAfterDueOnWeekday('2026-11-11', due, new Date('2026-11-11T09:59:00Z'))).toBe(false)
    expect(isAfterDueOnWeekday('2026-11-11', due, new Date('2026-11-11T10:00:00Z'))).toBe(true)
    expect(isAfterDueOnWeekday('2026-11-11', due, new Date('2026-11-11T15:00:00Z'))).toBe(true)
  })

  it('is false at the weekend whatever the time', () => {
    expect(
      isAfterDueOnWeekday('2026-11-14', '2026-11-14T10:00:00Z', new Date('2026-11-14T15:00:00Z')),
    ).toBe(false)
    expect(
      isAfterDueOnWeekday('2026-11-15', '2026-11-15T10:00:00Z', new Date('2026-11-15T15:00:00Z')),
    ).toBe(false)
  })

  it('is false for a malformed day or due time', () => {
    expect(isAfterDueOnWeekday('soon', due, new Date('2026-11-11T15:00:00Z'))).toBe(false)
    expect(isAfterDueOnWeekday('2026-11-11', 'x', new Date('2026-11-11T15:00:00Z'))).toBe(false)
  })
})

describe('isDay', () => {
  it('accepts a strict YYYY-MM-DD that is a real date', () => {
    expect(isDay('2026-11-10')).toBe(true)
    expect(isDay('2028-02-29')).toBe(true)
  })

  it.each(['2026-13-40', '2026-02-30', 'x', '', '2026-1-5', '2026-11-10T00:00', ' 2026-11-10'])(
    'rejects %j',
    (value) => {
      expect(isDay(value)).toBe(false)
    },
  )
})

describe('shiftDay', () => {
  it('moves by calendar days across months and years', () => {
    expect(shiftDay('2026-11-10', -1)).toBe('2026-11-09')
    expect(shiftDay('2026-11-30', 1)).toBe('2026-12-01')
    expect(shiftDay('2026-01-01', -1)).toBe('2025-12-31')
  })

  it('returns a malformed day unchanged', () => {
    expect(shiftDay('x', 1)).toBe('x')
  })
})

describe('teamToday', () => {
  it("is the team's day in its zone, whatever the browser's zone", () => {
    process.env.TZ = 'America/Chicago'
    // 00:30 Thursday in Moscow, still Wednesday afternoon in Chicago.
    const at = new Date('2026-11-11T21:30:00Z')
    expect(teamToday('Europe/Moscow', at)).toBe('2026-11-12')
    expect(teamToday('America/Chicago', at)).toBe('2026-11-11')
  })

  it("falls back to the browser zone for no zone or one Intl does not know, and never throws", () => {
    process.env.TZ = 'UTC'
    const at = new Date('2026-11-11T21:30:00Z')
    expect(teamToday(undefined, at)).toBe('2026-11-11')
    expect(teamToday('Mars/Olympus_Mons', at)).toBe('2026-11-11')
  })
})

describe('isWeekday', () => {
  it('is Monday to Friday of the server day, whatever the browser zone', () => {
    process.env.TZ = 'Pacific/Kiritimati'
    expect(isWeekday('2026-11-09')).toBe(true) // Monday
    expect(isWeekday('2026-11-13')).toBe(true) // Friday
    expect(isWeekday('2026-11-14')).toBe(false) // Saturday
    expect(isWeekday('2026-11-15')).toBe(false) // Sunday
    expect(isWeekday('2026-02-30')).toBe(false)
    expect(isWeekday('nope')).toBe(false)
  })
})
