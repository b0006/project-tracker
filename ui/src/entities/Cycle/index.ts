import './api/cacheTags'

export type {
  Cycle,
  CycleCounts,
  CycleDetail,
  CycleHistory,
  CycleHistoryRow,
  CycleStatus,
  CycleTicket,
  PlanResult,
  PlanItem,
  PlanRequest,
  CloseCycleResult,
} from './model/types'
// Cycle endpoints are generated from the OpenAPI schema (tag `cycles`); the rest of the UI reaches
// them only through this barrel. Run `npm run codegen` after changing a cycle route.
export {
  useListCyclesQuery,
  useGetCycleQuery,
  useCycleHistoryQuery,
  useCycleUnassignedQuery,
  usePlanCycleMutation,
  useCloseCycleMutation,
  useTakeTicketMutation,
} from '@/shared/api'
export { formatCycleRange, formatCycleDate } from './lib/formatCycleRange'
export { useCycleLabels } from './lib/useCycleLabels'
export { weekJoinNote } from './lib/weekJoinNote'
export { parseCycleRef } from './lib/parseCycleRef'
export { planSkipReasonCopy } from './lib/planSkipReasonCopy'
