import { trackerApi } from '@/shared/api'

// The generated report mutations all invalidate their OpenAPI tag ('reports'). Kept here, not in
// the generated file, which codegen overwrites:
// - an autosave invalidates nothing: the editor owns its text and takes the returned revision, so
//   a save never refetches the report over what the member is typing;
// - a submit preview (`confirm: false`) writes nothing, so only an applied submit refetches;
// - regenerate rewrites the draft, so the report refetches;
// - creating the missing drafts refetches the team report (its rows switch to Draft started).
trackerApi.enhanceEndpoints({
  endpoints: {
    saveReport: { invalidatesTags: [] },
    submitReport: { invalidatesTags: (result) => (result?.applied ? ['reports'] : []) },
    regenerateReport: { invalidatesTags: ['reports'] },
    createMissingDrafts: { invalidatesTags: ['reports'] },
  },
})
