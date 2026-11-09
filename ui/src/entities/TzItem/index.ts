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
} from './model/types'
// ТЗ endpoints are generated from the OpenAPI schema (tag `tz`); the rest of the UI reaches them
// only through this barrel. Run `npm run codegen` after changing a ТЗ route.
export {
  useGetTzOverviewQuery,
  useListTzItemsQuery,
  useGetTzItemQuery,
  useUpdateTzItemMutation,
} from '@/shared/api'
