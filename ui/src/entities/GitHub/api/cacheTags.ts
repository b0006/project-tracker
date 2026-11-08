import { trackerApi } from '@/shared/api'

// The generated GitHub endpoints all use their OpenAPI tag ('github'). Kept here, not in the
// generated file, which codegen overwrites:
// - the Development panel caches per ticket (`TicketDevelopment`, id = the ref the page asked
//   with), so one ticket's refetch never reloads another's.
trackerApi.enhanceEndpoints({
  endpoints: {
    getTicketDevelopment: {
      providesTags: (_r, _e, { ticketRef }) => [{ type: 'TicketDevelopment', id: ticketRef }],
    },
  },
})
