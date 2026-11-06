export type {
  Ticket,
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
} from './api/ticketApi'
