import { useState } from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { buildTimeZoneOptions, matchZoneOption, noZoneMatch } from '../lib/useTimeZoneOptions'
import { TimeZoneNowLine, TimeZoneSelect } from './TimeZoneSelect'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

// The zone list (GET /meta/timezones) and this browser's Intl are fixtures, never the host's ICU
// (Pitfall 10).
type ZoneList = {
  data?: { team_timezone: string; zones: { name: string; utc_offset_minutes: number }[] }
  isLoading: boolean
  isError: boolean
}
const listOf = (...names: string[]): ZoneList => ({
  data: { team_timezone: 'Europe/Moscow', zones: names.map((name) => ({ name, utc_offset_minutes: 0 })) },
  isLoading: false,
  isError: false,
})
let zoneList: ZoneList = listOf()
vi.mock('@/shared/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/shared/api')>()),
  useListTimezonesQuery: () => zoneList,
}))

const realResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions
const mockIntl = (supported: string[], browser: string) => {
  vi.spyOn(Intl, 'supportedValuesOf').mockReturnValue(supported)
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockImplementation(function (
    this: Intl.DateTimeFormat,
  ) {
    return { ...realResolvedOptions.call(this), timeZone: browser }
  })
}

const AT = new Date('2026-11-12T17:00:00Z')

// AntD's Select popup measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const SEARCH_ZONES = [
  'America/New_York',
  'Asia/Kolkata',
  'Asia/Yekaterinburg',
  'Europe/Berlin',
  'Europe/Kyiv',
  'Europe/Moscow',
  'UTC',
]

const Harness = ({
  initial = null,
  onChange,
}: {
  initial?: string | null
  onChange?: (value: string | null) => void
}) => {
  const [value, setValue] = useState<string | null>(initial)
  return (
    <TimeZoneSelect
      aria-label="Time zone"
      allowClear
      placeholder="Team default: Europe/Moscow (UTC+3)"
      value={value}
      onChange={(next) => {
        setValue(next)
        onChange?.(next)
      }}
    />
  )
}

const optionTexts = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)
const groupTexts = () =>
  Array.from(document.querySelectorAll('.ant-select-item-group')).map((o) => o.textContent)
const picker = () => screen.getByRole('combobox', { name: 'Time zone' })
const search = (query: string) => {
  fireEvent.mouseDown(picker())
  fireEvent.change(picker(), { target: { value: query } })
}

