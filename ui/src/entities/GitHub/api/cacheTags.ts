import { trackerApi } from '@/shared/api'

// The generated GitHub endpoints all use their OpenAPI tag ('github'). Kept here, not in the
// generated file, which codegen overwrites:
// - the Development panel caches per ticket (`TicketDevelopment`, id = the ref the page asked
//   with), so one ticket's refetch never reloads another's;
// - a resync can move tickets (D-22): only a success refetches. It refetches everything a ticket
//   move changes, the same set every other ticket-moving write invalidates (`patchTicket`,
//   `bulkPatchTickets`, the cycle writes): the Development cards, the ticket (its status), the
//   ticket lists, the Dashboard, the cycle views (a move into IN_PROGRESS auto-adds the ticket to
//   the active week, and every move changes cycle counts), the team views, the bell (a move fans
//   out to watchers through `log_event`), the reports (`github_hints` are computed on read from
//   the links a fetched resync rewrites) and the roadmap (`Roadmap`, `PhaseList`, `Phase`: a move
//   up to DONE changes phase progress). A failure changed nothing, so nothing refetches. All
//   Development cards refetch, since a ref may be cached as `UL-42` or `42`.
// - the GitHub page's status (`GitHubStatus`): one lead-only payload, polled while /github is
//   open; a resync or a mapping can invalidate it without reloading the per-ticket cards.
// - the GitHub page's scheduled jobs (`GitHubJobs`) and recent deliveries (`GitHubDeliveries`):
//   each card caches and refetches on its own. A successful resync also refreshes the status and
//   the jobs (Resync all on /github, UI-SPEC Contract 7); the deliveries never change on a resync.
// - the Users page's unmapped accounts (`GitHubUnmapped`, D-21): a map binds the login to a user
//   and removes the row, so it refetches the list, the users table (the new handle) and the status
//   (its unmapped count). PR authors and My work's Reviews requested are resolved on read from the
//   handles, so it also refetches the Development cards and the team views (Team, My work), and
//   `me` ('auth'): a lead who maps an account to themselves gets their own handle. A dismiss only
//   hides the row, so the list and the status. Both refetch on a failure too:
//   `unmapped_account_not_found` means the cached row is stale. A handle saved through patchUser /
//   createUser can bind an unmapped account as well (entities/User tags).
// - the DB schema Resync (Phase 11, D-16) only queues a check for the worker: a success refetches
//   the status (its `db_schema` line turns to "checking") and the jobs; a refusal (409, 429)
//   changed nothing. The Docs page itself refreshes when someone opens it.
trackerApi.enhanceEndpoints({
  endpoints: {
    getTicketDevelopment: {
      providesTags: (_r, _e, { ticketRef }) => [{ type: 'TicketDevelopment', id: ticketRef }],
    },
    getGithubStatus: {
      providesTags: ['GitHubStatus'],
    },
    listSystemJobs: {
      providesTags: ['GitHubJobs'],
    },
    listGithubDeliveries: {
      providesTags: ['GitHubDeliveries'],
    },
    listUnmappedAccounts: {
      providesTags: ['GitHubUnmapped'],
    },
    mapUnmappedAccount: {
      invalidatesTags: [
        'GitHubUnmapped',
        'users',
        'auth',
        'GitHubStatus',
        'team',
        'TicketDevelopment',
      ],
    },
    dismissUnmappedAccount: {
      invalidatesTags: ['GitHubUnmapped', 'GitHubStatus'],
    },
    resyncGithub: {
      invalidatesTags: (result) =>
        result
          ? [
              'TicketDevelopment',
              'Ticket',
              { type: 'TicketList', id: 'LIST' },
              { type: 'Dashboard', id: 'ME' },
              { type: 'Notification', id: 'LIST' },
              { type: 'Notification', id: 'UNREAD_COUNT' },
              'cycles',
              'team',
              'reports',
              'Roadmap',
              'PhaseList',
              'Phase',
              'GitHubStatus',
              'GitHubJobs',
            ]
          : [],
    },
    resyncDbSchema: {
      invalidatesTags: (result) => (result ? ['GitHubStatus', 'GitHubJobs'] : []),
    },
  },
})
