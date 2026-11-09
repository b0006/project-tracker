import { useMemo } from 'react'
import { useListTimezonesQuery } from '@/shared/api'
import { browserZone, canFormatZone, offsetLabelMinutes, zoneOffsetLabel } from '@/shared/lib/timeZone'

/** One picker option: the IANA name as the value, `{name} (UTC{±h[:mm]})` as the label. */
export interface TimeZoneOption {
  value: string
  label: string
  /** Lower-cased: `"{name} {name with _ as space} utc{off} gmt{off} {off}"` (UI-SPEC Contract 3). */
  search: string
  /** The current UTC offset in minutes, for the sort and the device hint. */
  offsetMinutes: number
}

export interface TimeZoneGroup {
  label: string
  title: string
  options: TimeZoneOption[]
}

export const DEVICE_GROUP = 'Your device'
export const ALL_GROUP = 'All time zones'

/** `Intl.supportedValuesOf('timeZone')`, or `null` where the engine lacks it (old Safari). */
const supportedZones = (): ReadonlySet<string> | null => {
  if (typeof Intl.supportedValuesOf !== 'function') return null
  try {
    return new Set(Intl.supportedValuesOf('timeZone'))
  } catch {
    return null
  }
}

const toOption = (name: string, at: Date): TimeZoneOption => {
  const offsetLabel = zoneOffsetLabel(name, at)
  const off = offsetLabel.slice('UTC'.length)
  return {
    value: name,
    label: `${name} (${offsetLabel})`,
    search: `${name} ${name.replace(/_/g, ' ')} utc${off} gmt${off} ${off}`.toLowerCase(),
    offsetMinutes: offsetLabelMinutes(offsetLabel),
  }
}

/** The extra of a zone field whose list failed to load (UI-SPEC "Time zone picker"). Shared by
 * every zone field (Settings, registration, the Users page modal). */
export const ZONE_LIST_FAILED = "Couldn't load the time zones. Reload the page to pick one."

/** The no-match line, with the query as typed (UI-SPEC "Time zone picker"). */
export const noZoneMatch = (query: string): string =>
  `No time zone matches "${query}". Try a city, like Berlin, or an offset, like +3.`

/** The search rule: the option's search string contains the trimmed, lower-cased query. */
export const matchZoneOption = (input: string, option?: TimeZoneOption | TimeZoneGroup): boolean => {
  if (!option || !('search' in option)) return false
  return option.search.includes(input.trim().toLowerCase())
}

export interface BuildOptionsInput {
  /** The names the server accepts (`GET /meta/timezones`). */
  serverNames: readonly string[]
  /** The field's current value; offered even when this browser's list leaves it out. */
  value?: string | null
  /** The browser's resolved zone (`browserZone()`). */
  browser: string
  /** `Intl.supportedValuesOf('timeZone')`, or null to use the server list as it is. */
  supported: ReadonlySet<string> | null
  at: Date
}

/**
 * The picker's options (D-05, U2): the server's names this browser lists, plus the field's value,
 * the browser's zone and `UTC` when the server lists them (browser lists often leave out
 * `Europe/Kyiv` and `UTC`), each kept only when `Intl` can format it, so the picker never offers
 * a name the server would refuse or this browser cannot show. **Your device** (the browser's zone)
 * comes first, then **All time zones** by current offset, then name.
 */
export const buildTimeZoneOptions = ({
  serverNames,
  value,
  browser,
  supported,
  at,
}: BuildOptionsInput): { groups: TimeZoneGroup[]; byName: Map<string, TimeZoneOption> } => {
  const server = new Set(serverNames)
  const always = new Set([value, browser, 'UTC'].filter((n): n is string => !!n && server.has(n)))
  const names = serverNames.filter(
    (name) => (supported === null || supported.has(name) || always.has(name)) && canFormatZone(name),
  )
  const byName = new Map<string, TimeZoneOption>()
  for (const name of names) byName.set(name, toOption(name, at))
  const device = byName.get(browser)
  const rest = [...byName.values()]
    .filter((o) => o !== device)
    .sort((a, b) => a.offsetMinutes - b.offsetMinutes || a.value.localeCompare(b.value))
  const groups: TimeZoneGroup[] = []
  if (device) groups.push({ label: DEVICE_GROUP, title: DEVICE_GROUP, options: [device] })
  groups.push({ label: ALL_GROUP, title: ALL_GROUP, options: rest })
  return { groups, byName }
}

export interface TimeZoneOptions {
  groups: TimeZoneGroup[]
  loading: boolean
  failed: boolean
  /** The server's `TEAM_TZ` name, once the list has loaded. */
  teamTimezone: string | undefined
  /** The browser's zone when the picker offers it, else null. */
  deviceZone: string | null
  /** `{name} (UTC±h)` for an offered name, else the name itself. */
  labelOf: (name: string) => string
  /** The option for an offered name. */
  optionOf: (name: string) => TimeZoneOption | undefined
}

/** The zone list query plus the options rule, for `TimeZoneSelect` and the fields around it. */
export const useTimeZoneOptions = ({ value }: { value?: string | null } = {}): TimeZoneOptions => {
  const { data, isLoading, isError } = useListTimezonesQuery()
  const browser = browserZone()
  const zones = data?.zones
  const built = useMemo(
    () =>
      buildTimeZoneOptions({
        serverNames: (zones ?? []).map((z) => z.name),
        value,
        browser,
        supported: supportedZones(),
        at: new Date(),
      }),
    [zones, value, browser],
  )
  return {
    groups: zones ? built.groups : [],
    loading: isLoading,
    failed: isError && !data,
    teamTimezone: data?.team_timezone,
    deviceZone: built.byName.has(browser) ? browser : null,
    labelOf: (name) => built.byName.get(name)?.label ?? name,
    optionOf: (name) => built.byName.get(name),
  }
}
