import { trackerApi } from '@/shared/api'

// The generated meeting endpoints all use their OpenAPI tag ('meetings'). Every meeting endpoint's
// tags are overridden here (UI-SPEC Interaction Contract 2), so nothing provides 'meetings'; a new
// meeting endpoint must get its own entry below. Kept here, not in the generated file, which
// codegen overwrites:
// - the lists (`listMeetings`, Week, Agenda and the My work card) provide `Meetings`; a series
//   (`getMeeting`) provides `Meeting:{id}`; an occurrence (`getMeetingOccurrence`) provides
//   `Occurrence:{id}:{date}` and also its series' `Meeting:{id}`, so a series edit or cancel
//   refreshes an open occurrence Drawer without knowing which dates are cached;
// - only a successful write invalidates (`result ?`): a refused one (`stale_meeting`,
//   `occurrence_past`, `invalid_rsvp`, ...) changed nothing. No optimistic patches anywhere: the
//   RSVP control shows its pending choice in component state instead (U13);
// - an answer (`putMeetingRsvp`, `deleteMeetingRsvp`) invalidates `Meetings` (the counts on every
//   row) and its `Occurrence`; the reminder switches invalidate `MeetingPrefs` and `auth` (the
//   switches are also on `/auth/me`); the feed writes invalidate `CalendarFeed`;
// - **Create notes** writes a Docs page: it also invalidates that page (`Doc`, id = its path) and,
//   when the page is new, the Docs tree (`DocTree`), so Docs shows it at once (R1 IN-05).
type Tag =
  | 'Meetings'
  | 'MeetingPrefs'
  | 'CalendarFeed'
  | 'auth'
  | 'DocTree'
  | { type: 'Meeting'; id: number }
  | { type: 'Occurrence'; id: string }
  | { type: 'Doc'; id: string }

const meeting = (meetingId: number): Tag => ({ type: 'Meeting', id: meetingId })
const occurrence = (meetingId: number, occurrenceDate: string): Tag => ({
  type: 'Occurrence',
  id: `${meetingId}:${occurrenceDate}`,
})

interface OccurrenceArg {
  meetingId: number
  occurrenceDate: string
}

/** The tags of one occurrence's write: the lists, its series and itself. */
const occurrenceWrite = (result: unknown, _error: unknown, arg: OccurrenceArg): Tag[] =>
  result ? ['Meetings', meeting(arg.meetingId), occurrence(arg.meetingId, arg.occurrenceDate)] : []

/** The tags of an answer: the lists (counts) and the occurrence (Who's coming, Your answer). */
const answerWrite = (result: unknown, _error: unknown, arg: OccurrenceArg): Tag[] =>
  result ? ['Meetings', occurrence(arg.meetingId, arg.occurrenceDate)] : []

trackerApi.enhanceEndpoints({
  endpoints: {
    listMeetings: { providesTags: ['Meetings'] },
    getMeeting: { providesTags: (_result, _error, arg) => [meeting(arg.meetingId)] },
    getMeetingOccurrence: {
      providesTags: (_result, _error, arg) => [
        occurrence(arg.meetingId, arg.occurrenceDate),
        meeting(arg.meetingId),
      ],
    },
    getMeetingPrefs: { providesTags: ['MeetingPrefs'] },
    getCalendarFeed: { providesTags: ['CalendarFeed'] },

    createMeeting: { invalidatesTags: (result) => (result ? ['Meetings'] : []) },
    updateMeeting: {
      invalidatesTags: (result, _error, arg) => (result ? ['Meetings', meeting(arg.meetingId)] : []),
    },
    cancelMeeting: {
      invalidatesTags: (result, _error, arg) => (result ? ['Meetings', meeting(arg.meetingId)] : []),
    },
    putMeetingException: { invalidatesTags: occurrenceWrite },
    deleteMeetingException: { invalidatesTags: occurrenceWrite },
    createMeetingNotes: {
      invalidatesTags: (result, error, arg) =>
        result
          ? [
              ...occurrenceWrite(result, error, arg),
              { type: 'Doc', id: result.notes_path },
              ...(result.created ? (['DocTree'] as Tag[]) : []),
            ]
          : [],
    },
    putMeetingRsvp: { invalidatesTags: answerWrite },
    deleteMeetingRsvp: { invalidatesTags: answerWrite },
    putMeetingPrefs: { invalidatesTags: (result) => (result ? ['MeetingPrefs', 'auth'] : []) },
    createCalendarFeed: { invalidatesTags: (result) => (result ? ['CalendarFeed'] : []) },
    // `DELETE /calendar/feed` answers 204 with no body, so a success has a null `result`: the
    // error is what tells a refused revoke apart here.
    deleteCalendarFeed: { invalidatesTags: (_result, error) => (error ? [] : ['CalendarFeed']) },
  },
})

/**
 * Refetch one occurrence (and the lists) after a write the server refused because the schedule
 * moved under the lead (`occurrence_past`, `meeting_cancelled`, `unknown_occurrence`): a refused
 * write invalidates nothing on its own.
 */
export const refreshOccurrence = (meetingId: number, occurrenceDate: string) =>
  trackerApi.util.invalidateTags([
    'Meetings',
    meeting(meetingId),
    occurrence(meetingId, occurrenceDate),
  ])
