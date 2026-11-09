import { trackerApi } from '@/shared/api'

// The generated ТЗ endpoints all use their OpenAPI tag ('tz'). Every ТЗ query's tags are
// overridden here, so nothing provides 'tz' and no write invalidates it; a new ТЗ query must get
// its own entry below. Kept here, not in the generated file, which codegen overwrites:
// - the overview (`TzOverview`) is one payload: the overall counts, the sections and the
//   uncovered list, for one scope;
// - the item lists and the single item (`TzItems`) back the Items card, the `?item=` view and the
//   ticket card's picker; one tag for all of them, since a status change can move an item in or
//   out of any filtered list;
// - a status change (`updateTzItem`) changes the overview's counts, every item list, and the
//   tickets that link the item: their ТЗ card shows the item's status, so the ticket tags go too.
//   A failed PATCH still refetches: `not_found` or `forbidden` mean the server moved on, and the
//   refetch shows it.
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
      invalidatesTags: ['TzOverview', 'TzItems', 'Ticket'],
    },
  },
})
