import { useRef, useState, type ReactNode } from 'react'
import {
  Alert,
  App,
  Button,
  Empty,
  Flex,
  Result,
  Segmented,
  Select,
  Spin,
  Tag,
  Typography,
} from 'antd'
import { CalendarOutlined, HistoryOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useNavigate, useParams } from 'react-router-dom'
import {
  formatCycleDate,
  formatCycleRange,
  parseCycleRef,
  useCycleLabels,
  useGetCycleQuery,
  useListCyclesQuery,
  usePlanCycleMutation,
  type Cycle,
  type CycleCounts,
} from '@/entities/Cycle'
import { selectIsLead } from '@/entities/User'
import { CycleTicketTable } from '@/widgets/CycleTicketTable'
import { UnassignedPanel } from '@/widgets/UnassignedPanel'
import { CycleHistory } from '@/widgets/CycleHistory'
import { CloseCycleButton } from '@/features/CloseCycle'
import {
  PlanBar,
  PlanCandidates,
  PlanReviewModal,
  usePlanMode,
  type PlanPreview,
} from '@/features/PlanCycle'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteCycle, getRouteCycles } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { counted, translate, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

type Kind = 'current' | 'next' | 'past'

const kindOf = (c: Cycle): Kind => (c.is_current ? 'current' : c.is_next ? 'next' : 'past')

const STATUS_KEYS: Record<string, TranslationKey> = {
  active: 'cycles.status.active',
  planned: 'cycles.status.planned',
  closed: 'cycles.status.closed',
}

// Tickets counted on the count line (`4 tickets` / `4 тикета`).
const TICKET_FORMS = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

const isMissingCycle = (error: unknown) => {
  const code = getErrorCode(error)
  if (code === 'not_found' || code === 'invalid_cycle_key') return true
  const status = (error as { status?: unknown } | undefined)?.status
  // A key longer than the path limit is a schema 422 without a code: still "no such cycle".
  return status === 404 || status === 422
}

const countLine = (counts: CycleCounts, kind: Kind, language: Language, t: (key: TranslationKey, params?: Record<string, string | number>) => string) => {
  const parts = [
    counted(counts.tickets, language, TICKET_FORMS),
    t('cycles.count.done', { n: counts.done }),
  ]
  if (kind === 'current') parts.push(t('cycles.count.unassigned', { n: counts.unassigned }))
  return parts.join(' · ')
}

// "Closed Nov 6, 2026", plus " · closed early" when a lead closed it before its window ended.
// Under `ru` the same line reads "Закрыт 6 нояб. 2026 г. · закрыт досрочно".
const closedLine = (c: Cycle, language: Language): string | null => {
  if (!c.closed_at) return null
  const date = formatCycleDate(new Date(c.closed_at), language)
  const early = new Date(c.closed_at).getTime() < new Date(c.ends_at).getTime()
  return `${translate(language, 'cycles.closedOn', { date })}${early ? translate(language, 'cycles.closedEarly') : ''}`
}

const PAST_LIMIT = 20

const EMPTY_KEYS: Record<'current' | 'next', { heading: TranslationKey; lead: TranslationKey; member: TranslationKey }> = {
  current: {
    heading: 'cycles.empty.current.heading',
    lead: 'cycles.empty.current.lead',
    member: 'cycles.empty.current.member',
  },
  next: {
    heading: 'cycles.empty.next.heading',
    lead: 'cycles.empty.next.lead',
    member: 'cycles.empty.next.member',
  },
}

const CycleEmpty = ({
  kind,
  isLead,
  action,
}: {
  kind: 'current' | 'next'
  isLead: boolean
  action?: ReactNode
}) => {
  const { t } = useLanguageContext()
  const copy = EMPTY_KEYS[kind]
  return (
    <Empty
      description={
        <Flex vertical gap={4} align="center">
          <Text strong>{t(copy.heading)}</Text>
          <Text type="secondary">{t(isLead ? copy.lead : copy.member)}</Text>
        </Flex>
      }
    >
      {isLead && action}
    </Empty>
  )
}

// UI-SPEC "Cycles page": an unknown or invalid key. The cycle key in the body stays verbatim.
const CycleNotFound = ({ refKey }: { refKey: string }) => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Result
      status="404"
      title={t('cycles.notFound.title')}
      subTitle={t('cycles.notFound.body', { key: refKey })}
      style={{ paddingTop: 48 }}
      extra={<Button type="primary" onClick={() => navigate(getRouteCycles())}>{t('cycles.notFound.go')}</Button>}
    />
  )
}

