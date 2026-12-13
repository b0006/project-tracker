import { useGetCycleQuery } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import type { Cycle, CycleCounts } from '../model/types'

/**
 * This week and next week from the cached `GET /cycles/current` and `GET /cycles/next`
 * (UI-SPEC Interaction Contract 2). `labelOf(key)` names a cycle the way the UI talks about it:
 * "This week · 2026-W46", "Next week · 2026-W47", or the bare key for any other week, in the
 * reader's language. While the queries load, `current` / `next` are undefined and every key is
 * labelled bare.
 *
 * `currentCounts` / `nextCounts` are the weeks' counts (every ticket in the cycle, whatever its
 * status), so a view that filters can tell an empty week from one where nothing matches.
 */
export const useCycleLabels = () => {
  const { data: currentData } = useGetCycleQuery({ cycle: 'current' })
  const { data: nextData } = useGetCycleQuery({ cycle: 'next' })
  const { t } = useLanguageContext()
  const current: Cycle | undefined = currentData?.cycle
  const next: Cycle | undefined = nextData?.cycle
  const currentCounts: CycleCounts | undefined = currentData?.counts
  const nextCounts: CycleCounts | undefined = nextData?.counts

  const labelOf = (key: string | null | undefined): string => {
    if (!key) return ''
    if (current && key === current.key) return `${t('list.filter.thisWeek')} · ${key}`
    if (next && key === next.key) return `${t('list.filter.nextWeek')} · ${key}`
    return key
  }

  return { current, next, currentCounts, nextCounts, labelOf }
}
