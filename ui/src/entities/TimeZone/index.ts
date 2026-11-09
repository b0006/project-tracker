import './api/cacheTags'

// The zone list is generated from the OpenAPI schema (tag `meta`, 07-02); the rest of the UI
// reaches it only through this barrel. It is public, so the registration page can use it too.
export { useListTimezonesQuery } from '@/shared/api'
export type { TimezoneListResponse, TimezoneOption } from '@/shared/api'
export {
  ALL_GROUP,
  buildTimeZoneOptions,
  DEVICE_GROUP,
  matchZoneOption,
  noZoneMatch,
  useTimeZoneOptions,
  ZONE_LIST_FAILED,
  type TimeZoneGroup,
  type TimeZoneOption as TimeZonePickerOption,
  type TimeZoneOptions,
} from './lib/useTimeZoneOptions'
export {
  TimeZoneNowLine,
  TimeZoneSelect,
  type TimeZoneSelectProps,
} from './ui/TimeZoneSelect'
