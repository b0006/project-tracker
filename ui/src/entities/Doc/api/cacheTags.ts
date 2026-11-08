import { trackerApi } from '@/shared/api'

// The generated docs endpoints all use their OpenAPI tag ('docs'). Kept here, not in the
// generated file, which codegen overwrites:
// - a page caches per path (`Doc`, id = the path the page asked with), so a save or a sync of one
//   page (05-07 onwards) refetches that page only;
// - the tree (`DocTree`) is one payload: every page the caller may see, ordered by path. A new,
//   archived or retitled page invalidates it;
// - search provides no tag (UI-SPEC Contract 7): a result list is never refetched by a docs write,
//   only by a new query or Search again.
trackerApi.enhanceEndpoints({
  endpoints: {
    getDocPage: {
      providesTags: (_r, _e, { path }) => [{ type: 'Doc', id: path }],
    },
    listDocTree: {
      providesTags: ['DocTree'],
    },
    searchDocs: {
      providesTags: [],
    },
  },
})
