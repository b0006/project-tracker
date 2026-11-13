export type {
  Ticket,
  TicketDocLink,
  TicketPhaseRef,
  TicketTzItem,
  TicketReadiness,
  DependencyRef,
  TicketDependencies,
  DependencyTreeNode,
  DependencyTree,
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
  useReadFreshTickets,
  type DependencyLinkArgs,
} from './api/ticketApi'
export {
  ASSIGNEES_FORBIDDEN,
  SELF_ASSIGN_STALE,
  SELF_ASSIGN_STALE_BULK,
  withAssignee,
  withoutAssignee,
} from './lib/assignees'
export {
  DEPENDENCIES_FORBIDDEN,
  DEPENDENCIES_GENERIC,
  DEPENDENCIES_UNKNOWN,
  MAX_NEEDS,
  NEEDS_CAP_LINE,
  dependencyErrorParts,
} from './lib/dependencies'
export { TicketKey, TicketKeyLinks } from './ui/TicketKey'
export { TicketBadges } from './ui/TicketBadges'
export { READY_STATUSES, readinessView, isReadinessEmpty, type ReadinessView } from './lib/readiness'
export { ReadinessTag } from './ui/ReadinessTag'
export { NeedStateIcon, WontFixTag } from './ui/DependencyMarks'
export { TICKET_KEY_PREFIX, formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
