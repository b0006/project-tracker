// Entity names for the generated docs types (`npm run codegen` owns the shapes; never edit them by
// hand). The UI reads every doc field from these, so a schema change shows up as a type error.
export type {
  DocPageResponse as DocPage,
  DocTreeRow,
  DocSectionRef,
  DocRef,
  DocAuthor,
  DocSearchHit,
  DocVersionResponse as DocVersion,
  DocVersionRow,
  DocVersionListResponse as DocVersionList,
  DocCommentResponse as DocComment,
  DocBacklink,
} from '@/shared/api'
