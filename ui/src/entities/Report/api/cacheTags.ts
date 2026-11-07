import { trackerApi } from '@/shared/api'

// The generated report mutations all invalidate their OpenAPI tag ('reports'). Kept here, not in
// the generated file, which codegen overwrites:
// - an autosave invalidates nothing: the editor owns its text and takes the returned revision, so
//   a save never refetches the report over what the member is typing;
// - a submit preview (`confirm: false`) writes nothing, so only an applied submit refetches;
// - regenerate rewrites the draft, so the report refetches.
trackerApi.enhanceEndpoints({
  endpoints: {
    saveReport: { invalidatesTags: [] },
    submitReport: { invalidatesTags: (result) => (result?.applied ? ['reports'] : []) },
    regenerateReport: { invalidatesTags: ['reports'] },
  },
})