/**
 * The Cycles page (UI-SPEC "Cycles page", U5/U6): `/cycles` is this week, `/cycles/next` next
 * week and `/cycles/2026-W45` a past week. Everyone sees the week's tickets and counts. There are
 * no progress bars, points or per-person numbers here (anti-Jira, U16): only the count line.
 *
 * The route param is checked before anything is fetched: the generated `getCycle` puts it into
 * the request path unencoded, and React Router decodes `%2F`, so `/cycles/..%2Fhealth` would
 * otherwise send an authenticated `GET /api/v1/health` (CR-UI-01). An invalid ref sends nothing.
 */
export const CyclesPage = () => {
  const { key: param } = useParams<{ key?: string }>()
  const raw = param ?? 'current'
  const ref = parseCycleRef(raw)
  if (ref === null) return <CycleNotFound refKey={raw} />
  return <CycleWeek cycleRef={ref} />
}

const CycleWeek = ({ cycleRef: ref }: { cycleRef: string }) => {
  const navigate = useNavigate()
  const isLead = useSelector(selectIsLead)
  const { language, t } = useLanguageContext()
  // `currentData` belongs to this key only, so switching weeks never shows the previous week
  // under the new title; a background refetch of the same key keeps it.
  const { currentData, error, isError, isLoading, refetch } = useGetCycleQuery({ cycle: ref })
  const labels = useCycleLabels()
  const { message } = App.useApp()
  const plan = usePlanMode()
  const [previewPlan] = usePlanCycleMutation()
  // Stops a double click on Review changes before the loading state renders (WR-UI-05).
  const reviewInFlight = useRef(false)
  const [reviewing, setReviewing] = useState(false)
  const [preview, setPreview] = useState<PlanPreview | null>(null)
  // A preview belongs to one week and one Plan-mode session. When the week changes (another
  // route, or `current` rolling over on the refetch the preview itself triggers) or Plan mode is
  // left, it is dropped, so it can never pop open, or be applied, somewhere else (WR-UI-01).
  const previewContext = `${currentData?.cycle?.key ?? ''}|${plan.active}`
  const [previewFor, setPreviewFor] = useState(previewContext)
  if (previewFor !== previewContext) {
    setPreviewFor(previewContext)
    setPreview(null)
  }
  const { data: past, isLoading: pastLoading } = useListCyclesQuery({
    status: 'closed',
    limit: PAST_LIMIT,
  })

  // A 200 body without a cycle is a broken response, never a week to destructure.
  const malformed = currentData !== undefined && !currentData?.cycle
  if ((isError && !currentData) || malformed) {
    if (!malformed && isMissingCycle(error)) return <CycleNotFound refKey={ref} />
    return (
      <Alert
        type="error"
        showIcon
        title={t('cycles.loadError')}
        description={t('list.alert.retryDesc')}
        action={<Button onClick={() => void refetch()}>{t('cycles.reload')}</Button>}
      />
    )
  }

  if (!currentData?.cycle) {
    return (
      <Flex justify="center" style={{ padding: 48 }}>
        <Spin />
      </Flex>
    )
  }

  const { cycle, tickets, counts } = currentData
  const kind = kindOf(cycle)
  const range = formatCycleRange(cycle.first_day, cycle.last_day, language)
  const meta = kind === 'past' ? range : `${cycle.key} · ${range}`
  const titleOf = (c: Cycle): string =>
    kindOf(c) === 'current'
      ? t('list.filter.thisWeek')
      : kindOf(c) === 'next'
        ? t('list.filter.nextWeek')
        : c.key
  const tooltipOf = (c: Cycle | undefined) =>
    c ? `${c.key} · ${formatCycleRange(c.first_day, c.last_day, language)}` : undefined
  // Only this week and next week can be planned; `usePlanMode` is already false for members.
  const planning = plan.active && kind !== 'past'
  const canPlan = isLead && kind !== 'past'

  const planButton = (
    <Button type="primary" icon={<CalendarOutlined />} onClick={() => plan.enter()}>
      {t('cycles.planButton')}
    </Button>
  )

  // The preview is the same request as the apply, with `apply: false` (D-19). The request is
  // stored with the result, and Apply sends exactly that.
  const review = async () => {
    if (reviewInFlight.current) return
    reviewInFlight.current = true
    setReviewing(true)
    const request = { cycleKey: cycle.key, add: plan.add, remove: plan.remove }
    try {
      const result = await previewPlan({
        cycle: request.cycleKey,
        planRequest: { add: request.add, remove: request.remove, apply: false },
      }).unwrap()
      setPreview({ ...request, result })
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      reviewInFlight.current = false
      setReviewing(false)
    }
  }

  return (
    <Flex vertical gap={16}>
      <div>
        <Flex justify="space-between" align="center" gap={8} wrap>
          <Flex align="baseline" gap={8} wrap>
            <Title level={3} style={{ margin: 0 }}>
              {titleOf(cycle)}
            </Title>
            <Text type="secondary">{meta}</Text>
            <Tag color={cycle.status === 'active' ? 'success' : undefined}>
              {STATUS_KEYS[cycle.status] ? t(STATUS_KEYS[cycle.status]) : cycle.status}
            </Tag>
          </Flex>
          {/* Lead buttons are hidden, not disabled, for members (UI-SPEC §1), and hide in Plan
              mode so the bar holds the only primary button. */}
          {canPlan && !planning && (
            <Flex gap={8} wrap>
              {planButton}
              {/* Only the active week can be closed (D-14). */}
              {cycle.status === 'active' && <CloseCycleButton cycle={cycle} />}
            </Flex>
          )}
        </Flex>
        {kind !== 'past' && counts.tickets > 0 && (
          <Text type="secondary" style={{ display: 'block', marginTop: 4 }}>
            {countLine(counts, kind, language, t)}
          </Text>
        )}
        {kind === 'past' && closedLine(cycle, language) && (
          <Text type="secondary" style={{ display: 'block', marginTop: 4 }}>
            {closedLine(cycle, language)}
          </Text>
        )}
      </div>

      <Flex gap={8} wrap align="center">
        <Segmented
          aria-label={t('list.filter.cycle')}
          value={kind === 'past' ? '' : kind}
          options={[
            { label: t('list.filter.thisWeek'), value: 'current', tooltip: tooltipOf(labels.current) },
            { label: t('list.filter.nextWeek'), value: 'next', tooltip: tooltipOf(labels.next) },
          ]}
          onChange={(v) => navigate(v === 'next' ? getRouteCycle('next') : getRouteCycles())}
        />
        <Select
          aria-label={t('cycles.pastSelect')}
          prefix={<HistoryOutlined />}
          placeholder={t('cycles.pastSelect')}
          style={{ minWidth: 220 }}
          value={kind === 'past' ? cycle.key : undefined}
          loading={pastLoading}
          notFoundContent={t('cycles.noPast')}
          options={(past?.items ?? []).map((c) => ({
            value: c.key,
            label: `${c.key} · ${formatCycleRange(c.first_day, c.last_day, language)}`,
          }))}
          onChange={(key: string) => navigate(getRouteCycle(key))}
        />
      </Flex>

      {planning ? (
        <>
          <PlanBar
            cycle={cycle}
            addCount={plan.add.length}
            removeCount={plan.remove.length}
            reviewing={reviewing}
            onReview={() => void review()}
            onExit={plan.exit}
            ignored={plan.ignored}
          />
          {tickets.length > 0 && (
            <CycleTicketTable
              tickets={tickets}
              loading={isLoading}
              planRemove={plan.remove}
              onToggleRemove={plan.toggleRemove}
            />
          )}
          <PlanCandidates active selected={plan.add} onChange={plan.setAdd} />
        </>
      ) : kind === 'past' ? (
        // Past weeks are read-only for everyone: history only, no Plan, Close or Take (D-17).
        <CycleHistory cycleKey={cycle.key} />
      ) : tickets.length === 0 ? (
        <CycleEmpty kind={kind} isLead={isLead} action={planButton} />
      ) : (
        <>
          {/* Only the active week can be taken from (D-21); it sits 16px above the table. */}
          {cycle.status === 'active' && <UnassignedPanel cycleKey={cycle.key} />}
          <CycleTicketTable tickets={tickets} loading={isLoading} />
        </>
      )}

      <PlanReviewModal
        open={planning && preview !== null && preview.cycleKey === cycle.key}
        preview={planning && preview?.cycleKey === cycle.key ? preview : null}
        onClose={() => setPreview(null)}
        onApplied={() => {
          setPreview(null)
          plan.exit()
        }}
      />
    </Flex>
  )
}
