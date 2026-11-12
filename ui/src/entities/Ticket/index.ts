export type {
  Ticket,
  TicketDocLink,
  TicketPhaseRef,
  TicketTzItem,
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
  useReadFreshTickets,
} from './api/ticketApi'
export {
  ASSIGNEES_FORBIDDEN,
  SELF_ASSIGN_STALE,
  SELF_ASSIGN_STALE_BULK,
  withAssignee,
  withoutAssignee,
} from './lib/assignees'
export { TicketKey, TicketKeyLinks } from './ui/TicketKey'
export { TicketBadges } from './ui/TicketBadges'
export { TICKET_KEY_PREFIX, formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
