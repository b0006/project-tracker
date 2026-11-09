// Entity names for the generated WIP read-model types (`npm run codegen` owns the shapes; never
// edit them by hand). The board counters read every field from these, so a schema change shows
// up as a type error.
export type {
  WipResponse as Wip,
  WipLimits,
  ReviewWipOut as ReviewWip,
  PersonWipOut as PersonWip,
  // The runtime team settings (`GET` / `PATCH /team/settings`, 05.4-03).
  TeamSettingsResponse as TeamSettings,
  TeamSettingsPatch,
  TeamSettingsWip,
  TeamSettingsOverridden,
  TeamSettingsOverrideOut as TeamSettingsOverride,
  TeamSettingsChangeOut as TeamSettingsChange,
} from '@/shared/api'
