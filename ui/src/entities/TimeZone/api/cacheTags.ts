import { trackerApi } from '@/shared/api'

// The zone list (`GET /meta/timezones`, tag `meta`, 07-02) is public and static between deploys
// (the server sends `Cache-Control: public, max-age=86400`): keep it for an hour after the last
// picker unmounts, so opening the registration page, Settings or a modal again sends no request.
// Kept here, not in the generated file, which codegen overwrites.
trackerApi.enhanceEndpoints({
  endpoints: {
    listTimezones: {
      keepUnusedDataFor: 3600,
    },
  },
})
