import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  agendaRange,
  dayKeyOf,
  describeRepeat,
  formatDuration,
  formatMeetingDate,
  formatMeetingTime,
  FIRST_WEEK,
  formatWeekLabel,
  isShownWeek,
  kindLabel,
  LAST_WEEK,
  meetingTimeText,
  mondayOf,
  shiftDayKey,
  weekRange,
  zonedMidnight,
  type MeetingTimeOptions,
} from './formatMeetingTime'

// Every case passes explicit viewer and organizer zones; the browser's zone is mocked only where
// the unknown-zone fallback is under test, never read from the host (Pitfall 10).
const START = '2026-11-12T17:00:00Z'
const END = '2026-11-12T18:00:00Z'
const TODAY_MOSCOW = '2026-11-12T08:00:00Z' // the viewer's today is Thu 12 Nov in Moscow and Vladivostok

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

type Row = [string, string, string, Partial<MeetingTimeOptions>, string]

// The UI-SPEC pinned table (the D-39 vitest table), row for row.
const PINNED: Row[] = [
  ['Europe/Moscow', 'Europe/Moscow', START, {}, 'Thu 20:00'],
  ['Europe/Minsk', 'Europe/Moscow', START, {}, 'Thu 20:00'],
  ['Asia/Yekaterinburg', 'Europe/Moscow', START, {}, 'Thu 22:00 (your time) · 20:00 MSK'],
  ['America/New_York', 'Europe/Moscow', START, {}, 'Thu 12:00 (your time) · 20:00 MSK'],
  ['Asia/Vladivostok', 'Europe/Moscow', START, {}, 'Fri 03:00 (your time) · Thu 20:00 MSK'],
  [
    'Asia/Yekaterinburg',
    'Europe/Moscow',
    START,
    { range: true, weekday: false, endIso: END },
    '22:00–23:00 (your time) · 20:00 MSK',
  ],
  [
    'Asia/Vladivostok',
    'Europe/Moscow',
    START,
    { range: true, weekday: false, endIso: END },
    'Fri 03:00–04:00 (your time) · Thu 20:00 MSK',
  ],
  ['Europe/Moscow', 'Europe/Berlin', '2026-11-12T19:00:00Z', {}, 'Thu 22:00 (your time) · 20:00 Berlin'],
  [
    'Europe/Moscow',
    'America/New_York',
    '2026-11-13T01:00:00Z',
    {},
    'Fri 04:00 (your time) · Thu 20:00 EST',
  ],
  ['Europe/Moscow', 'Europe/Moscow', START, { relative: true, now: TODAY_MOSCOW }, 'Today 20:00'],
  [
    'Asia/Vladivostok',
    'Europe/Moscow',
    START,
    { relative: true, now: TODAY_MOSCOW },
    'Tomorrow 03:00 (your time) · Thu 20:00 MSK',
  ],
]

