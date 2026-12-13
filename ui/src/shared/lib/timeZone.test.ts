import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  browserZone,
  canFormatZone,
  formatClock,
  MONTHS,
  MONTHS_RU,
  monthName,
  safeZone,
  teamZoneLabel,
  wallParts,
  wallToUtc,
  WEEKDAYS,
  WEEKDAYS_RU,
  weekdayName,
  zoneLabel,
  zoneOffsetLabel,
  zoneOffsetMinutes,
} from './timeZone'

// Every case passes an explicit zone; the browser's zone is mocked where a fallback is under test,
// never read from the host (Pitfall 10).
const AT = new Date('2026-11-12T17:00:00Z')
const SUMMER = new Date('2026-07-01T12:00:00Z')

const realResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
const mockBrowserZone = (timeZone: string) =>
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
    this: Intl.DateTimeFormat,
  ) {
    return { ...realResolvedOptions.call(this), timeZone }
  })

afterEach(() => {
  vi.restoreAllMocks()
})

describe('zoneLabel (U3)', () => {
  it.each([
    ['Europe/Moscow', AT, 'MSK'],
    ['America/New_York', AT, 'EST'],
    ['America/New_York', SUMMER, 'EDT'],
    ['Europe/Berlin', AT, 'Berlin'],
    ['Asia/Yekaterinburg', AT, 'Yekaterinburg'],
    ['America/Argentina/Buenos_Aires', AT, 'Buenos Aires'],
    ['UTC', AT, 'UTC'],
  ])('%s at %s is %s', (tz, at, label) => {
    expect(zoneLabel(tz, at)).toBe(label)
  })

  it('a zone this Intl does not know falls back to the browser zone and never throws', () => {
    mockBrowserZone('Asia/Yekaterinburg')
    expect(() => zoneLabel('Mars/Olympus', AT)).not.toThrow()
    expect(zoneLabel('Mars/Olympus', AT)).toBe('Yekaterinburg')
    mockBrowserZone('Europe/Moscow')
    expect(zoneLabel('Mars/Olympus', AT)).toBe('MSK')
  })
})

describe('zoneOffsetLabel', () => {
  it.each([
    ['Europe/Moscow', 'UTC+3', 180],
    ['Asia/Kolkata', 'UTC+5:30', 330],
    ['Europe/London', 'UTC+0', 0],
    ['America/New_York', 'UTC-5', -300],
    ['UTC', 'UTC+0', 0],
  ])('%s in November is %s (%i minutes)', (tz, label, minutes) => {
    expect(zoneOffsetLabel(tz, AT)).toBe(label)
    expect(zoneOffsetMinutes(tz, AT)).toBe(minutes)
  })

  it('uses the ASCII hyphen-minus, so a search for -5 matches', () => {
    expect(zoneOffsetLabel('America/New_York', AT)).toMatch(/^UTC-5$/)
    expect(zoneOffsetLabel('America/New_York', AT).charCodeAt(3)).toBe(0x2d)
  })

  it.each([
    ['GMT', 'UTC+0', 0],
    ['GMT+0', 'UTC+0', 0],
    ['GMT\u22125', 'UTC-5', -300],
    ['GMT+5:30', 'UTC+5:30', 330],
  ])('an ICU that names the offset %j reads %s (ICU variance, Pitfall 10)', (raw, label, minutes) => {
    vi.spyOn(Intl.DateTimeFormat.prototype, 'formatToParts').mockReturnValue([
      { type: 'timeZoneName', value: raw },
    ])
    expect(zoneOffsetLabel('Europe/London', AT)).toBe(label)
    expect(zoneOffsetMinutes('Europe/London', AT)).toBe(minutes)
  })

  it('follows DST: New York is UTC-4 in July', () => {
    expect(zoneOffsetLabel('America/New_York', SUMMER)).toBe('UTC-4')
  })

  it('an unknown zone takes the browser zone offset, no throw', () => {
    mockBrowserZone('Asia/Kolkata')
    expect(zoneOffsetLabel('Mars/Olympus', AT)).toBe('UTC+5:30')
  })
})

