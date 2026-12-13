import {
  dayKeyOf,
  formatDayKey,
  formatMeetingTime,
  isDayKey,
  kindLabel,
  KIND_LABELS,
  MEETING_DURATIONS,
  shiftDayKey,
  type MeetingCreate,
  type MeetingPatch,
  type MeetingSeries,
} from '@/entities/Meeting'
import type { Language } from '@/shared/const/languages'
import { codePointLength } from '@/shared/lib/codePoints'
import { counted, translate } from '@/shared/lib/i18n'
import { wallParts, wallToUtc, zoneLabel } from '@/shared/lib/timeZone'

/**
 * The lead's meeting form model (D-10, D-17; UI-SPEC "Meeting form", Interaction Contract 6).
 * Pure: the values the form holds, the client checks that mirror the server's (the server checks
 * them all again) and the request bodies. The date, time and zone go to the server as typed
 * (`start_local` + `tz`); nothing here converts the lead's wall time to UTC for a write.
 */

export type Recurrence = 'once' | 'weekly' | 'biweekly'
export type Audience = 'team' | 'selected'
/** A preset length in minutes, or `custom` (the InputNumber holds the minutes). */
export type DurationChoice = number | 'custom'

export interface MeetingFormValues {
  title: string
  kind: string
  /** `YYYY-MM-DD` (native date input), `''` until picked. */
  date: string
  /** `HH:mm` (native time input), `''` until picked. */
  time: string
  tz: string | null
  duration: DurationChoice
  /** The minutes when `duration` is `custom`. */
  custom_min: number | null
  recurrence: Recurrence
  /** The inclusive last date of a repeat, `''` for none. */
  until_date: string
  audience: Audience
  attendee_ids: number[]
  call_url: string
  agenda_md: string
  doc_path: string | null
}

export type MeetingFieldErrors = Partial<Record<keyof MeetingFormValues, string>>

export const TITLE_MAX = 120
export const AGENDA_MAX = 10_000
/** The agenda counter shows from here on (UI-SPEC "Agenda"). */
export const AGENDA_COUNTER_FROM = 9_000
export const CALL_URL_MAX = 500
export const ATTENDEES_MAX = 50
export const DURATION_MIN = 5
export const DURATION_MAX = 480

/** The form's Duration options: 15 min … 1 h 30 min (the Select adds Custom…). */
export const DURATION_PRESETS = MEETING_DURATIONS

/** The Type select's options, labelled in the reader's language (the values are the server's). */
export const kindOptions = (language: Language = 'en') =>
  Object.keys(KIND_LABELS).map((value) => ({ value, label: kindLabel(value, language) }))

/** The usual length, repeat and (1:1) audience of each type (U22, team process doc §5.4). */
export interface TypePreset {
  duration: number
  recurrence: Recurrence
  /** `selected` with the lead prefilled (a 1:1); the others are for the whole team. */
  audience: Audience
}

export const TYPE_PRESETS: Readonly<Record<string, TypePreset>> = {
  sync: { duration: 60, recurrence: 'weekly', audience: 'team' },
  retro: { duration: 90, recurrence: 'biweekly', audience: 'team' },
  demo: { duration: 60, recurrence: 'once', audience: 'team' },
  rehearsal: { duration: 60, recurrence: 'once', audience: 'team' },
  one_on_one: { duration: 15, recurrence: 'once', audience: 'selected' },
  intro: { duration: 30, recurrence: 'once', audience: 'team' },
  other: { duration: 60, recurrence: 'once', audience: 'team' },
}

// The client checks share the `meetings.*` dictionary lines with the form (13-09): the English
// strings are exactly the old literals, and `ru` reads Russian.
const titleError = (language: Language, title: string): string | undefined => {
  if (!title) return translate(language, 'meetings.titleRequired')
  if (codePointLength(title) > TITLE_MAX) return translate(language, 'meetings.titleTooLong')
  if (hasHiddenCharacter(title)) return translate(language, 'meetings.titleHidden')
  return undefined
}

