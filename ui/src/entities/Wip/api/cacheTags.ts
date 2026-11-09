import { trackerApi } from '@/shared/api'

// `GET /wip` (`getWip`) is generated under the OpenAPI tag 'team', so every write that already
// invalidates 'team' refetches it: `takeTicket` in `entities/Cycle/api/cacheTags.ts`, every
// ticket write in `entities/Ticket/api/ticketApi.ts` and the other team-view writes. It also
// provides its own 'Wip' tag here, so writes that change only the limits can refresh it without
// touching the team views. The override replaces the generated tags, so it keeps 'team'.
//
// `GET /team/settings` (`getTeamSettings`, the runtime limits, the personal overrides and the
// last 20 changes) provides 'TeamSettings', and keeps the generated 'team' so a team-view write
// still refreshes it. Such a refetch usually comes back at the same revision; the lead's control
// (features/EditWipLimits) ignores it then, and adopts an answer only when its revision is newer
// and nothing is staged (changed fields, changed overrides, or a pending Add-override row), so it
// never loses typed values or a half-made selection to a refetch.
//
// `PATCH /team/settings` invalidates 'TeamSettings', 'Wip' and 'team': after Save limits the
// board counters, the Team page and My work refetch with the new limits (D-01d).
// Kept here, not in the generated file, which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    getWip: {
      providesTags: ['Wip', 'team'],
    },
    getTeamSettings: {
      providesTags: ['TeamSettings', 'team'],
    },
    patchTeamSettings: {
      invalidatesTags: ['TeamSettings', 'Wip', 'team'],
    },
  },
})
