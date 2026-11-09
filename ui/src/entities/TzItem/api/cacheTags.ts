import { trackerApi } from '@/shared/api'
import type { TzItemRow } from '../model/types'

// The generated ТЗ endpoints all use their OpenAPI tag ('tz'). Every ТЗ query's tags are
// overridden here, so nothing provides 'tz' and no write invalidates it; a new ТЗ query must get
// its own entry below. Kept here, not in the generated file, which codegen overwrites:
// - the overview (`TzOverview`) is one payload: the overall counts, the sections and the
//   uncovered list, for one scope;
// - the item lists and the single item (`TzItems`) back the Items card, the `?item=` view and the
//   ticket card's picker; one tag for all of them, since a status change can move an item in or
//   out of any filtered list;
// - a status change (`updateTzItem`) changes the overview's counts, every item list, and the
//   tickets that link the item: their ТЗ card shows the item's status, so those tickets' tags go
//   too (the answer names them; other tickets, their activity and watchers stay cached).
//   A failed PATCH still refetches: `not_found` or `forbidden` mean the server moved on, and the
//   refetch shows it. A successful one also writes its answer (the row) into the cached item
//   views right away.
//   A list or item read that was already in flight when such an answer arrived may have been
//   read before that change, so when it lands the answer goes back into it (the same newer-wins
//   rule as the ticket's, R2 IN-02); a read started after the answer arrived stays as it is.
//   That read may also have reached the server after the change and hold a teammate lead's
//   newer status, so a fresh read of that view is started at once, unless one already runs. RTK's
//   delayed invalidation does not promise it: a condition-refused query thunk lowers its pending
//   counter, so the PATCH's refetch can be refused while the older read is in flight (R3 WR-01).
// - the import (`importTz`) invalidates only when it applied: a preview writes nothing, and a
//   failed apply wrote nothing (the import is one transaction). An applied import creates items
//   and links on many tickets, so the overview, every item list, every ticket (its ТЗ card and
//   Activity) and the ticket lists refetch.

/**
 * One order for "an item read started" and "a status answer arrived": the answer is stamped in
 * `transformResponse`, before its `fulfilled` action can start any refetch, a read when it starts.
 */
let clock = 0
const arrivedAt = new WeakMap<TzItemRow, number>()

/** The last status answer per code, per store (keyed by the store's dispatch). */
const answersByStore = new WeakMap<object, Map<string, { row: TzItemRow; at: number }>>()

const answersOf = (store: object) => {
  let answers = answersByStore.get(store)
  if (!answers) {
    answers = new Map()
    answersByStore.set(store, answers)
  }
  return answers
}

/** The answers that arrived after a read started (that read may predate them), by code. */
const answersAfter = (store: object, startedAt: number): Map<string, TzItemRow> => {
  const newer = new Map<string, TzItemRow>()
  for (const [code, { row, at }] of answersOf(store)) if (at > startedAt) newer.set(code, row)
  return newer
}

trackerApi.enhanceEndpoints({
  endpoints: {
    getTzOverview: {
      providesTags: ['TzOverview'],
    },
    listTzItems: {
      providesTags: ['TzItems'],
      async onQueryStarted(args, { dispatch, getState, queryFulfilled }) {
        clock += 1
        const startedAt = clock
        try {
          await queryFulfilled
        } catch {
          return
        }
        const newer = answersAfter(dispatch, startedAt)
        if (newer.size === 0) return
        const { patches } = dispatch(
          trackerApi.util.updateQueryData('listTzItems', args, (draft) => {
            draft.items.forEach((it, i) => {
              const row = newer.get(it.code)
              if (row) draft.items[i] = row
            })
          }),
        )
        // Read again only when a row went back, the list is settled and still cached.
        const list = trackerApi.endpoints.listTzItems.select(args)(getState())
        if (patches.length > 0 && list.isSuccess) {
          const again = { subscribe: false, forceRefetch: true }
          void dispatch(trackerApi.endpoints.listTzItems.initiate(args, again))
        }
      },
    },
    getTzItem: {
      providesTags: ['TzItems'],
      async onQueryStarted(args, { dispatch, getState, queryFulfilled }) {
        clock += 1
        const startedAt = clock
        let read: TzItemRow
        try {
          read = (await queryFulfilled).data
        } catch {
          return
        }
        const row = answersAfter(dispatch, startedAt).get(read.code)
        if (!row) return
        dispatch(trackerApi.util.updateQueryData('getTzItem', args, () => row))
        if (trackerApi.endpoints.getTzItem.select(args)(getState()).isSuccess) {
          void dispatch(
            trackerApi.endpoints.getTzItem.initiate(args, { subscribe: false, forceRefetch: true }),
          )
        }
      },
    },
    updateTzItem: {
      // Only the tickets that link the item (the answer lists them); every ticket after a failure.
      invalidatesTags: (result) => [
        'TzOverview',
        'TzItems',
        ...(result
          ? result.tickets.map((t) => ({ type: 'Ticket' as const, id: t.id }))
          : ['Ticket' as const]),
      ],
      // The answer is the item's row as the server has it now: it goes into every cached view of
      // the item at once, so the row shows the new status (and, after Accept suggestion, no
      // longer differs) without waiting for the refetch, which then brings whatever the server
      // holds by then, also a status someone else set meanwhile (ui-features IN-01, IN-02).
      transformResponse: (row: TzItemRow) => {
        clock += 1
        arrivedAt.set(row, clock)
        return row
      },
      async onQueryStarted({ code }, { dispatch, getState, queryFulfilled }) {
        let row: TzItemRow
        try {
          row = (await queryFulfilled).data
        } catch {
          return
        }
        answersOf(dispatch).set(row.code, { row, at: arrivedAt.get(row) ?? clock })
        dispatch(trackerApi.util.updateQueryData('getTzItem', { code }, () => row))
        for (const args of trackerApi.util.selectCachedArgsForQuery(getState(), 'listTzItems')) {
          dispatch(
            trackerApi.util.updateQueryData('listTzItems', args, (draft) => {
              const i = draft.items.findIndex((it) => it.code === row.code)
              if (i >= 0) draft.items[i] = row
            }),
          )
        }
      },
    },
    importTz: {
      invalidatesTags: (result, _e, { tzImportRequest }) =>
        result && tzImportRequest.apply === true
          ? ['TzOverview', 'TzItems', 'Ticket', { type: 'TicketList', id: 'LIST' }]
          : [],
    },
  },
})
