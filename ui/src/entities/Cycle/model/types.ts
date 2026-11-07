// Entity names for the generated cycle types (`npm run codegen` owns the shapes; never edit them
// by hand). The UI reads every cycle field from these, so a schema change shows up as a type error.
export type {
  CycleResponse as Cycle,
  CycleCounts,
  CycleDetailResponse as CycleDetail,
  CycleHistoryResponse as CycleHistory,
  CycleHistoryRow,
  PlanResponse as PlanResult,
  PlanItem,
  PlanRequest,
  CloseCycleResponse as CloseCycleResult,
  TicketResponse as CycleTicket,
} from '@/shared/api'

/** `CycleResponse.status` is a plain string in the schema; these are the values the API sends. */
export type CycleStatus = 'planned' | 'active' | 'closed'