/** The create defaults (Contract 6): Sync, the lead's zone, 1 h, Weekly, Whole team. */
export const createDefaults = (tz: string | null): MeetingFormValues => ({
  title: '',
  kind: 'sync',
  date: '',
  time: '',
  tz,
  duration: 60,
  custom_min: null,
  recurrence: 'weekly',
  until_date: '',
  audience: 'team',
  attendee_ids: [],
  call_url: '',
  agenda_md: '',
  doc_path: null,
})

/** The meeting's length in minutes (`null` for an empty Custom field). */
export const durationOf = (v: Pick<MeetingFormValues, 'duration' | 'custom_min'>): number | null =>
  v.duration === 'custom' ? v.custom_min : v.duration

/** The Duration field for a stored length: a preset, else Custom with the minutes. */
export const durationFields = (
  minutes: number,
): Pick<MeetingFormValues, 'duration' | 'custom_min'> =>
  DURATION_PRESETS.includes(minutes)
    ? { duration: minutes, custom_min: null }
    : { duration: 'custom', custom_min: minutes }

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/
const TIME_RE = /^\d{2}:\d{2}$/

/**
 * The server's title rule (R3 WR-05, `meeting_service._title`): a control or separator character
 * (a tab, a newline, U+2028/U+2029), a lone surrogate, or one of the hidden characters it refuses:
 * the bidi controls (U+061C, U+200E/U+200F, U+202A..U+202E, U+2066..U+2069), the zero-width space
 * U+200B, the word joiners U+2060..U+2064 and the BOM U+FEFF. The zero-width joiner and
 * non-joiner, the flag tag characters and the soft hyphen are allowed.
 */
const HIDDEN_IN_TITLE =
  /[\p{Cc}\p{Cs}\p{Zl}\p{Zp}\u061c\u200b\u200e\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]/u

/** True when a title holds a character the server refuses as hidden (`reason: characters`). */
export const hasHiddenCharacter = (title: string): boolean => HIDDEN_IN_TITLE.test(title)

export const isRepeat = (recurrence: string): boolean =>
  recurrence === 'weekly' || recurrence === 'biweekly'

