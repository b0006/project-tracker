import './api/cacheTags'

export type {
  TzOverview,
  TzCounts,
  TzStatusCounts,
  TzSectionRow,
  TzUncoveredRow,
  TzItemRow,
  TzItemList,
  TzTicketRef,
  TzItemPatch,
  TzImportReport,
  TzImportItemRow,
  TzImportLinkSkip,
  TzImportRequest,
} from './model/types'
// ТЗ endpoints are generated from the OpenAPI schema (tag `tz`); the rest of the UI reaches them
// only through this barrel. Run `npm run codegen` after changing a ТЗ route.
export {
  useGetTzOverviewQuery,
  useListTzItemsQuery,
  useGetTzItemQuery,
  useUpdateTzItemMutation,
  useImportTzMutation,
} from '@/shared/api'
export { TZ_CODE_RE, TZ_SECTION_RE, normaliseTzCode, normaliseTzSection } from './lib/tzCode'
export { TZ_STATUSES, TZ_STATUS_WORD, tzStatusWord, type TzStatus } from './lib/statusWord'
export { TzCode, TzStatusTag, TzStatusBar } from './ui/TzParts'
