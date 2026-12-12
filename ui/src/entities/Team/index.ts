import './api/cacheTags'

export type {
  TeamStatus,
  TeamPerson,
  TeamDaily,
  PersonDaily,
  TeamTicket,
  TeamAssignee,
  StuckTicket,
  DailyBlockerRef,
  CycleProgress,
  SpecProgressRow,
  MyWork,
  MyWorkGroup,
  MentionRow,
} from './model/types'
// Team endpoints are generated from the OpenAPI schema (tag `team`); the rest of the UI reaches
// them only through this barrel. Run `npm run codegen` after changing a team route.
export { useTeamStatusQuery, useSpecProgressQuery, useGetMyWorkQuery } from '@/shared/api'
export { StuckTag } from './ui/StuckTag'
export { DailyBlockerTag } from './ui/DailyBlockerTag'
export { StuckReasonTags } from './ui/StuckReasonTags'
export { showsAgeReason, blockerDayLabel, relativeDay } from './lib/stuckReasons'
export { daysWord, ticketsWord } from './lib/words'
export { CycleProgressCard } from './ui/CycleProgressCard'
// Moved to shared/lib (it has no Team knowledge); re-exported for the Team page panels.
export { progressFill } from '@/shared/lib/progressFill'
