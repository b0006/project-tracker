import { KIND_LABELS, MEETING_DURATIONS, type MeetingCreate } from '@/entities/Meeting'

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

export const KIND_OPTIONS = Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label }))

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

/** The copy of the client checks (UI-SPEC "Meeting form"). */
export const COPY = {
  titleRequired: 'Give the meeting a title.',
  titleTooLong: 'Give the meeting a title of up to 120 characters.',
  dateRequired: 'Pick a date.',
  timeRequired: 'Pick a start time.',
  tzRequired: 'Pick a time zone.',
  durationRange: 'Use 5 to 480 minutes.',
  untilBeforeStart: "The end date can't be before the first meeting.",
  peopleRequired: 'Pick at least one person.',
  peopleTooMany: 'Pick at most 50 people.',
  callUrl: 'Use a link that starts with https://, up to 500 characters.',
  agendaTooLong: 'The agenda can have up to 10,000 characters.',
  pastRepeat: 'That date has passed. The first meeting will be the next one after today.',
  pastOnce: "That time has passed. Attendees won't get reminders.",
} as const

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

export const isRepeat = (recurrence: string): boolean =>
  recurrence === 'weekly' || recurrence === 'biweekly'

/** True for an `https://` link of at most 500 characters with no whitespace (the server's rule). */
export const isCallUrl = (url: string): boolean =>
  url.length <= CALL_URL_MAX && /^https:\/\/[^\s/?#]+/.test(url) && !/\s/.test(url)

/**
 * The client checks (D-10), one line per field: title 1–120 after trimming, a date, a start time
 * and a zone, a length of 5–480 minutes, an end on or after the first date, 1–50 people for
 * Selected, an `https://` call link up to 500 characters and an agenda up to 10,000.
 */
export const validateMeeting = (v: MeetingFormValues): MeetingFieldErrors => {
  const errors: MeetingFieldErrors = {}
  const title = v.title.trim()
  if (!title) errors.title = COPY.titleRequired
  else if (title.length > TITLE_MAX) errors.title = COPY.titleTooLong
  if (!v.date || !DATE_RE.test(v.date)) errors.date = COPY.dateRequired
  if (!v.time || !TIME_RE.test(v.time)) errors.time = COPY.timeRequired
  if (!v.tz) errors.tz = COPY.tzRequired
  const minutes = durationOf(v)
  if (
    minutes === null ||
    !Number.isInteger(minutes) ||
    minutes < DURATION_MIN ||
    minutes > DURATION_MAX
  ) {
    errors[v.duration === 'custom' ? 'custom_min' : 'duration'] = COPY.durationRange
  }
  if (isRepeat(v.recurrence) && v.until_date && DATE_RE.test(v.date) && v.until_date < v.date) {
    errors.until_date = COPY.untilBeforeStart
  }
  if (v.audience === 'selected') {
    if (v.attendee_ids.length === 0) errors.attendee_ids = COPY.peopleRequired
    else if (v.attendee_ids.length > ATTENDEES_MAX) errors.attendee_ids = COPY.peopleTooMany
  }
  const url = v.call_url.trim()
  if (url && !isCallUrl(url)) errors.call_url = COPY.callUrl
  if (v.agenda_md.length > AGENDA_MAX) errors.agenda_md = COPY.agendaTooLong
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