describe('formatMeetingTime: the pinned table (D-07, U3, U5)', () => {
  it.each(PINNED)('viewer %s, organizer %s, start %s, %o → %s', (viewer, organizer, start, opts, out) => {
    const t = formatMeetingTime(start, { viewerZone: viewer, organizerZone: organizer, ...opts }, 'en')
    expect(t.viewer + (t.hint ? ' · ' + t.hint : '')).toBe(out)
    expect(meetingTimeText(t)).toBe(out)
  })

  it('an organizer zone Intl does not know (Mars/Olympus) falls back to the browser zone; nothing throws', () => {
    mockBrowserZone('Europe/Moscow')
    const opts = { viewerZone: 'Europe/Moscow', organizerZone: 'Mars/Olympus' }
    expect(() => formatMeetingTime(START, opts, 'en')).not.toThrow()
    expect(meetingTimeText(formatMeetingTime(START, opts, 'en'))).toBe('Thu 20:00')
    mockBrowserZone('Asia/Yekaterinburg')
    expect(meetingTimeText(formatMeetingTime(START, opts, 'en'))).toBe(
      'Thu 20:00 (your time) · 22:00 Yekaterinburg',
    )
  })

  it('keeps the viewer time apart from "(your time)" for the 600 part of a row (U7)', () => {
    const t = formatMeetingTime(
      START,
      {
        viewerZone: 'Asia/Vladivostok',
        organizerZone: 'Europe/Moscow',
        range: true,
        weekday: false,
        endIso: END,
      },
      'en',
    )
    expect(t).toEqual({
      when: 'Fri 03:00–04:00',
      viewer: 'Fri 03:00–04:00 (your time)',
      hint: 'Thu 20:00 MSK',
    })
  })

  it('without a weekday, same wall clock shows the bare range', () => {
    const t = formatMeetingTime(START, {
      viewerZone: 'Europe/Minsk',
      organizerZone: 'Europe/Moscow',
      range: true,
      weekday: false,
      endIso: END,
    })
    expect(meetingTimeText(t)).toBe('20:00–21:00')
  })

  it('relative falls back to the weekday two days out', () => {
    const t = formatMeetingTime('2026-11-14T17:00:00Z', {
      viewerZone: 'Europe/Moscow',
      organizerZone: 'Europe/Moscow',
      relative: true,
      now: TODAY_MOSCOW,
    })
    expect(meetingTimeText(t)).toBe('Sat 20:00')
  })
})

// 13-09: the words around the times switch language; 13-16 added the weekday/month names (the
// fixed tables). The wall clocks and the zone labels (`MSK`) are data and never move (D-07).
describe('formatMeetingTime: the ru wording (13-09, tables in 13-16)', () => {
  it('the (your time) hint, the weekday and the Today / Tomorrow words read Russian', () => {
    const yours = meetingTimeText(
      formatMeetingTime(START, { viewerZone: 'Asia/Yekaterinburg', organizerZone: 'Europe/Moscow' }, 'ru'),
    )
    expect(yours).toBe('чт 22:00 (ваше время) · 20:00 MSK')
    expect(
      meetingTimeText(
        formatMeetingTime(
          START,
          { viewerZone: 'Europe/Moscow', organizerZone: 'Europe/Moscow', relative: true, now: TODAY_MOSCOW },
          'ru',
        ),
      ),
    ).toBe('Сегодня 20:00')
    expect(
      meetingTimeText(
        formatMeetingTime(
          START,
          { viewerZone: 'Asia/Vladivostok', organizerZone: 'Europe/Moscow', relative: true, now: TODAY_MOSCOW },
          'ru',
        ),
      ),
    ).toBe('Завтра 03:00 (ваше время) · чт 20:00 MSK')
  })

  it('the day-crossing marker reads +1 д.', () => {
    const t = formatMeetingTime(
      '2026-11-12T18:30:00Z',
      {
        viewerZone: 'Asia/Yekaterinburg',
        organizerZone: 'Europe/Moscow',
        endIso: '2026-11-12T19:30:00Z',
        range: true,
        weekday: true,
      },
      'ru',
    )
    expect(meetingTimeText(t)).toBe('чт 23:30–00:30 +1 д. (ваше время) · 21:30 MSK')
  })
})

