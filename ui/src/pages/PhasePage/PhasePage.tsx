import { Alert, Button, Flex, Result } from 'antd'
import { useSelector } from 'react-redux'
import { useNavigate, useParams } from 'react-router-dom'
import { isBacklogNum, isValidPhaseNum, useGetPhaseQuery } from '@/entities/Phase'
import { selectIsLead } from '@/entities/User'
import { getErrorCode } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteRoadmap } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { CycleTicketTable } from '@/widgets/CycleTicketTable'
import { PhaseBreadcrumb, PhaseDetail, PhaseDetailSkeleton } from '@/widgets/PhaseDetail'

// UI-SPEC "Phase detail" 404: an unknown number, or one that fails the number rule. The number in
// the copy is the raw route param, as React text.
const PhaseNotFound = ({ num }: { num: string }) => {
  const navigate = useNavigate()
  return (
    <Result
      status="404"
      title={`No phase ${num}`}
      subTitle={`There's no phase ${num} on the roadmap. It may have been renumbered or deleted.`}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteRoadmap())}>
          Go to Roadmap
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

const titleOf = (num: string) =>
  isBacklogNum(num) ? `${num} · Roadmap · ${APP_NAME}` : `Phase ${num} · Roadmap · ${APP_NAME}`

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
  // Ticket progress changes over MCP all day: refetch on focus, reconnect and every visit (U32).
  // `currentData` belongs to this number only, so following a dependency link never shows the
  // previous phase under the new breadcrumb.
  const { currentData, error, isError, refetch } = useGetPhaseQuery(
    { num },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  useDocumentTitle(currentData ? titleOf(currentData.num) : undefined)

  if (isError && !currentData) {
    if (isMissingPhase(error)) return <PhaseNotFound num={num} />
    return (
      <Flex vertical gap={16}>
        <PhaseBreadcrumb num={num} />
        <Alert
          type="error"
          showIcon
          title="Couldn't load this phase."
          description="Check your connection and try again."
          action={<Button onClick={() => void refetch()}>Reload phase</Button>}
        />
      </Flex>
    )
  }
  if (!currentData) return <PhaseDetailSkeleton num={num} />

  return (
    <PhaseDetail
      phase={currentData}
      isLead={isLead}
      ticketsSlot={<CycleTicketTable tickets={currentData.tickets} />}
    />
  )
}