beforeEach(() => {
  // Only Date is faked: the offsets in the labels are November's, whatever day the suite runs.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(AT)
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('buildTimeZoneOptions (D-05, U2)', () => {
  const SERVER = ['Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow', 'UTC', 'Mars/Olympus']
  const INTL = new Set(['Europe/Kiev', 'Europe/Moscow'])
  const offered = (value: string | null, browser = 'Asia/Tokyo') =>
    buildTimeZoneOptions({ serverNames: SERVER, value, browser, supported: INTL, at: AT })
      .groups.flatMap((g) => g.options.map((o) => o.value))
      .sort()

  it('offers the server names Intl lists, plus UTC; Europe/Kyiv only as the field value; never Mars/Olympus', () => {
    expect(offered(null)).toEqual(['Europe/Kiev', 'Europe/Moscow', 'UTC'])
    expect(offered('Europe/Kyiv')).toEqual(['Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow', 'UTC'])
    expect(offered('Mars/Olympus')).toEqual(['Europe/Kiev', 'Europe/Moscow', 'UTC'])
    expect(offered('Asia/Tokyo')).toEqual(['Europe/Kiev', 'Europe/Moscow', 'UTC'])
  })

  it('adds the browser zone only when the server lists it', () => {
    expect(offered(null, 'Europe/Kyiv')).toEqual(['Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow', 'UTC'])
  })

  it('a name Intl lists but cannot format is never offered', () => {
    const names = buildTimeZoneOptions({ serverNames: SERVER, browser: '', supported: new Set(SERVER), at: AT })
      .groups.flatMap((g) => g.options.map((o) => o.value))
    expect(names.sort()).toEqual(['Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow', 'UTC'])
  })

  it('Your device comes first, then All time zones by offset, then name', () => {
    const { groups } = buildTimeZoneOptions({
      serverNames: ['UTC', 'Europe/Moscow', 'Asia/Kolkata', 'Europe/Minsk', 'America/New_York', 'Europe/Berlin'],
      browser: 'Europe/Moscow',
      supported: new Set(['Europe/Moscow', 'Asia/Kolkata', 'Europe/Minsk', 'America/New_York', 'Europe/Berlin']),
      at: AT,
    })
    expect(groups.map((g) => g.label)).toEqual(['Your device', 'All time zones'])
    expect(groups[0].options.map((o) => o.label)).toEqual(['Europe/Moscow (UTC+3)'])
    expect(groups[1].options.map((o) => o.label)).toEqual([
      'America/New_York (UTC-5)',
      'UTC (UTC+0)',
      'Europe/Berlin (UTC+1)',
      'Europe/Minsk (UTC+3)',
      'Asia/Kolkata (UTC+5:30)',
    ])
  })

  it('with the browser zone off the list there is no Your device group', () => {
    const { groups } = buildTimeZoneOptions({
      serverNames: ['UTC', 'Europe/Moscow'],
      browser: 'Asia/Tokyo',
      supported: new Set(['Europe/Moscow']),
      at: AT,
    })
    expect(groups.map((g) => g.label)).toEqual(['All time zones'])
  })

  it.each([
    ['new york', 'America/New_York'],
    ['kyiv', 'Europe/Kyiv'],
    ['yekat', 'Asia/Yekaterinburg'],
    ['+5:30', 'Asia/Kolkata'],
    ['utc+3', 'Europe/Moscow'],
    ['gmt+3', 'Europe/Moscow'],
    ['+3', 'Europe/Moscow'],
    ['  New York  ', 'America/New_York'],
    ['-5', 'America/New_York'],
  ])('the search %j finds %s', (query, name) => {
    const { groups } = buildTimeZoneOptions({
      serverNames: SEARCH_ZONES,
      browser: '',
      supported: new Set(SEARCH_ZONES),
      at: AT,
    })
    const matches = groups.flatMap((g) => g.options).filter((o) => matchZoneOption(query, o))
    expect(matches.map((o) => o.value)).toContain(name)
    expect(matches.map((o) => o.value)).not.toContain('Europe/Berlin')
  })

  describe('renamed cities stay searchable under either spelling (R1 WR-05)', () => {
    // The server accepts both spellings; a Chromium-class browser lists only the old one.
    const SERVER_BOTH = [
      'Europe/Kiev',
      'Europe/Kyiv',
      'Asia/Calcutta',
      'Asia/Kolkata',
      'Asia/Saigon',
      'Asia/Ho_Chi_Minh',
      'Europe/Berlin',
      'Europe/Moscow',
    ]
    const searchIn = (supported: string[], query: string) =>
      buildTimeZoneOptions({ serverNames: SERVER_BOTH, browser: '', supported: new Set(supported), at: AT })
        .groups.flatMap((g) => g.options)
        .filter((o) => matchZoneOption(query, o))
        .map((o) => o.value)
    const CHROMIUM = ['Europe/Kiev', 'Asia/Calcutta', 'Asia/Saigon', 'Europe/Berlin', 'Europe/Moscow']
    const FIREFOX = ['Europe/Kyiv', 'Asia/Kolkata', 'Asia/Ho_Chi_Minh', 'Europe/Berlin', 'Europe/Moscow']

    it.each([
      ['kyiv', 'Europe/Kiev'],
      ['kiev', 'Europe/Kiev'],
      ['kolkata', 'Asia/Calcutta'],
      ['ho chi minh', 'Asia/Saigon'],
    ])('a Chromium-like list: %j finds %s, and only it', (query, name) => {
      expect(searchIn(CHROMIUM, query)).toEqual([name])
    })

    it.each([
      ['kiev', 'Europe/Kyiv'],
      ['calcutta', 'Asia/Kolkata'],
      ['saigon', 'Asia/Ho_Chi_Minh'],
    ])('a Firefox-like list: %j finds %s, and only it', (query, name) => {
      expect(searchIn(FIREFOX, query)).toEqual([name])
    })

    it('the left-out spelling is never offered as a second option', () => {
      expect(searchIn(CHROMIUM, 'europe/')).toEqual(['Europe/Berlin', 'Europe/Kiev', 'Europe/Moscow'])
    })
  })
})

describe('TimeZoneSelect', () => {
  it('opens on the device group, then every offered zone, labelled with its offset', async () => {
    zoneList = listOf('Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow', 'UTC', 'Mars/Olympus')
    mockIntl(['Europe/Kiev', 'Europe/Moscow'], 'Europe/Moscow')
    render(<Harness />)
    expect(screen.getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
    fireEvent.mouseDown(picker())
    await waitFor(() => expect(optionTexts().length).toBeGreaterThan(0))
    expect(groupTexts()).toEqual(['Your device', 'All time zones'])
    expect(optionTexts()).toEqual(['Europe/Moscow (UTC+3)', 'UTC (UTC+0)', 'Europe/Kiev (UTC+2)'])
  })

  it('a saved Europe/Kyiv shows as the selected option in a browser whose list only has Europe/Kiev', () => {
    zoneList = listOf('Europe/Kiev', 'Europe/Kyiv', 'Europe/Moscow')
    mockIntl(['Europe/Kiev', 'Europe/Moscow'], 'Europe/Moscow')
    render(<Harness initial="Europe/Kyiv" />)
    expect(document.querySelector('.ant-select-content')).toHaveAttribute('title', 'Europe/Kyiv (UTC+2)')
  })

  it.each([
    ['new york', 'America/New_York (UTC-5)'],
    ['kyiv', 'Europe/Kyiv (UTC+2)'],
    ['yekat', 'Asia/Yekaterinburg (UTC+5)'],
    ['+5:30', 'Asia/Kolkata (UTC+5:30)'],
    ['utc+3', 'Europe/Moscow (UTC+3)'],
    ['gmt+3', 'Europe/Moscow (UTC+3)'],
  ])('typing %j offers %s', async (query, label) => {
    zoneList = listOf(...SEARCH_ZONES)
    mockIntl(SEARCH_ZONES, 'Asia/Tokyo')
    render(<Harness />)
    search(query)
    await waitFor(() => expect(optionTexts()).toContain(label))
    expect(optionTexts()).not.toContain('Europe/Berlin (UTC+1)')
  })

  it('a query with no match shows the no-match line with the query', async () => {
    zoneList = listOf(...SEARCH_ZONES)
    mockIntl(SEARCH_ZONES, 'Asia/Tokyo')
    render(<Harness />)
    search('zzz')
    expect(
      await screen.findByText('No time zone matches "zzz". Try a city, like Berlin, or an offset, like +3.'),
    ).toBeInTheDocument()
    expect(noZoneMatch('zzz')).toBe('No time zone matches "zzz". Try a city, like Berlin, or an offset, like +3.')
  })

  it('picking a zone calls onChange with its name; clearing calls onChange(null)', async () => {
    zoneList = listOf(...SEARCH_ZONES)
    mockIntl(SEARCH_ZONES, 'Asia/Tokyo')
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)
    search('yekat')
    await waitFor(() => expect(optionTexts()).toContain('Asia/Yekaterinburg (UTC+5)'))
    const option = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.textContent === 'Asia/Yekaterinburg (UTC+5)',
    )
    fireEvent.click(option as HTMLElement)
    expect(onChange).toHaveBeenLastCalledWith('Asia/Yekaterinburg')
    // AntD clears on the clear icon's mousedown.
    fireEvent.mouseDown(document.querySelector('.ant-select-clear') as HTMLElement)
    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(null))
    expect(screen.getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
  })

  it('while the list loads the Select is loading and still enabled', () => {
    zoneList = { isLoading: true, isError: false }
    mockIntl(SEARCH_ZONES, 'Europe/Moscow')
    render(<Harness />)
    expect(document.querySelector('.ant-select')).toHaveClass('ant-select-loading')
    expect(picker()).not.toBeDisabled()
  })

  it('when the list failed the Select is disabled and keeps its placeholder', () => {
    zoneList = { isLoading: false, isError: true }
    mockIntl(SEARCH_ZONES, 'Europe/Moscow')
    render(<Harness />)
    expect(picker()).toBeDisabled()
    expect(screen.getByText('Team default: Europe/Moscow (UTC+3)')).toBeInTheDocument()
  })
})

describe('TimeZoneNowLine', () => {
  it("says the time in the zone now, in 12px secondary text", () => {
    render(<TimeZoneNowLine zone="Asia/Kolkata" now={AT.getTime()} />)
    const line = screen.getByText("It's 22:30 there now.")
    expect(line).toHaveClass('ant-typography-secondary')
    expect(line).toHaveStyle({ fontSize: '12px' })
  })

  it('an unknown zone falls back to the browser zone, no throw', () => {
    mockIntl([], 'Europe/Moscow')
    render(<TimeZoneNowLine zone="Mars/Olympus" now={AT} />)
    expect(screen.getByText("It's 20:00 there now.")).toBeInTheDocument()
  })
})
