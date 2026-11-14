import './api/cacheTags'

export { refreshDocPage } from './api/cacheTags'

export type {
  DocPage,
  DocTreeRow,
  DocSectionRef,
  DocRef,
  DocAuthor,
  DocSearchHit,
  DocVersion,
  DocVersionRow,
  DocVersionList,
  DocComment,
  DocBacklink,
} from './model/types'
// Docs endpoints are generated from the OpenAPI schema (tag `docs`); the rest of the UI reaches
// them only through this barrel. Run `npm run codegen` after changing a docs route.
export {
  useGetDocPageQuery,
  useLazyGetDocPageQuery,
  useListDocTreeQuery,
  useSearchDocsQuery,
  useCreateDocPageMutation,
  useSaveDocPageMutation,
  useListDocVersionsQuery,
  useGetDocVersionQuery,
  useArchiveDocPageMutation,
  useUnarchiveDocPageMutation,
  useListDocCommentsQuery,
  useAddDocCommentMutation,
  useEditDocCommentMutation,
  useDeleteDocCommentMutation,
  useListDocBacklinksQuery,
} from '@/shared/api'
export {
  buildTree,
  adrNumber,
  ancestorKeys,
  breadcrumbLabels,
  isDeprecatedPath,
  folderKey,
  segmentLabel,
} from './lib/buildTree'
export type { DocTree, DocTreeGroup, DocTreeNode } from './lib/buildTree'
export {
  DocStatusTag,
  GENERATED_TAG_TOOLTIP,
  GeneratedTag,
  LeadOnlyTag,
  RepoTag,
} from './ui/DocTags'
