import './api/cacheTags'

export { refreshOccurrence } from './api/cacheTags'

// Meeting endpoints are generated from the OpenAPI schema (tag `meetings`, 07-06 onward); the rest
// of the UI reaches them only through this barrel. Run `npm run codegen` after changing a meeting
// route. The cache tags (Interaction Contract 2) live in `./api/cacheTags`: only successful writes
// invalidate, and nothing patches the cache optimistically.
export {
  useListMeetingsQuery,
  useGetMeetingQuery,
  useGetMeetingOccurrenceQuery,
  useCreateMeetingMutation,
  useUpdateMeetingMutation,
  useCancelMeetingMutation,
  usePutMeetingExceptionMutation,
  useDeleteMeetingExceptionMutation,
  useCreateMeetingNotesMutation,
  usePutMeetingRsvpMutation,
  useDeleteMeetingRsvpMutation,
  useGetMeetingPrefsQuery,
  usePutMeetingPrefsMutation,
  useGetCalendarFeedQuery,
  useCreateCalendarFeedMutation,
  useDeleteCalendarFeedMutation,
} from '@/shared/api'
export type {
  ExceptionPut,
  MeetingCreate,
  MeetingEditResult,
  MeetingOccurrence,
  MeetingOccurrenceDetail,
  MeetingPatch,
  MeetingPerson,
  MeetingSeries,
  NotesResult,
  OccurrenceAttendee,
  RsvpCounts as RsvpCountsData,
} from '@/shared/api'
export {
  AGENDA_DAYS,
  agendaRange,
  dayKeyOf,
  describeRepeat,
  FIRST_WEEK,
  formatDayKey,
  formatDuration,
  formatMeetingDate,
  formatMeetingTime,
  formatWeekLabel,
  isDayKey,
  isShownWeek,
  KIND_LABELS,
  LAST_WEEK,
  kindLabel,
  MEETING_DURATIONS,
  meetingTimeText,
  mondayOf,
  shiftDayKey,
  weekRange,
  zonedMidnight,
  type IsoRange,
  type MeetingTime,
  type MeetingTimeOptions,
  type RepeatSource,
} from './lib/formatMeetingTime'
export {
  isInProgress,
  isOffStatus,
  isPastOccurrence,
  isSafeCallUrl,
  JOIN_EARLY_MS,
} from './lib/meetingState'
export { JoinButton, KindTag, MeetingStatusTag, RsvpCounts } from './ui/MeetingTags'
