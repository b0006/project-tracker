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
export { WipHistoryPopover } from './ui/WipHistoryPopover'
export { ReviewQueueAlert } from './ui/ReviewQueueAlert'
export { OverWipTag } from './ui/OverWipTag'
export { LimitOverrideTag } from './ui/LimitOverrideTag'
