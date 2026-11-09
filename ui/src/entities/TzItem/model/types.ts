// Entity names for the generated ТЗ types (`npm run codegen` owns the shapes; never edit them by
// hand). The UI reads every ТЗ field from these, so a schema change shows up as a type error.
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
} from '@/shared/api'
