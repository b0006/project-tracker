import { trackerApi } from '@/shared/api'

// The generated endpoints are tagged by OpenAPI tag only: `me` provides 'auth' and every
// users mutation invalidates 'users'. A self-edit through patchUser changes `me` too, so it
// invalidates both. Kept here, not in the generated file, which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    patchUser: { invalidatesTags: ['users', 'auth'] },
  },
})
