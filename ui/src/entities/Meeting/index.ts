// Meeting endpoints are generated from the OpenAPI schema (tag `meetings`, 07-06 onward); the rest
// of the UI reaches them only through this barrel. Run `npm run codegen` after changing a meeting
// route. The cache tags for the writes arrive with the first write UI (07-17); until then the
// generated `meetings` tag and the lists' refetch on focus and mount keep the reads fresh.
export {
  useListMeetingsQuery,
  useGetMeetingQuery,
  useGetMeetingOccurrenceQuery,
} from '@/shared/api'
export type {
  MeetingOccurrence,
  MeetingOccurrenceDetail,
  MeetingPerson,
  MeetingSeries,
  OccurrenceAttendee,
  RsvpCounts as RsvpCountsData,
} from '@/shared/api'
export {
  AGENDA_DAYS,
  agendaRange,
  dayKeyOf,
  describeRepeat,
  formatDayKey,
  formatDuration,
  formatMeetingDate,
  formatMeetingTime,
  formatWeekLabel,
  isDayKey,
  KIND_LABELS,
  kindLabel,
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
