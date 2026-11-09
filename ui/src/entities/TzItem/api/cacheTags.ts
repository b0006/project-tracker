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
// - the import (`importTz`) invalidates only when it applied: a preview writes nothing, and a
//   failed apply wrote nothing (the import is one transaction). An applied import creates items
//   and links on many tickets, so the overview, every item list, every ticket (its ТЗ card and
//   Activity) and the ticket lists refetch.
trackerApi.enhanceEndpoints({
  endpoints: {
    getTzOverview: {
      providesTags: ['TzOverview'],
    },
    listTzItems: {
      providesTags: ['TzItems'],
    },
    getTzItem: {
      providesTags: ['TzItems'],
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
      async onQueryStarted({ code }, { dispatch, getState, queryFulfilled }) {
        let row: TzItemRow
        try {
          row = (await queryFulfilled).data
        } catch {
          return
        }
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
