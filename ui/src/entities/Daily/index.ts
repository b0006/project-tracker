import './api/cacheTags'

export { invalidateDailyReads } from './api/cacheTags'

// Daily endpoints are generated from the OpenAPI schema (tag `daily`, 05.4-08); the rest of the UI
// reaches them only through this barrel. Run `npm run codegen` after changing a daily route.
export {
  useGetMyDailyQuery,
  usePutMyDailyMutation,
  useGetDailyDayQuery,
  useGetDailyHistoryQuery,
} from '@/shared/api'
export type {
  DailyPost,
  DailyPostTicket,
  DailyUser,
  DailyPut,
  MyDailyResponse,
  DailyDayPerson,
  DailyDayResponse,
  DailyHistoryResponse,
} from '@/shared/api'
export {
  formatDayShort,
  formatTeamTime,
  isAfterDueOnWeekday,
  isDay,
  isPastDue,
  isWeekday,
  MIN_DAY,
  shiftDay,
  teamToday,
  teamZoneLabel,
} from './lib/teamTime'
export { MINUTE_MS, useMinuteClock } from './lib/useMinuteClock'
export { DailyPostBody } from './ui/DailyPostBody'
export { DailyStatusLine } from './ui/DailyStatusLine'