describe('wallParts and formatClock', () => {
  it('Thursday 17:00Z is Friday 03:00 in Vladivostok', () => {
    expect(wallParts(AT, 'Asia/Vladivostok')).toEqual({
      date: '2026-11-13',
      time: '03:00',
      weekday: 'Fri',
      day: 13,
      month: 'Nov',
      year: 2026,
    })
  })

  it('midnight is 00:00, never 24:00', () => {
    expect(wallParts(new Date('2026-11-12T21:00:00Z'), 'Europe/Moscow')).toMatchObject({
      date: '2026-11-13',
      time: '00:00',
      weekday: 'Fri',
    })
  })

  it('the one fixed weekday and month table every meeting surface shares (U6, R1 IN-06)', () => {
    expect(WEEKDAYS).toEqual(['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'])
    expect(MONTHS).toEqual(['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'])
  })

  it('the Russian twin renders dates the team reads them (13-16, ledger #2)', () => {
    expect(WEEKDAYS_RU).toEqual(['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'])
    expect(MONTHS_RU).toEqual([
      'янв.', 'февр.', 'мар.', 'апр.', 'мая', 'июня',
      'июля', 'авг.', 'сент.', 'окт.', 'нояб.', 'дек.',
    ])
    expect(weekdayName(4, 'ru')).toBe('чт')
    expect(weekdayName(4, 'en')).toBe('Thu')
    expect(monthName(10, 'ru')).toBe('нояб.')
    expect(monthName(10, 'en')).toBe('Nov')
  })

  it('wallParts words the weekday and month in the reader language; the rest stays data', () => {
    expect(wallParts(AT, 'Asia/Vladivostok', 'en')).toMatchObject({ weekday: 'Fri', month: 'Nov' })
    expect(wallParts(AT, 'Asia/Vladivostok', 'ru')).toMatchObject({ weekday: 'пт', month: 'нояб.' })
    // The date, clock, day and year are identical: they are data, never copy.
    expect(wallParts(AT, 'Asia/Vladivostok', 'ru')).toMatchObject({
      date: '2026-11-13',
      time: '03:00',
      day: 13,
      year: 2026,
    })
  })

  it('September is Sep on every ICU', () => {
    expect(wallParts(new Date('2026-09-03T12:00:00Z'), 'UTC').month).toBe('Sep')
  })

  it('formatClock is the HH:mm of the zone; an unknown zone falls back to the browser zone', () => {
    expect(formatClock(AT, 'Europe/Moscow')).toBe('20:00')
    expect(formatClock(AT.getTime(), 'Asia/Kolkata')).toBe('22:30')
    mockBrowserZone('Asia/Yekaterinburg')
    expect(formatClock(AT, 'Mars/Olympus')).toBe('22:00')
  })
})

describe('the zone checks', () => {
  it('canFormatZone is false for a name Intl rejects and for none', () => {
    expect(canFormatZone('Europe/Moscow')).toBe(true)
    expect(canFormatZone('Mars/Olympus')).toBe(false)
    expect(canFormatZone('')).toBe(false)
    expect(canFormatZone(null)).toBe(false)
  })

  it('safeZone keeps a known zone and swaps an unknown one for the browser zone', () => {
    mockBrowserZone('Europe/Berlin')
    expect(browserZone()).toBe('Europe/Berlin')
    expect(safeZone('Asia/Kolkata')).toBe('Asia/Kolkata')
    expect(safeZone('Mars/Olympus')).toBe('Europe/Berlin')
    expect(safeZone(undefined)).toBe('Europe/Berlin')
  })

  it('teamZoneLabel is the city part with _ as a space (moved unchanged, U4)', () => {
    expect(teamZoneLabel('America/New_York')).toBe('New York')
    expect(teamZoneLabel('Europe/Moscow')).toBe('Moscow')
    expect(teamZoneLabel(undefined)).toBe('')
  })
})

describe('wallToUtc (the server\'s fold=0 rule, RESEARCH A1)', () => {
  it('turns a wall time in a zone into its UTC instant', () => {
    expect(wallToUtc('2026-11-12', '20:00', 'Europe/Moscow')).toBe('2026-11-12T17:00:00.000Z')
    expect(wallToUtc('2026-10-29', '20:00', 'Europe/Berlin')).toBe('2026-10-29T19:00:00.000Z')
    expect(wallToUtc('2026-10-22', '20:00', 'Europe/Berlin')).toBe('2026-10-22T18:00:00.000Z')
    expect(wallToUtc('2026-11-12', '20:00', 'Asia/Kolkata')).toBe('2026-11-12T14:30:00.000Z')
    expect(wallToUtc('2026-11-13', '00:00', 'Asia/Vladivostok')).toBe('2026-11-12T14:00:00.000Z')
  })

  it('a time inside a spring-forward gap takes the offset before the gap (02:30 Berlin is 03:30 CEST)', () => {
    const at = wallToUtc('2027-03-28', '02:30', 'Europe/Berlin')
    expect(at).toBe('2027-03-28T01:30:00.000Z')
    expect(wallParts(Date.parse(at as string), 'Europe/Berlin').time).toBe('03:30')
    expect(wallToUtc('2027-03-14', '02:30', 'America/New_York')).toBe('2027-03-14T07:30:00.000Z')
  })

  it('an ambiguous fall-back time is its first instant', () => {
    expect(wallToUtc('2026-11-01', '01:30', 'America/New_York')).toBe('2026-11-01T05:30:00.000Z')
    expect(wallToUtc('2026-10-25', '02:30', 'Europe/Berlin')).toBe('2026-10-25T00:30:00.000Z')
    // Just after the repeated hour, one instant again.
    expect(wallToUtc('2026-10-25', '03:00', 'Europe/Berlin')).toBe('2026-10-25T02:00:00.000Z')
  })

  it('an unknown zone falls back to the browser zone without throwing; a malformed input is null', () => {
    mockBrowserZone('UTC')
    expect(wallToUtc('2026-11-12', '20:00', 'Mars/Olympus')).toBe('2026-11-12T20:00:00.000Z')
    expect(wallToUtc('2026-11-12', '', 'Europe/Moscow')).toBeNull()
    expect(wallToUtc('2026-13-40', '20:00', 'Europe/Moscow')).toBeNull()
    expect(wallToUtc('2026-11-12', '25:00', 'Europe/Moscow')).toBeNull()
  })
})