describe('a range across the viewer\'s midnight (R1 IN-02)', () => {
  it.each([
    // 23:30–00:30 Moscow (20:30Z–21:30Z).
    ['Europe/Moscow', '2026-11-12T20:30:00Z', '2026-11-12T21:30:00Z', '23:30–00:30 +1 day'],
    // The same call from Yekaterinburg starts after midnight: one day, no marker.
    ['Asia/Yekaterinburg', '2026-11-12T20:30:00Z', '2026-11-12T21:30:00Z', 'Fri 01:30–02:30 (your time) · Thu 23:30 MSK'],
    // An end at 00:00 sharp stays on the day.
    ['Europe/Moscow', '2026-11-12T20:00:00Z', '2026-11-12T21:00:00Z', '23:00–00:00'],
  ])('%s: %s–%s reads %j', (viewerZone, start, end, out) => {
    const t = formatMeetingTime(
      start,
      {
        viewerZone,
        organizerZone: 'Europe/Moscow',
        endIso: end,
        range: true,
        weekday: false,
      },
      'en',
    )
    expect(meetingTimeText(t)).toBe(out)
  })

  it('the viewer side carries the marker before "(your time)"', () => {
    const t = formatMeetingTime(
      '2026-11-12T18:30:00Z',
      {
        viewerZone: 'Asia/Yekaterinburg',
        organizerZone: 'Europe/Moscow',
        endIso: '2026-11-12T19:30:00Z',
        range: true,
        weekday: true,
      },
      'en',
    )
    expect(meetingTimeText(t)).toBe('Thu 23:30–00:30 +1 day (your time) · 21:30 MSK')
  })
})

describe('a row listed under another day than its start (R2 WR-03)', () => {
  const late = (listedOn: string | undefined, end = '2026-11-12T21:30:00Z') =>
    meetingTimeText(
      formatMeetingTime(
        '2026-11-12T20:30:00Z',
        {
          viewerZone: 'Europe/Moscow',
          organizerZone: 'Europe/Moscow',
          endIso: end,
          range: true,
          weekday: false,
          listedOn,
        },
        'en',
      ),
    )

  it.each([
    ['under its own day', '2026-11-12', '23:30–00:30 +1 day'],
    ['under the next day, where it ends', '2026-11-13', 'Thu 23:30–00:30'],
    ['with no list day', undefined, '23:30–00:30 +1 day'],
  ])('%s', (_what, listedOn, out) => {
    expect(late(listedOn)).toBe(out)
  })

  it('an end two days on still says +1 day relative to the start', () => {
    // 23:30 Thu to 00:30 Sat cannot be listed on the Friday without a marker.
    expect(late('2026-11-13', '2026-11-13T21:30:00Z')).toBe('Thu 23:30–00:30 +1 day')
  })
})

describe('formatMeetingDate (U6)', () => {
  it('adds the year when it differs from the viewer’s current year', () => {
    expect(formatMeetingDate('2027-01-08T17:00:00Z', 'Europe/Moscow', '2026-11-12T08:00:00Z')).toBe(
      'Fri 8 Jan 2027',
    )
  })

  it('has no year within the current year, and takes the day in the given zone', () => {
    expect(formatMeetingDate(START, 'Europe/Moscow', TODAY_MOSCOW)).toBe('Thu 12 Nov')
    expect(formatMeetingDate(START, 'Asia/Vladivostok', TODAY_MOSCOW)).toBe('Fri 13 Nov')
  })
})

describe('formatDuration', () => {
  it.each([
    [15, '15 min'],
    [45, '45 min'],
    [60, '1 h'],
    [90, '1 h 30 min'],
    [480, '8 h'],
  ])('%i → %s', (minutes, out) => {
    expect(formatDuration(minutes, 'en')).toBe(out)
  })

  it('reads мин / ч under ru (13-09)', () => {
    expect(formatDuration(15, 'ru')).toBe('15 мин')
    expect(formatDuration(60, 'ru')).toBe('1 ч')
    expect(formatDuration(90, 'ru')).toBe('1 ч 30 мин')
  })
})

describe('kindLabel', () => {
  it('keeps the English words under en and reads Russian under ru; 1:1 is a symbol (13-09)', () => {
    expect(kindLabel('sync', 'en')).toBe('Sync')
    expect(kindLabel('one_on_one', 'en')).toBe('1:1')
    expect(kindLabel('sync', 'ru')).toBe('Синк')
    expect(kindLabel('one_on_one', 'ru')).toBe('1:1')
    // An unknown kind from a newer server reads as itself in both languages.
    expect(kindLabel('kickoff', 'ru')).toBe('Kickoff')
  })
})

