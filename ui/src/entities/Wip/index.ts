import './api/cacheTags'

export type {
  Wip,
  WipLimits,
  ReviewWip,
  PersonWip,
  TeamSettings,
  TeamSettingsPatch,
  TeamSettingsWip,
  TeamSettingsOverridden,
  TeamSettingsOverride,
  TeamSettingsChange,
} from './model/types'
// The WIP read and the team settings are generated from the OpenAPI schema (tag `team`); the rest
// of the UI reaches them only through this barrel. Run `npm run codegen` after changing a route.
export { useGetWipQuery, useGetTeamSettingsQuery, usePatchTeamSettingsMutation } from '@/shared/api'
export {
  WIP_LIMIT_RANGES,
  WIP_LIMIT_FIELDS,
  OVERRIDE_RANGE,
  type WipLimitField,
} from './model/limits'
export { wipLimitsSentence } from './lib/wipLimitsSentence'
// The warning toast after a take, a move or an assignee change (D-06, D-07, UI-SPEC §3).
export { wipWarningLines } from './lib/wipWarningLines'
export { toastWithWipWarnings } from './lib/toastWithWipWarnings'
export type { WipWarning } from '@/shared/api'
export { WipHistoryPopover } from './ui/WipHistoryPopover'
export { ReviewQueueAlert } from './ui/ReviewQueueAlert'
export { OverWipTag } from './ui/OverWipTag'
export { LimitOverrideTag } from './ui/LimitOverrideTag'
