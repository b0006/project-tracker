import { rtkApi } from '@/shared/api'
import type { Attachment } from '@/entities/Attachment'
import type { ActivityEvent } from '@/entities/Notification'
import type {
  BulkPatchItem,
  BulkPatchResponse,
  SearchResponse,
  Ticket,
  TicketCreateBody,
  TicketListParams,
  TicketListResponse,
  TicketPatchBody,
} from '../model/types'

function toQuery(params: TicketListParams): Record<string, string | number> {
  const out: Record<string, string | number> = {}
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    out[k] = v as string | number
  }
  return out
}

export const ticketApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    listTickets: b.query<TicketListResponse, TicketListParams>({
      query: (params) => ({ url: '/tickets', params: toQuery(params) }),
      providesTags: (res) =>
        res
          ? [
              ...res.items.map((t) => ({ type: 'Ticket' as const, id: t.id })),
              { type: 'TicketList' as const, id: 'LIST' },
            ]
          : [{ type: 'TicketList' as const, id: 'LIST' }],
    }),
    getTicket: b.query<Ticket, number>({
      query: (id) => `/tickets/${id}`,
      providesTags: (_r, _e, id) => [{ type: 'Ticket', id }],
    }),
    // Creating or moving a ticket into IN_PROGRESS adds it to the active week (auto-add), so the
    // ticket writes also invalidate the generated 'cycles' queries. Every ticket write can also
    // change the team views (who runs what, Free, stuck flags, progress), so they invalidate the
    // generated 'team' queries too (UI2-CR-01). A phase's progress counts its tickets by status,
    // and a ticket can move between phases, so every ticket write also refreshes the roadmap
    // overview, the phase lists and every cached phase ('Roadmap', 'PhaseList', 'Phase'; D-06).
    // A ticket's status and its ТЗ links move the ТЗ suggestions and the coverage, so every ticket
    // write also refreshes the ТЗ overview and item lists ('TzOverview', 'TzItems'; tag-type
    // strings, so this entity imports no other; D-10, CONTEXT gate log i). A PATCH also refreshes
    // the ticket's activity (`EVENTS-${id}`), so the timeline shows the change without a reload,
    // and writes its answer into the cached ticket, so a quick second whole-list edit (Assignees,
    // ТЗ links) builds on the first instead of the ticket the page had before it (Contract 6).
    createTicket: b.mutation<Ticket, TicketCreateBody>({
      query: (body) => ({ url: '/tickets', method: 'POST', body }),
      invalidatesTags: [
        { type: 'TicketList', id: 'LIST' },
        { type: 'Dashboard', id: 'ME' },
        'cycles',
        'team',
        'Roadmap',
        'PhaseList',
        'Phase',
        'TzOverview',
        'TzItems',
      ],
    }),
    patchTicket: b.mutation<Ticket, { id: number; patch: TicketPatchBody }>({
      query: ({ id, patch }) => ({ url: `/tickets/${id}`, method: 'PATCH', body: patch }),
      async onQueryStarted({ id }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled
          dispatch(ticketApi.util.updateQueryData('getTicket', id, () => data))
        } catch {
          // A failed PATCH writes nothing: the invalidation refetches the server's ticket.
        }
      },
      invalidatesTags: (_r, _e, { id }) => [
        { type: 'Ticket', id },
        { type: 'Ticket', id: `EVENTS-${id}` },
        { type: 'TicketList', id: 'LIST' },
        { type: 'Dashboard', id: 'ME' },
        { type: 'Notification', id: 'LIST' },
        'cycles',
        'team',
        'Roadmap',
        'PhaseList',
        'Phase',
        'TzOverview',
        'TzItems',
      ],
    }),
    // A deleted ticket also leaves its cycle, the Unassigned card and the dashboard (WR-UI-06).
    deleteTicket: b.mutation<void, number>({
      query: (id) => ({ url: `/tickets/${id}`, method: 'DELETE' }),
      invalidatesTags: (_r, _e, id) => [
        { type: 'Ticket', id },
        { type: 'TicketList', id: 'LIST' },
        { type: 'Dashboard', id: 'ME' },
        'cycles',
        'team',
        'Roadmap',
        'PhaseList',
        'Phase',
        'TzOverview',
        'TzItems',
      ],
    }),
    bulkPatchTickets: b.mutation<BulkPatchResponse, BulkPatchItem[]>({
      query: (items) => ({ url: '/tickets/bulk', method: 'PATCH', body: { items } }),
      invalidatesTags: [
        { type: 'TicketList', id: 'LIST' },
        { type: 'Dashboard', id: 'ME' },
        'cycles',
        'team',
        'Roadmap',
        'PhaseList',
        'Phase',
        'TzOverview',
        'TzItems',
      ],
    }),
    watchTicket: b.mutation<void, number>({
      query: (id) => ({ url: `/tickets/${id}/watch`, method: 'POST' }),
      invalidatesTags: (_r, _e, id) => [
        { type: 'Ticket', id },
        { type: 'Ticket', id: `WATCHERS-${id}` },
      ],
    }),
    unwatchTicket: b.mutation<void, number>({
      query: (id) => ({ url: `/tickets/${id}/watch`, method: 'DELETE' }),
      invalidatesTags: (_r, _e, id) => [
        { type: 'Ticket', id },
        { type: 'Ticket', id: `WATCHERS-${id}` },
      ],
    }),
    listLabels: b.query<string[], void>({
      query: () => '/labels',
    }),
    listEvents: b.query<ActivityEvent[], number>({
      query: (id) => `/tickets/${id}/events`,
      providesTags: (_r, _e, id) => [{ type: 'Ticket', id: `EVENTS-${id}` }],
    }),
    listWatchers: b.query<number[], number>({
      query: (id) => `/tickets/${id}/watchers`,
      providesTags: (_r, _e, id) => [{ type: 'Ticket', id: `WATCHERS-${id}` }],
    }),
    listTicketAttachments: b.query<Attachment[], number>({
      query: (id) => `/tickets/${id}/attachments`,
      providesTags: (_r, _e, id) => [{ type: 'Attachment', id: `TICKET-${id}` }],
    }),
    // Quick open (D-04). Results are short-lived, so they are cached per query string only.
    searchTickets: b.query<SearchResponse, { q: string; limit?: number }>({
      query: ({ q, limit }) => ({ url: '/search', params: limit ? { q, limit } : { q } }),
      keepUnusedDataFor: 30,
    }),
  }),
})

export const {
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
} = ticketApi