describe('mondayOf, weekRange and agendaRange', () => {
  it('weekRange: Monday 9 Nov 00:00 → Monday 16 Nov 00:00 in Yekaterinburg, as UTC ISO', () => {
    expect(weekRange('2026-11-09', 'Asia/Yekaterinburg')).toEqual({
      from: '2026-11-08T19:00:00.000Z',
      to: '2026-11-15T19:00:00.000Z',
    })
  })

  it.each([
    ['2026-11-15', '2026-11-09'],
    ['2026-11-09', '2026-11-09'],
    ['2026-11-11', '2026-11-09'],
    ['2027-01-01', '2026-12-28'],
  ])('mondayOf(%s) is %s', (day, monday) => {
    expect(mondayOf(day, 'Europe/Moscow')).toBe(monday)
  })

  it('mondayOf an instant takes its day in the viewer’s zone', () => {
    // Sun 15 Nov 22:00 in Moscow (19:00Z) is already Mon 16 Nov 05:00 in Vladivostok.
    expect(mondayOf('2026-11-15T19:00:00Z', 'Europe/Moscow')).toBe('2026-11-09')
    expect(mondayOf('2026-11-15T19:00:00Z', 'Asia/Vladivostok')).toBe('2026-11-16')
  })

  it('a week across the Europe/Berlin October change is 7×24+1 hours', () => {
    const { from, to } = weekRange('2026-10-19', 'Europe/Berlin')
    expect(from).toBe('2026-10-18T22:00:00.000Z')
    expect(to).toBe('2026-10-25T23:00:00.000Z')
    expect((Date.parse(to) - Date.parse(from)) / 3_600_000).toBe(7 * 24 + 1)
  })

  it('agendaRange: today 00:00 → 30 days later in the viewer’s zone', () => {
    expect(agendaRange('2026-11-12T08:00:00Z', 'Europe/Moscow')).toEqual({
      from: '2026-11-11T21:00:00.000Z',
      to: '2026-12-11T21:00:00.000Z',
    })
  })
})

describe('zonedMidnight across a change between UTC midnight and local midnight', () => {
  it('Auckland leaves daylight time on Sun 4 Apr 2027 (14:00Z the day before): midnight is still NZDT', () => {
    // A single offset pass would read +12 at 2027-04-04T00:00Z and land on 01:00 local.
    expect(agendaRange('2027-04-04T01:00:00Z', 'Pacific/Auckland')).toEqual({
      from: '2027-04-03T11:00:00.000Z',
      to: '2027-05-03T12:00:00.000Z',
    })
  })
})

describe('zonedMidnight when a DST gap swallows midnight west of UTC (R1 WR-02)', () => {
  it.each([
    // Santiago springs from 00:00 -04 to 01:00 -03 on Sun 6 Sep 2026: the day starts at 01:00 -03.
    ['2026-09-06', 'America/Santiago', '2026-09-06T04:00:00.000Z'],
    // Havana springs from 00:00 -05 to 01:00 -04 on Sun 14 Mar 2027.
    ['2027-03-14', 'America/Havana', '2027-03-14T05:00:00.000Z'],
    // Beirut, east of UTC, already came out right.
    ['2027-03-28', 'Asia/Beirut', '2027-03-27T22:00:00.000Z'],
  ])('%s in %s starts at %s, never at 23:00 the day before', (key, zone, iso) => {
    expect(new Date(zonedMidnight(key, zone)).toISOString()).toBe(iso)
    expect(dayKeyOf(zonedMidnight(key, zone), zone)).toBe(key)
  })

  it('the Agenda on that Santiago day asks from 01:00 local, not from 23:00 the day before', () => {
    expect(agendaRange('2026-09-06T15:00:00Z', 'America/Santiago').from).toBe('2026-09-06T04:00:00.000Z')
  })
})

