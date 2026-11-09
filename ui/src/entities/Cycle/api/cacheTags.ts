import { trackerApi } from '@/shared/api'

// The generated cycle mutations invalidate only their OpenAPI tag ('cycles'). Planning, closing
// and taking also change tickets: their cycle, assignees and badges show on the board, the lists,
// the ticket page and the dashboard, so those tags go too. Taking adds an ASSIGNEE_CHANGE event,
// which reaches the bell. All three change the Team page and My work (who runs what, Free and
// the suggestion, cycle progress), so the 'team' tag goes too. Kept here, not in the generated
// file, which codegen overwrites. Taking also changes the WIP counts (the board counters, D-05),
// so it invalidates 'Wip' too.
const TICKET_TAGS = [
  'cycles',
  'team',
  'Ticket',
  { type: 'TicketList', id: 'LIST' },
  { type: 'Dashboard', id: 'ME' },
] as const

trackerApi.enhanceEndpoints({
  endpoints: {
    planCycle: { invalidatesTags: [...TICKET_TAGS] },
    closeCycle: { invalidatesTags: [...TICKET_TAGS] },
    takeTicket: {
      invalidatesTags: [...TICKET_TAGS, 'Wip', { type: 'Notification', id: 'LIST' }],
    },
  },
})
