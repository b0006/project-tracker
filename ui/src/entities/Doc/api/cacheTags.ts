import { trackerApi } from '@/shared/api'

// The generated docs endpoints all use their OpenAPI tag ('docs'). Every docs query's tags are
// overridden here, so nothing provides 'docs' and no write invalidates it; a new docs query must get
// its own entry below. Kept here, not in the generated file, which codegen overwrites:
// - a page caches per path (`Doc`, id = the path the page asked with), so a save or a sync of one
//   page (05-07 onwards) refetches that page only;
// - the tree (`DocTree`) is one payload: every page the caller may see, ordered by path. A new,
//   archived or retitled page invalidates it;
// - search provides no tag (UI-SPEC Contract 7): a result list is never refetched by a docs write,
//   only by a new query or Search again;
// - a create or a save (05-08) invalidates the page by its path (a 404 cached for a path the
//   lead just created refetches too), the tree (new, retitled, re-labelled, now lead-only), the
//   page history and the team views (spec progress lists doc pages by spec label). A save also
//   puts the saved page straight into the page cache, so the view the editor returns to shows
//   the new version at once. A failed write (`stale_doc`, a 422) invalidates nothing;
// - a page's history (`DocHistory`, id = the page id) covers the version list and every single
//   version (05-09), so a save (a Restore is one) refetches the drawer and the version view;
// - archive and unarchive (05-09) are idempotent and answer the page: the answer goes straight
//   into the page cache (the archived banner shows at once) and they invalidate the page, the
//   tree and the team views (an archived page leaves the tree, search and spec progress);
// - a page's comments (`DocComments`, id = the page id, 05-11) load on their own, so the Comments
//   section refetches alone after an add, edit or delete. A comment write touches nothing else:
//   doc comments notify nobody and are no page content (D-06). Add and edit answer the comment, so
//   they invalidate its page's list; delete answers 204 with only the comment id in its argument,
//   so it invalidates every cached comment list (only the open page's list is mounted);
// - a ticket's `doc_links` (exists, page title, section heading) are resolved when the ticket is
//   read, so a create, save, archive or unarchive also invalidates `Ticket`: the ticket Docs card
//   never shows a stale title or "exists" from the cache (IN-01). A create matters most: "Create
//   this page" starts from a ticket's missing link (R2 WR-03). Only mounted ticket queries refetch;
// - "Linked from tickets" (05-11) depends on ticket text, which no docs write changes, so it
//   provides no tag; the page view refetches it on every visit instead.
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
    listDocVersions: {
      providesTags: (_r, _e, { pageId }) => [{ type: 'DocHistory', id: pageId }],
    },
    getDocVersion: {
      providesTags: (_r, _e, { pageId }) => [{ type: 'DocHistory', id: pageId }],
    },
    listDocComments: {
      providesTags: (_r, _e, { pageId }) => [{ type: 'DocComments', id: pageId }],
    },
    addDocComment: {
      invalidatesTags: (result) => (result ? [{ type: 'DocComments', id: result.page_id }] : []),
    },
    listDocBacklinks: {
      providesTags: [],
    },
    editDocComment: {
      invalidatesTags: (result) => (result ? [{ type: 'DocComments', id: result.page_id }] : []),
    },
    deleteDocComment: {
      // Also after a failure: a 404 means someone already removed it, and the refetch shows that.
      invalidatesTags: ['DocComments'],
    },
    createDocPage: {
      invalidatesTags: (result) =>
        result
          ? ['DocTree', 'DocHistory', 'team', 'Ticket', { type: 'Doc', id: result.path }]
          : [],
    },
    saveDocPage: {
      invalidatesTags: (result) =>
        result?.changed
          ? [
              'DocTree',
              'DocHistory',
              'team',
              'Ticket',
              { type: 'Doc', id: result.page.path },
              { type: 'DocHistory', id: result.page.id },
            ]
          : [],
      async onQueryStarted(_arg, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled
          if (data.changed) {
            dispatch(
              trackerApi.util.upsertQueryData('getDocPage', { path: data.page.path }, data.page),
            )
          }
        } catch {
          // The editor shows the error; the cache keeps what it had.
        }
      },
    },
    archiveDocPage: {
      invalidatesTags: (result) =>
        result ? ['DocTree', 'team', 'Ticket', { type: 'Doc', id: result.path }] : [],
      async onQueryStarted(_arg, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled
          dispatch(trackerApi.util.upsertQueryData('getDocPage', { path: data.path }, data))
        } catch {
          // The action toasts the error; the cache keeps what it had.
        }
      },
    },
    unarchiveDocPage: {
      invalidatesTags: (result) =>
        result ? ['DocTree', 'team', 'Ticket', { type: 'Doc', id: result.path }] : [],
      async onQueryStarted(_arg, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled
          dispatch(trackerApi.util.upsertQueryData('getDocPage', { path: data.path }, data))
        } catch {
          // The action toasts the error; the cache keeps what it had.
        }
      },
    },
  },
})

/**
 * Refetch a page and its history (the action to dispatch), for a write that failed because the
 * page moved on (`stale_doc` on Restore). The tag scheme stays in this file (IN-02).
 */
export const refreshDocPage = (page: { path: string; id: number }) =>
  trackerApi.util.invalidateTags([
    { type: 'Doc', id: page.path },
    { type: 'DocHistory', id: page.id },
  ])
