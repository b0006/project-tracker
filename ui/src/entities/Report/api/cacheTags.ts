import { trackerApi } from '@/shared/api'

// The generated report mutations all invalidate their OpenAPI tag ('reports'). Kept here, not in
// the generated file, which codegen overwrites:
// - an autosave invalidates nothing: the editor owns its text and takes the returned revision, so
//   a save never refetches the report over what the member is typing. Its response is written
//   into every cached `getMyReport` copy of the same report instead (UI1-CR-01), so a remount
//   (the week toggle, leaving and coming back) never starts from the text before the edits with
//   an old revision. An older response never replaces a newer copy;
// - a submit preview (`confirm: false`) writes nothing, so only an applied submit refetches;
// - regenerate rewrites the draft, so the report refetches;
// - creating the missing drafts refetches the team report (its rows switch to Draft started);
// - the applied submit, regenerate and created drafts also invalidate 'team', so the My work
//   report card (`/me/work`) shows the new status;
// - posting the team report to Telegram (`confirm: false`) is a preview and writes nothing. A
//   confirmed post refetches only the team chat status (`TeamChat`, Contract 1), so a chat that
//   broke or a new last error shows on the Team chat line. The report itself does not change.
const enhanced = trackerApi.enhanceEndpoints({ addTagTypes: ['TeamChat'] })

enhanced.enhanceEndpoints({
  endpoints: {
    saveReport: {
      invalidatesTags: [],
      async onQueryStarted(_arg, { dispatch, getState, queryFulfilled }) {
        let saved
        try {
          saved = (await queryFulfilled).data
        } catch {
          return
        }
        for (const args of trackerApi.util.selectCachedArgsForQuery(getState(), 'getMyReport')) {
          dispatch(
            trackerApi.util.updateQueryData('getMyReport', args, (draft) =>
              draft.id === saved.id && saved.revision >= draft.revision ? saved : undefined,
            ),
          )
        }
      },
    },
    submitReport: { invalidatesTags: (result) => (result?.applied ? ['reports', 'team'] : []) },
    regenerateReport: { invalidatesTags: ['reports', 'team'] },
    createMissingDrafts: { invalidatesTags: ['reports', 'team'] },
    postTeamReportTelegram: {
      invalidatesTags: (result) => (result?.applied ? ['TeamChat'] : []),
    },
  },
})
