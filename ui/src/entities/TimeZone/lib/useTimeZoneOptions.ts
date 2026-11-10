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

/**
 * `Intl.supportedValuesOf('timeZone')`. Every engine the app runs on has it: the `shortOffset`
 * labels the picker needs came later still (R1 IN-01).
 */
const supportedZones = (): ReadonlySet<string> => new Set(Intl.supportedValuesOf('timeZone'))

/**
 * Renamed zones, current ↔ old spelling. Chromium-class ICU lists only the old one (`Europe/Kiev`,
 * `Asia/Calcutta`), Firefox the new; the server accepts both. Used only for search, where `Intl`
 * does not say which listed name a left-out one stands for (R1 WR-05).
 */
const RENAMED: readonly (readonly [string, string])[] = [
  ['Europe/Kyiv', 'Europe/Kiev'],
  ['Asia/Kolkata', 'Asia/Calcutta'],
  ['Asia/Ho_Chi_Minh', 'Asia/Saigon'],
  ['Asia/Kathmandu', 'Asia/Katmandu'],
  ['Asia/Yangon', 'Asia/Rangoon'],
  ['America/Nuuk', 'America/Godthab'],
  ['Atlantic/Faroe', 'Atlantic/Faeroe'],
  ['Africa/Asmara', 'Africa/Asmera'],
  ['Pacific/Chuuk', 'Pacific/Truk'],
  ['Pacific/Pohnpei', 'Pacific/Ponape'],
  ['Pacific/Kanton', 'Pacific/Enderbury'],
  ['America/Argentina/Buenos_Aires', 'America/Buenos_Aires'],
  ['America/Indiana/Indianapolis', 'America/Indianapolis'],
]

/** The listed name `Intl` resolves `name` to (`Europe/Kyiv` → `Europe/Kiev` in Chromium). */
const resolvedName = (name: string): string | undefined => {
  try {
    return new Intl.DateTimeFormat('en-US', { timeZone: name }).resolvedOptions().timeZone
  } catch {
    return undefined
  }
}

/** The search words of a zone name: as written and with `_` as a space. */
const nameWords = (name: string): string => `${name} ${name.replace(/_/g, ' ')}`

const toOption = (name: string, at: Date, aliases: readonly string[] = []): TimeZoneOption => {
  const offsetLabel = zoneOffsetLabel(name, at)
  const off = offsetLabel.slice('UTC'.length)
  const words = [name, ...aliases].map(nameWords).join(' ')
  return {
    value: name,
    label: `${name} (${offsetLabel})`,
    search: `${words} utc${off} gmt${off} ${off}`.toLowerCase(),
    offsetMinutes: offsetLabelMinutes(offsetLabel),
  }
}

/**
 * The server's other spellings of each offered name (R1 WR-05): a name the picker leaves out
 * because this browser lists it under another spelling is searchable through that option, so
 * `kyiv` finds `Europe/Kiev` and `kolkata` finds `Asia/Calcutta`.
 */
const aliasesOf = (serverNames: readonly string[], offered: ReadonlySet<string>): Map<string, string[]> => {
  const partner = new Map<string, string>()
  for (const [a, b] of RENAMED) {
    partner.set(a, b)
    partner.set(b, a)
  }
  const aliases = new Map<string, string[]>()
  for (const name of serverNames) {
    if (offered.has(name)) continue
    const resolved = resolvedName(name)
    if (resolved === undefined) continue
    const pair = partner.get(name)
    const target =
      resolved !== name && offered.has(resolved) ? resolved : pair !== undefined && offered.has(pair) ? pair : null
    if (target !== null) aliases.set(target, [...(aliases.get(target) ?? []), name])
  }
  return aliases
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
  /** `Intl.supportedValuesOf('timeZone')`. */
  supported: ReadonlySet<string>
  at: Date
}

/**
 * The picker's options (D-05, U2): the server's names this browser lists, plus the field's value,
 * the browser's zone and `UTC` when the server lists them (browser lists often leave out
 * `Europe/Kyiv` and `UTC`), each kept only when `Intl` can format it, so the picker never offers
 * a name the server would refuse or this browser cannot show. A left-out name stays searchable
 * through the option this browser lists it as (`kyiv` finds `Europe/Kiev`). **Your device** (the
 * browser's zone) comes first, then **All time zones** by current offset, then name.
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
    (name) => (supported.has(name) || always.has(name)) && canFormatZone(name),
  )
  const aliases = aliasesOf(serverNames, new Set(names))
  const byName = new Map<string, TimeZoneOption>()
  for (const name of names) byName.set(name, toOption(name, at, aliases.get(name)))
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
