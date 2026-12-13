import { useState } from 'react'
import { Alert, Button, Flex, Result, Segmented } from 'antd'
import { ApartmentOutlined, TableOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { isBacklogNum, isValidPhaseNum, useGetPhaseQuery, type PhaseDetail as PhaseData } from '@/entities/Phase'
import { selectIsLead } from '@/entities/User'
import { getErrorCode } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteRoadmap } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import { CycleTicketTable } from '@/widgets/CycleTicketTable'
import { PhaseDependencyGraph } from '@/widgets/PhaseDependencyGraph'
import { PhaseBreadcrumb, PhaseDetail, PhaseDetailSkeleton } from '@/widgets/PhaseDetail'

// UI-SPEC "Phase detail" 404: an unknown number, or one that fails the number rule. The number in
// the copy is the raw route param, as React text.
const PhaseNotFound = ({ num }: { num: string }) => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Result
      status="404"
      title={t('phase.notFound', { num })}
      subTitle={t('phase.notFoundBody', { num })}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteRoadmap())}>
          {t('phase.goToRoadmap')}
        </Button>
      }
    />
  )
}

/** A 404 `not_found`, or a schema 422 for a number the server's path rule refuses. */
const isMissingPhase = (error: unknown) => {
  const code = getErrorCode(error)
  if (code === 'not_found' || code === 'invalid_phase_num') return true
  const status = (error as { status?: unknown } | undefined)?.status
  return status === 404 || status === 422
}

type TicketsView = 'table' | 'graph'

/**
 * The Tickets card body (UI-SPEC Contract 5, P16): a Table | Graph switch over the table or the
 * dependency graph. The page composes both widgets (a widget never imports a widget). The choice
 * lives in the URL as `?view=graph`; only that exact value picks the graph, anything else is the
 * table (T-09-32). A switch replaces the history entry, so it piles up nothing. The graph is
 * mounted, and so fetched, only while it is chosen.
 */
const TicketsSlot = ({ phase }: { phase: PhaseData }) => {
  const [searchParams, setSearchParams] = useSearchParams()
  const { t } = useLanguageContext()
  const view: TicketsView = searchParams.get('view') === 'graph' ? 'graph' : 'table'
  const options = [
    { value: 'table' as const, label: t('phase.viewTable'), icon: <TableOutlined aria-hidden /> },
    { value: 'graph' as const, label: t('phase.viewGraph'), icon: <ApartmentOutlined aria-hidden /> },
  ]
  // No tickets: PhaseDetail shows its empty line instead of the slot, so no switch either.
  if (phase.tickets.length === 0) return <CycleTicketTable tickets={phase.tickets} />
  const setView = (next: TicketsView) =>
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev)
        if (next === 'graph') params.set('view', 'graph')
        else params.delete('view')
        return params
      },
      { replace: true },
    )
  return (
    <Flex vertical gap={16}>
      <Segmented<TicketsView>
        aria-label={t('phase.ticketsViewAria')}
        options={options}
        value={view}
        onChange={setView}
        style={{ alignSelf: 'flex-start' }}
      />
      {view === 'graph' ? (
        <PhaseDependencyGraph num={phase.num} />
      ) : (
        <CycleTicketTable tickets={phase.tickets} />
      )}
    </Flex>
  )
}

const titleOf = (num: string, language: Language) =>
  isBacklogNum(num)
    ? `${num} · ${translate(language, 'nav.roadmap')} · ${APP_NAME}`
    : `${translate(language, 'phase.crumbPhase', { num })} · ${translate(
        language,
        'nav.roadmap',
      )} · ${APP_NAME}`

/**
 * `/roadmap/:num` (D-11, UI-SPEC Contract 3): one phase for every signed-in user, with its goal,
 * success criteria, dependencies and tickets. Lead controls hide by role; the server refuses
 * member writes (D-08, D-12), so the route has no lead gate.
 *
 * The route param is checked before anything is fetched: the generated `getPhase` puts it into
 * the request path unencoded, and React Router decodes `%2F`, so `/roadmap/..%2Fusers` would
 * otherwise send an authenticated `GET /api/v1/users` (CR-UI-01). An invalid number sends nothing.
 */
export const PhasePage = () => {
  const { num = '' } = useParams<{ num: string }>()
  if (!isValidPhaseNum(num)) return <PhaseNotFound num={num} />
  return <PhaseView num={num} />
}

const PhaseView = ({ num }: { num: string }) => {
  const isLead = useSelector(selectIsLead)
  const { language, t } = useLanguageContext()
  // Ticket progress changes over MCP all day: refetch on focus, reconnect and every visit (U32).
  // `currentData` belongs to this number only, so following a dependency link never shows the
  // previous phase under the new breadcrumb.
  const { currentData, error, isError, isFetching, isSuccess, refetch } = useGetPhaseQuery(
    { num },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  // A rejected refetch keeps the cached phase in `currentData`. A 404 means the phase was
  // renumbered or deleted meanwhile, so it replaces the stale phase; the lead's controls would
  // otherwise act on a number that no longer exists.
  //
  // RTK Query keeps both the old `data` and the old `error` while a new request runs, and a later
  // failure (offline, 502) replaces the 404's error. So the 404 is remembered for this number
  // until a fetch succeeds: a focus or reconnect refetch never brings the deleted phase back,
  // neither while it runs nor when it fails for another reason (WR-01, round 2).
  const [goneNum, setGoneNum] = useState<string | null>(null)
  const answered404 = isError && !isFetching && isMissingPhase(error)
  const fetchedOk = isSuccess && !isFetching && !isError
  // Adjusted during render (React's "storing information from previous renders"), not in an
  // effect, so the stale phase never paints for one frame.
  if (answered404 && goneNum !== num) setGoneNum(num)
  else if (fetchedOk && goneNum === num) setGoneNum(null)
  // A remount within `keepUnusedDataFor` starts with no memory, but the cache still holds the 404
  // as its last error while the mount refetch runs.
  const missing =
    answered404 || (goneNum === num && !fetchedOk) || (isFetching && isMissingPhase(error))
  useDocumentTitle(currentData && !missing ? titleOf(currentData.num, language) : undefined)

  if (missing) return <PhaseNotFound num={num} />
  if (isError && !currentData) {
    return (
      <Flex vertical gap={16}>
        <PhaseBreadcrumb num={num} />
        <Alert
          type="error"
          showIcon
          title={t('phase.loadFailed')}
          description={t('roadmap.checkConnection')}
          action={<Button onClick={() => void refetch()}>{t('phase.reload')}</Button>}
        />
      </Flex>
    )
  }
  if (!currentData) return <PhaseDetailSkeleton num={num} />

  const detail = (
    <PhaseDetail
      phase={currentData}
      isLead={isLead}
      ticketsSlot={<TicketsSlot phase={currentData} />}
    />
  )
  if (!isError) return detail
  // Any other failed background refetch: keep the last good phase, but say it may be out of date.
  return (
    <Flex vertical gap={16}>
      <Alert
        type="warning"
        showIcon
        title={t('phase.refreshFailed')}
        description={t('phase.refreshBody')}
        action={<Button onClick={() => void refetch()}>{t('phase.reload')}</Button>}
      />
      {detail}
    </Flex>
  )
}
