import { useCallback } from 'react'
import { rtkApi, type WipWarning } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import type { Attachment } from '@/entities/Attachment'
import type { ActivityEvent } from '@/entities/Notification'
import type {
  BulkPatchItem,
  DependencyTree,
  BulkPatchResponse,
  SearchResponse,
  Ticket,
  TicketCreateBody,
  TicketDependencies,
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

/**
 * What this client knows about its own writes to one ticket, per store (keyed by the store's
 * dispatch, so test stores never share it): how many PATCHes started, the start number of the
 * answer the cache holds, that answer, and when it arrived (on `clock`).
 */
interface TicketWrites {
  started: number
  writtenSeq: number
  answer: Ticket | null
  answerAt: number
}

/**
 * One order for "a ticket read started" and "a PATCH answer arrived". A PATCH answer is stamped
 * in `transformResponse`, before RTK Query dispatches its `fulfilled` action, so before that
 * action's tag invalidation can start the refetch; a read is stamped when it starts. A read
 * stamped after an answer was sent after the PATCH committed, so it read the server after it.
 */
let clock = 0
const answeredAt = new WeakMap<Ticket, number>()

const writesByStore = new WeakMap<object, Map<number, TicketWrites>>()

const writesOf = (store: object, id: number): TicketWrites => {
  let byId = writesByStore.get(store)
  if (!byId) {
    byId = new Map()
    writesByStore.set(store, byId)
  }
  let writes = byId.get(id)
  if (!writes) {
    writes = { started: 0, writtenSeq: 0, answer: null, answerAt: 0 }
    byId.set(id, writes)
  }
  return writes
}

/** One dependency link: `ticket` needs `dependsOn`. Ids pick the cache tags, keys the URL. */
export interface DependencyLinkArgs {
  ticket: { id: number; key: string }
  dependsOn: { id: number; key: string }
}

const dependencyLinkTags = ({ ticket, dependsOn }: DependencyLinkArgs) => [
  { type: 'Ticket' as const, id: ticket.id },
  { type: 'Ticket' as const, id: dependsOn.id },
  { type: 'Ticket' as const, id: `EVENTS-${ticket.id}` },
  'TicketDeps' as const,
  'Phase' as const,
  'cycles' as const,
  { type: 'TicketList' as const, id: 'LIST' },
]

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
    // A read that was in flight when a PATCH answer for the same ticket arrived may have been
    // read by the server before that PATCH, so it must not replace the answer: whole-list fields
    // (ТЗ links, assignees) are edited from the cached ticket, and a stale list there would undo
    // the last change on the next edit (ui-features CR-01). The answer goes back into the cache
    // in the same microtask turn (no input can come in between). But that read may also have
    // reached the server after the PATCH and hold a teammate's change, so a fresh read must
    // follow. RTK's delayed invalidation does not promise one: a condition-refused query thunk
    // (a hook subscribing to cached data) lowers its pending counter without having raised it, so
    // the PATCH's invalidation can flush while this read is in flight, and its refetch of this
    // entry is then refused (R3 WR-01). So the fresh read is started here, unless one is already
    // running (RTK's own refetch, started when this read settled: newer than the answer too). A
    // read that started after the answer arrived (that fresh read among them) is newer than the
    // answer and stays, so a teammate's change it read is not dropped (R2 WR-01), and no loop
    // follows: only an answer that arrives during a read starts another.
    // A ticket answer embeds its neighbours' status and readiness (the Dependencies card, the
    // readiness tag), so it also provides 'TicketDeps': a status edit or a delete of another
    // ticket refetches an open ticket page, and drops a cached one so Back reads it fresh (WR-01).
    getTicket: b.query<Ticket, number>({
      query: (id) => `/tickets/${id}`,
      providesTags: (_r, _e, id) => [{ type: 'Ticket', id }, 'TicketDeps'],
      async onQueryStarted(id, { dispatch, getState, queryFulfilled }) {
        const writes = writesOf(dispatch, id)
        clock += 1
        const startedAt = clock
        try {
          await queryFulfilled
        } catch {
          return
        }
        const { answer, answerAt } = writes
        if (answer !== null && answerAt > startedAt) {
          dispatch(ticketApi.util.updateQueryData('getTicket', id, () => answer))
          // Settled and still cached: no read runs, and the entry was not dropped meanwhile.
          if (ticketApi.endpoints.getTicket.select(id)(getState()).isSuccess) {
            void dispatch(
              ticketApi.endpoints.getTicket.initiate(id, { subscribe: false, forceRefetch: true }),
            )
          }
        }
      },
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
    // A ticket created in, moved through, assigned in or deleted from IN_PROGRESS / BLOCKED /
    // IN_REVIEW changes the WIP counts, so every write also invalidates 'Wip' (the board
    // counters, D-05, UI-SPEC U44). A status change or a delete can change other tickets'
    // readiness, dependency trees and the phase graph, so every write also invalidates
    // 'TicketDeps' (Phase 9), which every ticket page (getTicket), tree and phase graph provides.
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
        'Wip',
        'TicketDeps',
      ],
    }),
    // The answer goes into the cached ticket unless the answer of a PATCH started later (the
    // ticket sidebar and the ТЗ card each have their own) is already there: an older answer may
    // have been read before that later write, and a links-only change does not move `updated_at`,
    // so start order is the only order the client has. PATCH /tickets/{ref} also answers the WIP
    // limits it put someone over (D-06, 05.4-05); the write is saved either way. Hand-written, so
    // the field is typed here.
    patchTicket: b.mutation<
      Ticket & { wip_warnings?: WipWarning[] },
      { id: number; patch: TicketPatchBody }
    >({
      query: ({ id, patch }) => ({ url: `/tickets/${id}`, method: 'PATCH', body: patch }),
      transformResponse: (ticket: Ticket) => {
        clock += 1
        answeredAt.set(ticket, clock)
        return ticket
      },
      async onQueryStarted({ id }, { dispatch, queryFulfilled }) {
        const writes = writesOf(dispatch, id)
        writes.started += 1
        const mine = writes.started
        try {
          const { data } = await queryFulfilled
          if (mine < writes.writtenSeq) return
          writes.writtenSeq = mine
          writes.answer = data
          writes.answerAt = answeredAt.get(data) ?? clock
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
        'Wip',
        'TicketDeps',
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
        'Wip',
        'TicketDeps',
      ],
    }),
    // Bulk edits refresh the counters but show no WIP warnings (D-06).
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
        'Wip',
        'TicketDeps',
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
    // Phase 9 D-19: one link at a time, `ticket` needs `dependsOn` (idempotent PUT). One link
    // changes both tickets' pages (Needs on one, Blocks on the other), the needing ticket's
    // history, every readiness and tree ('TicketDeps'), the phase graph and table ('Phase'), the
    // cycle tables ('cycles') and the list rows' readiness. RTK applies these on failure as well,
    // so a refused change refetches the server's state.
    addDependency: b.mutation<TicketDependencies, DependencyLinkArgs>({
      query: ({ ticket, dependsOn }) => ({
        url: `/tickets/${ticket.key}/dependencies/${dependsOn.key}`,
        method: 'PUT',
      }),
      invalidatesTags: (_r, _e, args) => dependencyLinkTags(args),
    }),
    // The same link removed (204, idempotent), with the same invalidations.
    removeDependency: b.mutation<void, DependencyLinkArgs>({
      query: ({ ticket, dependsOn }) => ({
        url: `/tickets/${ticket.key}/dependencies/${dependsOn.key}`,
        method: 'DELETE',
      }),
      invalidatesTags: (_r, _e, args) => dependencyLinkTags(args),
    }),
    // The transitive tree (D-03, D-18), fetched only while the card's tree is open. Every ticket
    // write and every link change invalidates 'TicketDeps', so an open tree stays current.
    getDependencyTree: b.query<DependencyTree, { id: number; key: string; direction: 'needs' | 'blocks' }>({
      query: ({ key, direction }) => ({ url: `/tickets/${key}/dependencies/tree`, params: { direction } }),
      providesTags: (_r, _e, { id }) => ['TicketDeps', { type: 'Ticket', id }],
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
  useAddDependencyMutation,
  useRemoveDependencyMutation,
  useGetDependencyTreeQuery,
} = ticketApi

/**
 * Reads tickets from the server now, never from the cache, for a plain member's own **Assign me**
 * / **Unassign me** (WR-02): `assignees` replaces the whole list, so the member's list must be the
 * newest one the client can get, or a teammate's change since the page loaded is undone and the
 * server refuses the request. The reads also refresh the cached tickets. Answers the tickets that
 * could be read, by id; one that could not (a network failure, a ticket deleted meanwhile) is left
 * out, and the caller falls back to the list it has (the server stays the guard).
 */
export const useReadFreshTickets = () => {
  const dispatch = useAppDispatch()
  return useCallback(
    async (ids: readonly number[]): Promise<Map<number, Ticket>> => {
      const read = await Promise.all(
        ids.map(async (id) => {
          const r = await dispatch(
            ticketApi.endpoints.getTicket.initiate(id, { subscribe: false, forceRefetch: true }),
          )
          return [id, r.data] as const
        }),
      )
      const fresh = new Map<number, Ticket>()
      for (const [id, t] of read) if (t && Array.isArray(t.assignees)) fresh.set(id, t)
      return fresh
    },
    [dispatch],
  )
}
