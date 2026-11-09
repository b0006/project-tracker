import { trackerApi } from '@/shared/api'

// `GET /wip` (`getWip`) is generated under the OpenAPI tag 'team', so every write that already
// invalidates 'team' refetches it: `takeTicket` in `entities/Cycle/api/cacheTags.ts`, every
// ticket write in `entities/Ticket/api/ticketApi.ts` and the other team-view writes. It also
// provides its own 'Wip' tag here, so writes that change only the limits can refresh it without
// touching the team views: the team-settings PATCH (05.4-04) invalidates 'Wip' with
// 'TeamSettings' and 'team'. The override replaces the generated tags, so it keeps 'team'.
// Kept here, not in the generated file, which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    getWip: {
      providesTags: ['Wip', 'team'],
    },
  },
})
