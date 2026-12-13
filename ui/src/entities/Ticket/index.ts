export type {
  Ticket,
  TicketDocLink,
  TicketPhaseRef,
  TicketTzItem,
  TicketReadiness,
  DependencyRef,
  TicketDependencies,
  DependencyTreeNode,
  // The server's tree answer; the name `DependencyTree` is the component's (below).
  DependencyTree as DependencyTreeAnswer,
  TicketArea,
  TicketStatus,
  TicketPriority,
  TicketType,
  TicketView,
  TicketListResponse,
  TicketListParams,
  TicketCreateBody,
  TicketPatchBody,
  BulkPatchItem,
  BulkPatchResponse,
  SearchHit,
  SearchResponse,
} from './model/types'
export { AREAS, STATUSES, PRIORITIES, TYPES } from './model/types'
export {
  useListTicketsQuery,
  useGetTicketQuery,
  useCreateTicketMutation,
  usePatchTicketMutation,
  useDeleteTicketMutation,
  useBulkPatchTicketsMutation,
  useWatchTicketMutation,
  useUnwatchTicketMutation,
  useListLabelsQuery,
  useListEventsQuery,
  useListWatchersQuery,
  useListTicketAttachmentsQuery,
  useSearchTicketsQuery,
  useAddDependencyMutation,
  useRemoveDependencyMutation,
  useGetDependencyTreeQuery,
  useReadFreshTickets,
  type DependencyLinkArgs,
} from './api/ticketApi'
export {
  assigneesForbidden,
  selfAssignStale,
  selfAssignStaleBulk,
  withAssignee,
  withoutAssignee,
} from './lib/assignees'
export {
  dependenciesForbidden,
  dependenciesGeneric,
  dependenciesUnknown,
  MAX_NEEDS,
  needsCapLine,
  dependencyErrorParts,
} from './lib/dependencies'
export { TicketKey, TicketKeyLinks } from './ui/TicketKey'
export { TicketBadges } from './ui/TicketBadges'
export { READY_STATUSES, readinessView, isReadinessEmpty, type ReadinessView } from './lib/readiness'
export { ReadinessTag } from './ui/ReadinessTag'
export { NeedStateIcon, WontFixTag } from './ui/DependencyMarks'
export { DependencyTree, treeKeys } from './ui/DependencyTree'
export { TICKET_KEY_PREFIX, formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
