import { Flex, Segmented, Select } from 'antd'
import { HistoryOutlined } from '@ant-design/icons'
import { formatCycleRange, useGetCycleQuery, useListCyclesQuery } from '@/entities/Cycle'
import type { ReportWeek } from '@/entities/Report'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  /** The week on screen; `past` selects no segment. */
  week: ReportWeek
  /** Its key (`2026-W44`), shown in Past weeks for a past week. */
  cycleKey?: string
  /** `undefined` = this week, `previous` = last week, a key = a past week. */
  onSelect: (cycle: string | undefined) => void
}

const PAST_LIMIT = 20

// ISO years have 53 weeks when they start on a Thursday, or on a Wednesday in a leap year.
const weeksIn = (year: number) => {
  const p = (y: number) => (y + Math.floor(y / 4) - Math.floor(y / 100) + Math.floor(y / 400)) % 7
  return p(year) === 4 || p(year - 1) === 3 ? 53 : 52
}

/** The ISO week before `2026-W46` (`2026-W45`; `2027-W01` → `2026-W53`), or null. */
const previousKey = (key: string | undefined): string | null => {
  const m = key ? /^(\d{4})-W(\d{2})$/.exec(key) : null
  if (!m) return null
  const [year, week] = [Number(m[1]), Number(m[2])]
  const [y, w] = week > 1 ? [year, week - 1] : [year - 1, weeksIn(year - 1)]
  return `${y}-W${String(w).padStart(2, '0')}`
}

/**
 * The report week picker (D-02, UI-SPEC U18), shared by My report and the team report:
 * **This week** · **Last week** (both editable), then **Past weeks** with the closed weeks older
 * than last week, newest first, at most 20, which open read-only.
 */
export const ReportWeekSelector = ({ week, cycleKey, onSelect }: Props) => {
  const { t } = useLanguageContext()
  const { data: current } = useGetCycleQuery({ cycle: 'current' })
  // Two more than shown: last week (and an early-closed current week) are filtered out below.
  const { data: closed, isLoading } = useListCyclesQuery({
    status: 'closed',
    limit: PAST_LIMIT + 2,
  })
  const currentKey = current?.cycle?.key
  const lastWeekKey = previousKey(currentKey)
  const past = (closed?.items ?? [])
    .filter((c) => c.key !== currentKey && c.key !== lastWeekKey)
    // Keys sort chronologically (`2026-W09` < `2026-W10`), so "older than last week" is a compare.
    .filter((c) => lastWeekKey === null || c.key < lastWeekKey)
    .slice(0, PAST_LIMIT)

  return (
    <Flex gap={8} wrap align="center">
      <Segmented
        aria-label={t('report.weekAria')}
        value={week === 'past' ? '' : week}
        options={[
          { label: t('report.thisWeek'), value: 'current' },
          { label: t('report.lastWeek'), value: 'previous' },
        ]}
        onChange={(v) => onSelect(v === 'previous' ? 'previous' : undefined)}
      />
      <Select
        aria-label={t('report.pastWeeks')}
        prefix={<HistoryOutlined />}
        placeholder={t('report.pastWeeks')}
        style={{ minWidth: 220 }}
        value={week === 'past' ? cycleKey : undefined}
        loading={isLoading}
        // At most 20 rows: render them all (the virtual list only renders what it measures).
        virtual={false}
        notFoundContent={t('report.noOlderWeeks')}
        options={past.map((c) => ({
          value: c.key,
          label: `${c.key} · ${formatCycleRange(c.first_day, c.last_day)}`,
        }))}
        onChange={(key: string) => onSelect(key)}
      />
    </Flex>
  )
}
