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
import { plural } from '@/shared/lib/plural'

const { Title, Text } = Typography

type Kind = 'current' | 'next' | 'past'

const kindOf = (c: Cycle): Kind => (c.is_current ? 'current' : c.is_next ? 'next' : 'past')

const STATUS_LABEL: Record<string, string> = {
  active: 'Active',
  planned: 'Planned',
  closed: 'Closed',
}

const TITLE: Record<Kind, (c: Cycle) => string> = {
  current: () => 'This week',
  next: () => 'Next week',
  past: (c) => c.key,
}

const isMissingCycle = (error: unknown) => {
  const code = getErrorCode(error)
  if (code === 'not_found' || code === 'invalid_cycle_key') return true
  const status = (error as { status?: unknown } | undefined)?.status
  // A key longer than the path limit is a schema 422 without a code: still "no such cycle".
  return status === 404 || status === 422
}

const countLine = (counts: CycleCounts, kind: Kind) => {
  const parts = [plural(counts.tickets, 'ticket'), `${counts.done} done`]
  if (kind === 'current') parts.push(`${counts.unassigned} unassigned`)
  return parts.join(' · ')
}

// "Closed Nov 6, 2026", plus " · closed early" when a lead closed it before its window ended.
const closedLine = (c: Cycle) => {
  if (!c.closed_at) return null
  const date = new Date(c.closed_at).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
  const early = new Date(c.closed_at).getTime() < new Date(c.ends_at).getTime()
  return `Closed ${date}${early ? ' · closed early' : ''}`
}

const PAST_LIMIT = 20

const EMPTY_COPY: Record<'current' | 'next', { heading: string; lead: string; member: string }> = {
  current: {
    heading: 'Nothing in this cycle yet',
    lead: 'Plan the week to add tickets. Anything someone moves to IN_PROGRESS joins on its own.',
    member: 'Your lead plans the week. Anything you move to IN_PROGRESS joins it on its own.',
  },
  next: {
    heading: 'Nothing planned for next week yet',
    lead: 'Plan it now, or let it fill on its own: unfinished work from this week carries over when the week ends.',
    member: 'Unfinished work from this week carries over here when the week ends.',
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
  const copy = EMPTY_COPY[kind]
  return (
    <Empty
      description={
        <Flex vertical gap={4} align="center">
          <Text strong>{copy.heading}</Text>
          <Text type="secondary">{isLead ? copy.lead : copy.member}</Text>
        </Flex>
      }
    >
      {isLead && action}
    </Empty>
  )
}

// UI-SPEC "Cycles page": an unknown or invalid key.
const CycleNotFound = ({ refKey }: { refKey: string }) => {
  const navigate = useNavigate()
  return (
    <Result
      status="404"
      title="Cycle not found"
      subTitle={`There's no cycle “${refKey}”. Only this week, next week and past cycles exist, and keys look like 2026-W46.`}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteCycles())}>
          Go to this week
        </Button>
      }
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
        title="Couldn't load this cycle."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload cycle</Button>}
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
  const range = formatCycleRange(cycle.first_day, cycle.last_day)
  const meta = kind === 'past' ? range : `${cycle.key} · ${range}`
  const tooltipOf = (c: Cycle | undefined) =>
    c ? `${c.key} · ${formatCycleRange(c.first_day, c.last_day)}` : undefined
  // Only this week and next week can be planned; `usePlanMode` is already false for members.
  const planning = plan.active && kind !== 'past'
  const canPlan = isLead && kind !== 'past'

  const planButton = (
    <Button type="primary" icon={<CalendarOutlined />} onClick={() => plan.enter()}>
      Plan cycle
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
      message.error(errorMessage(getErrorCode(e)))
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
              {TITLE[kind](cycle)}
            </Title>
            <Text type="secondary">{meta}</Text>
            <Tag color={cycle.status === 'active' ? 'success' : undefined}>
              {STATUS_LABEL[cycle.status] ?? cycle.status}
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
            {countLine(counts, kind)}
          </Text>
        )}
        {kind === 'past' && closedLine(cycle) && (
          <Text type="secondary" style={{ display: 'block', marginTop: 4 }}>
            {closedLine(cycle)}
          </Text>
        )}
      </div>

      <Flex gap={8} wrap align="center">
        <Segmented
          aria-label="Cycle"
          value={kind === 'past' ? '' : kind}
          options={[
            { label: 'This week', value: 'current', tooltip: tooltipOf(labels.current) },
            { label: 'Next week', value: 'next', tooltip: tooltipOf(labels.next) },
          ]}
          onChange={(v) => navigate(v === 'next' ? getRouteCycle('next') : getRouteCycles())}
        />
        <Select
          aria-label="Past cycles"
          prefix={<HistoryOutlined />}
          placeholder="Past cycles"
          style={{ minWidth: 220 }}
          value={kind === 'past' ? cycle.key : undefined}
          loading={pastLoading}
          notFoundContent="No past cycles yet."
          options={(past?.items ?? []).map((c) => ({
            value: c.key,
            label: `${c.key} · ${formatCycleRange(c.first_day, c.last_day)}`,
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
