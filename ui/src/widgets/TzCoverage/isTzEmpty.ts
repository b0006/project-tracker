import type { TzOverview } from '@/entities/TzItem'

/**
 * "No ТЗ yet" (UI-SPEC Contract 1): the overview lists every section with items whatever the
 * scope, so no sections means no items at all. The page skips the items request then (05.3-06).
 */
export const isTzEmpty = (data: TzOverview): boolean => data.sections.length === 0