describe('the weeks the page can show (R1 WR-01)', () => {
  it('shiftDayKey is safe past year 9999 (no "+010000" key)', () => {
    expect(shiftDayKey('9999-12-27', 7)).toBe('10000-01-03')
    expect(shiftDayKey('2026-11-09', 7)).toBe('2026-11-16')
    expect(shiftDayKey('2000-01-03', -7)).toBe('1999-12-27')
  })

  it('the first and last week are the ones the server answers (2000-01-01 to 2100-01-01)', () => {
    expect(isShownWeek(FIRST_WEEK)).toBe(true)
    expect(isShownWeek(LAST_WEEK)).toBe(true)
    expect(isShownWeek('1999-12-27')).toBe(false)
    expect(isShownWeek('2099-12-28')).toBe(false)
    expect(isShownWeek('9999-12-27')).toBe(false)
    // Even the zone furthest ahead asks from 2000 on, and the furthest behind ends by 2100-01-01.
    expect(weekRange(FIRST_WEEK, 'Pacific/Kiritimati').from.slice(0, 10) >= '2000-01-01').toBe(true)
    expect(weekRange(LAST_WEEK, 'Pacific/Pago_Pago').to.slice(0, 10) <= '2100-01-01').toBe(true)
  })
})

describe('formatWeekLabel', () => {
  it.each([
    ['2026-11-09', 2026, '9–15 Nov'],
    ['2026-11-30', 2026, '30 Nov – 6 Dec'],
    ['2026-12-28', 2026, '28 Dec 2026 – 3 Jan 2027'],
    ['2027-01-04', 2026, '4–10 Jan 2027'],
  ])('%s (current year %i) → %s', (monday, year, out) => {
    expect(formatWeekLabel(monday, year)).toBe(out)
  })
})

describe('describeRepeat (the Drawer repeat line, in the organizer’s zone)', () => {
  const NOW = '2026-11-09T09:00:00Z'
  const series = {
    start_local: '2026-11-12T20:00',
    tz: 'Europe/Moscow',
    recurrence: 'weekly',
    duration_min: 60,
    until_date: null,
  }

  it('weekly', () => {
    expect(describeRepeat(series, NOW, 'en')).toBe('Every Thu at 20:00 MSK · 1 h')
  })

  it('every 2 weeks', () => {
    expect(
      describeRepeat({ ...series, recurrence: 'biweekly', duration_min: 90 }, NOW, 'en'),
    ).toBe('Every 2 weeks on Thu at 20:00 MSK · 1 h 30 min')
  })

  it('one-off', () => {
    expect(describeRepeat({ ...series, recurrence: 'once', duration_min: 15 }, NOW, 'en')).toBe(
      'One-off · 15 min',
    )
  })

  it('with an end date', () => {
    expect(describeRepeat({ ...series, until_date: '2026-12-17' }, NOW, 'en')).toBe(
      'Every Thu at 20:00 MSK · 1 h · until Thu 17 Dec',
    )
    expect(describeRepeat({ ...series, until_date: '2027-01-07' }, NOW, 'en')).toBe(
      'Every Thu at 20:00 MSK · 1 h · until Thu 7 Jan 2027',
    )
  })

  it('names a non-Moscow organizer zone by its label (EST in winter)', () => {
    expect(
      describeRepeat({ ...series, tz: 'America/New_York', start_local: '2026-11-12T09:30' }, NOW, 'en'),
    ).toBe('Every Thu at 09:30 EST · 1 h')
  })

  it('words the line in Russian under ru, times and zone labels verbatim (13-09; 13-16 the weekday too)', () => {
    expect(describeRepeat(series, NOW, 'ru')).toBe('Кажд. чт в 20:00 MSK · 1 ч')
    expect(describeRepeat({ ...series, until_date: '2026-12-17' }, NOW, 'ru')).toBe(
      'Кажд. чт в 20:00 MSK · 1 ч · до чт 17 дек.',
    )
    expect(describeRepeat({ ...series, recurrence: 'once', duration_min: 15 }, NOW, 'ru')).toBe(
      'Разово · 15 мин',
    )
  })
})