/** True for an `https://` link of at most 500 characters with no whitespace (the server's rule). */
export const isCallUrl = (url: string): boolean =>
  codePointLength(url) <= CALL_URL_MAX && /^https:\/\/[^\s/?#]+/.test(url) && !/\s/.test(url)

/**
 * The client checks (D-10), one line per field: title 1–120 after trimming with no hidden
 * character (R3 WR-05), a date, a start time
 * and a zone, a length of 5–480 minutes, an end on or after the first date, 1–50 people for
 * Selected, an `https://` call link up to 500 characters and an agenda up to 10,000. Lengths are
 * code points, as the server counts them (R1 IN-05).
 */
export const validateMeeting = (v: MeetingFormValues, language: Language = 'en'): MeetingFieldErrors => {
  const errors: MeetingFieldErrors = {}
  const titleErrorText = titleError(language, v.title.trim())
  if (titleErrorText) errors.title = titleErrorText
  if (!v.date || !DATE_RE.test(v.date)) errors.date = translate(language, 'meetings.dateRequired')
  if (!v.time || !TIME_RE.test(v.time)) errors.time = translate(language, 'meetings.timeRequired')
  if (!v.tz) errors.tz = translate(language, 'meetings.zoneRequired')
  const minutes = durationOf(v)
  if (
    minutes === null ||
    !Number.isInteger(minutes) ||
    minutes < DURATION_MIN ||
    minutes > DURATION_MAX
  ) {
    errors[v.duration === 'custom' ? 'custom_min' : 'duration'] = translate(
      language,
      'meetings.durationRange',
    )
  }
  if (isRepeat(v.recurrence) && v.until_date && DATE_RE.test(v.date) && v.until_date < v.date) {
    errors.until_date = translate(language, 'meetings.untilBeforeStart')
  }
  if (v.audience === 'selected') {
    if (v.attendee_ids.length === 0) errors.attendee_ids = translate(language, 'meetings.peopleRequired')
    else if (v.attendee_ids.length > ATTENDEES_MAX)
      errors.attendee_ids = translate(language, 'meetings.peopleTooMany')
  }
  const url = v.call_url.trim()
  if (url && !isCallUrl(url)) errors.call_url = translate(language, 'meetings.callUrlInvalid')
  if (codePointLength(v.agenda_md) > AGENDA_MAX)
    errors.agenda_md = translate(language, 'meetings.agendaTooLong')
  return errors
}

/** `YYYY-MM-DDTHH:mm`, the wall time the server stores in the meeting's zone. */
export const startLocalOf = (v: Pick<MeetingFormValues, 'date' | 'time'>): string => `${v.date}T${v.time}`

/**
 * The `POST /meetings` body: the required fields always, `until_date` only for a repeat with an
 * end, `attendee_ids` only for Selected people, and the optional fields only when set.
 */
export const toCreateBody = (v: MeetingFormValues): MeetingCreate => {
  const body: MeetingCreate = {
    title: v.title.trim(),
    kind: v.kind,
    tz: v.tz,
    start_local: startLocalOf(v),
    duration_min: durationOf(v),
    recurrence: v.recurrence,
    audience: v.audience,
  }
  if (isRepeat(v.recurrence) && v.until_date) body.until_date = v.until_date
  if (v.audience === 'selected') body.attendee_ids = [...v.attendee_ids].sort((a, b) => a - b)
  const url = v.call_url.trim()
  if (url) body.call_url = url
  if (v.agenda_md.trim()) body.agenda_md = v.agenda_md
  if (v.doc_path) body.doc_path = v.doc_path
  return body
}

/**
 * The fields a type preset fills (U22), for the fields the lead has not touched since opening
 * (`touched` holds the form names the lead changed). The audience follows the preset too while
 * untouched: a 1:1 is Selected people with the lead prefilled, every other type the whole team.
 */
export const presetValues = (
  kind: string,
  touched: ReadonlySet<string>,
  leadId: number | undefined,
): Partial<MeetingFormValues> => {
  const preset = TYPE_PRESETS[kind]
  if (!preset) return {}
  const next: Partial<MeetingFormValues> = {}
  if (!touched.has('duration') && !touched.has('custom_min')) {
    next.duration = preset.duration
    next.custom_min = null
  }
  if (!touched.has('recurrence')) next.recurrence = preset.recurrence
  if (!touched.has('audience') && !touched.has('attendee_ids')) {
    next.audience = preset.audience
    next.attendee_ids = preset.audience === 'selected' && leadId !== undefined ? [leadId] : []
  }
  return next
}

/** The form values of a loaded series (edit mode). */
export const formValuesOf = (series: MeetingSeries): MeetingFormValues => ({
  title: series.title,
  kind: series.kind,
  date: series.start_local.slice(0, 10),
  time: series.start_local.slice(11, 16),
  tz: series.tz,
  ...durationFields(series.duration_min),
  recurrence: (isRepeat(series.recurrence) ? series.recurrence : 'once') as Recurrence,
  until_date: series.until_date ?? '',
  audience: series.audience === 'selected' ? 'selected' : 'team',
  attendee_ids: series.audience === 'selected' ? series.attendees.map((a) => a.id) : [],
  call_url: series.call_url ?? '',
  agenda_md: series.agenda_md,
  doc_path: series.doc_path,
})

const sortedIds = (ids: readonly number[]) => [...ids].sort((a, b) => a - b)
const sameIds = (a: readonly number[], b: readonly number[]) =>
  JSON.stringify(sortedIds(a)) === JSON.stringify(sortedIds(b))

/**
 * The `PATCH /meetings/{id}` body (D-10, 07-07): only the fields that differ from the loaded
 * series, plus its `revision`; `{}` when nothing changed. Switching to Once over a stored end date
 * sends `until_date: null` in the same body (the server re-checks the end with the rule); cleared
 * optional fields send `null` (the agenda `''`).
 */
export const toPatchBody = (v: MeetingFormValues, loaded: MeetingSeries): MeetingPatch => {
  const base = formValuesOf(loaded)
  const body: MeetingPatch = {}
  const title = v.title.trim()
  if (title !== loaded.title) body.title = title
  if (v.kind !== loaded.kind) body.kind = v.kind
  if (v.date !== base.date || v.time !== base.time) body.start_local = startLocalOf(v)
  if (v.tz !== loaded.tz) body.tz = v.tz
  const minutes = durationOf(v)
  if (minutes !== loaded.duration_min) body.duration_min = minutes
  if (v.recurrence !== base.recurrence) body.recurrence = v.recurrence
  const until = isRepeat(v.recurrence) && v.until_date ? v.until_date : null
  if (until !== (loaded.until_date ?? null)) body.until_date = until
  if (v.audience !== base.audience) {
    body.audience = v.audience
    if (v.audience === 'selected') body.attendee_ids = sortedIds(v.attendee_ids)
  } else if (v.audience === 'selected' && !sameIds(v.attendee_ids, base.attendee_ids)) {
    body.attendee_ids = sortedIds(v.attendee_ids)
  }
  const url = v.call_url.trim() || null
  if (url !== (loaded.call_url ?? null)) body.call_url = url
  if (v.agenda_md !== loaded.agenda_md) body.agenda_md = v.agenda_md
  const doc = v.doc_path || null
  if (doc !== (loaded.doc_path ?? null)) body.doc_path = doc
  if (Object.keys(body).length === 0) return body
  return { ...body, revision: loaded.revision }
}

/** True once the date, start time, zone or repeat differs from the loaded series (D-12, U25). */
export const rekeyChanged = (v: MeetingFormValues, loaded: MeetingSeries): boolean => {
  const base = formValuesOf(loaded)
  return (
    v.date !== base.date ||
    v.time !== base.time ||
    (v.tz ?? null) !== loaded.tz ||
    v.recurrence !== base.recurrence
  )
}

/** The fields whose change sends attendees a notice about the new time (07-11 `_TIME_FIELDS`). */
export const TIME_FIELDS = ['start_local', 'tz', 'recurrence'] as const

/**
 * The info toast after an edit that re-keyed occurrences (U25): the hidden answers and one-off
 * changes, zero parts left out; `null` when nothing was hidden.
 */
export const orphanedNotice = (
  orphaned: { rsvps: number; exceptions: number },
  language: Language = 'en',
): string | null => {
  const parts: string[] = []
  if (orphaned.rsvps > 0)
    parts.push(
      counted(orphaned.rsvps, language, {
        one: 'answer',
        ruOne: 'ответ',
        ruFew: 'ответа',
        ruMany: 'ответов',
      }),
    )
  if (orphaned.exceptions > 0)
    parts.push(
      counted(orphaned.exceptions, language, {
        one: 'one-off change',
        ruOne: 'разовое изменение',
        ruFew: 'разовых изменения',
        ruMany: 'разовых изменений',
      }),
    )
  if (parts.length === 0) return null
  const joined = parts.join(translate(language, 'meetings.andJoin'))
  return orphaned.rsvps + orphaned.exceptions === 1
    ? translate(language, 'meetings.orphanedSingle', { parts: joined })
    : translate(language, 'meetings.orphanedMulti', { parts: joined })
}

const DAY_MS = 86_400_000

/** The date-in-the-past warning under Date (a warning, never an error), or null. */
export const pastWarning = (
  v: MeetingFormValues,
  now: number,
  language: Language = 'en',
): string | null => {
  if (!isDayKey(v.date) || !v.tz) return null
  if (isRepeat(v.recurrence))
    return v.date < dayKeyOf(now, v.tz) ? translate(language, 'meetings.pastRepeat') : null
  const at = wallToUtc(v.date, v.time, v.tz)
  return at !== null && Date.parse(at) < now ? translate(language, 'meetings.pastOnce') : null
}

/**
 * The preview line (D-17, U24), client-side from the form values: the rule in the meeting's zone
 * and the next two dates still ahead there (`date + k·7` or `k·14` days, stopping at Ends):
 * `Every Thu 20:00 MSK · next: Thu 12 Nov, Thu 19 Nov`, `Every 2 weeks on Thu 20:00 MSK · …`,
 * `Once · Thu 12 Nov 20:00 MSK`, `… · until Thu 17 Dec`, `… · next: Thu 12 Nov (last one)`, and
 * `… · until Thu 1 Oct (ended)` once the last date is behind it. A date whose time has passed
 * today is not next. When
 * the lead's wall clock differs (the time display rule), a second sentence `For you: Thu 22:00.`
 * A one-off shows the instant the server will store (a spring-forward 02:30 reads 03:30, A1).
 */
export const previewLine = (
  v: MeetingFormValues,
  { leadZone, now }: { leadZone: string | null | undefined; now: number },
  language: Language = 'en',
): string => {
  const first = isDayKey(v.date) && v.tz ? wallToUtc(v.date, v.time, v.tz) : null
  if (first === null || !v.tz) return translate(language, 'meetings.pickDateAndTime')
  const tz = v.tz
  const year = wallParts(now, tz, language).year
  const day = (key: string) => formatDayKey(key, year, language)
  let main: string
  let at = Date.parse(first)
  if (!isRepeat(v.recurrence)) {
    const w = wallParts(at, tz, language)
    main = translate(language, 'meetings.previewOnceLine', {
      day: day(w.date),
      time: w.time,
      label: zoneLabel(tz, at),
    })
  } else {
    const step = v.recurrence === 'weekly' ? 7 : 14
    const today = dayKeyOf(now, tz)
    const behind = Math.round((Date.parse(today) - Date.parse(v.date)) / DAY_MS)
    let k = behind > 0 ? Math.ceil(behind / step) : 0
    // Today's occurrence whose time has already passed is not "next" (R1 IN-03).
    const startOf = (key: string) => wallToUtc(key, v.time, tz)
    const firstAt = startOf(shiftDayKey(v.date, k * step))
    if (firstAt !== null && Date.parse(firstAt) <= now) k += 1
    const until = isDayKey(v.until_date) ? v.until_date : null
    const next: string[] = []
    for (let i = 0; i < 2; i += 1) {
      const key = shiftDayKey(v.date, (k + i) * step)
      if (until !== null && key > until) break
      next.push(key)
    }
    const nextAt = next.length > 0 ? wallToUtc(next[0], v.time, tz) : null
    if (nextAt !== null) at = Date.parse(nextAt)
    const weekday = formatDayKey(v.date, undefined, language).slice(0, 3)
    const where = `${weekday} ${v.time} ${zoneLabel(tz, at)}`
    const parts = [
      v.recurrence === 'weekly'
        ? translate(language, 'meetings.previewWeekly', { where })
        : translate(language, 'meetings.previewBiweekly', { where }),
    ]
    if (next.length === 2)
      parts.push(translate(language, 'meetings.previewNext', { dates: `${day(next[0])}, ${day(next[1])}` }))
    if (next.length === 1)
      parts.push(
        `${translate(language, 'meetings.previewNext', { dates: day(next[0]) })} ${translate(
          language,
          'meetings.previewLastOne',
        )}`,
      )
    // A series whose last date is behind it says so (R1 IN-03); an Ends before the first date is
    // the field's error, not a series that ended (R2 IN-05).
    if (until !== null && next.length === 0) {
      parts.push(
        until >= v.date
          ? translate(language, 'meetings.previewEnded', { day: day(until) })
          : translate(language, 'meetings.untilWord', { day: day(until) }),
      )
    }
    if (until !== null && next.length === 2)
      parts.push(translate(language, 'meetings.untilWord', { day: day(until) }))
    main = parts.join(' · ')
  }
  const mine = formatMeetingTime(new Date(at).toISOString(), { viewerZone: leadZone, organizerZone: tz }, language)
  return mine.hint ? translate(language, 'meetings.previewForYou', { main, when: mine.when }) : main
}
