import { trackerApi } from '@/shared/api'

// The generated endpoints are tagged by OpenAPI tag only: `me` provides 'auth' and every
// users mutation invalidates 'users'. A self-edit through patchUser changes `me` too, so it
// invalidates both. A saved GitHub handle that matches an unmapped account binds it and removes
// the row on the server (04-16), so a create or a patch also refetches the unmapped accounts and
// the GitHub status (its unmapped count). PR authors and My work's Reviews requested are resolved
// on read from the handles (`github_service._authors`), so a create or a patch also refetches the
// Development cards and the team views (Team, My work). Kept here, not in the generated file,
// which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    createUser: {
      invalidatesTags: ['users', 'GitHubUnmapped', 'GitHubStatus', 'team', 'TicketDevelopment'],
    },
    patchUser: {
      invalidatesTags: [
        'users',
        'auth',
        'GitHubUnmapped',
        'GitHubStatus',
        'team',
        'TicketDevelopment',
      ],
    },
  },
})
