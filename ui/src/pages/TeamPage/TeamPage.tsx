import { Alert, Button, Card, Col, Flex, Row, Skeleton, Typography } from 'antd'
import { CarryOutOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import {
  CycleProgressCard,
  useTeamStatusQuery,
  type TeamStatus,
  type TeamTicket,
} from '@/entities/Team'
import { selectUser } from '@/entities/User'
import { ReviewQueueAlert, useGetTeamSettingsQuery } from '@/entities/Wip'
import {
  PersonCard,
  SpecProgressPanel,
  StuckPanel,
  WaitingForReviewPanel,
} from '@/widgets/TeamView'
import { TakeButton } from '@/features/TakeTicket'
import { WipLimitsControl } from '@/features/EditWipLimits'
import { getRouteDaily } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

const TitleRow = ({ status }: { status?: TeamStatus }) => {
  const { t } = useLanguageContext()
  return (
    <Flex align="baseline" gap={8} wrap>
      <Title level={3} style={{ margin: 0 }}>
        {t('team.title')}
      </Title>
      {status && (
        <Text type="secondary">
          {status.cycle.key} · {formatCycleRange(status.cycle.first_day, status.cycle.last_day)}
        </Text>
      )}
      {/* The one daily count, team level (D-12, U29); `daily` is optional-chained so a server
          before 5.4 renders no link. */}
      {status?.daily && (
        <Link to={getRouteDaily()}>
          <CarryOutOutlined aria-hidden />{' '}
          {t('team.dailyCount', {
            posted: status.daily.posted,
            expected: status.daily.expected,
          })}
        </Link>
      )}
    </Flex>
  )
}

// UI-SPEC Interaction Contract 7: cards 2 per row at md–lg, 3 from xxl, one column on phones;
// Stuck (with Waiting for review under it) and Specs side by side from lg, stacked below.
const PERSON_COL = { xs: 24, md: 12, xxl: 8 } as const
const STUCK_COL = { xs: 24, lg: 14 } as const
const SPECS_COL = { xs: 24, lg: 10 } as const

/**
 * The Team page (`/team`, D-14..D-17, UI-SPEC "Team (/team)"): this week's progress, one card per
 * teammate in the server's order (name order), then the stuck tickets with the ready PRs waiting
 * for review under them (Phase 4, U11), and each spec's progress. Under the title, the review
 * banner when the queue is full (5.4 D-07), then the WIP limits control (D-01d): the lead's card,
 * or one read-only line for members.
 * The title row ends with the team's one daily count, **Daily: 6 of 9 posted**, a link to
 * `/daily` (5.4 D-12, D-13).
 * The UI never sorts or groups people by activity, load or status, and shows no per-person
 * numbers. Three calls (Interaction Contract 4, 5.4 UI-SPEC §4): the team status (people, stuck,
 * cycle progress), spec progress and the team settings, each loading and failing on its own; a
 * spec or settings failure never hides the people.
 */
export const TeamPage = () => {
  const me = useSelector(selectUser)
  const { t } = useLanguageContext()
  // `currentData` keeps the cards on screen during a refetch (after Take, on focus). Refetch on
  // focus and reconnect is how this page stays fresh without polling (Interaction Contract 4):
  // teammates mostly change tickets over MCP.
  const { currentData: status, isError, refetch } = useTeamStatusQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    // A teammate's MCP change shows when I come back to the page, not after the 60 s cache (R2-IN-03).
    refetchOnMountOrArgChange: true,
  })
  // Take assigns the caller, so only my own card gets the button (U12). A successful take
  // invalidates the 'team' tag; a conflict refetches before the warning shows.
  const renderTake = (ticket: TeamTicket) => (
    <TakeButton ticket={ticket} size="small" onConflict={refetch} />
  )
  // The limit N marker (D-01c): the same GET /team/settings cache entry WipLimitsControl reads, so
  // RTK sends one request. Loading or failed settings mean no markers; the cards still render.
  const { data: settings } = useGetTeamSettingsQuery()
  const overrides = new Map((settings?.overrides ?? []).map((o) => [o.user_id, o.person_limit]))
  const teamLimit = settings?.wip.person_limit
  const personalLimitOf = (userId: number) => {
    const limit = overrides.get(userId)
    return limit != null && teamLimit != null ? { limit, teamLimit } : undefined
  }

  let teamPart
  let stuckPart
  if (isError && !status) {
    teamPart = (
      <Alert
        type="error"
        showIcon
        title={t('team.loadError')}
        description={t('team.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('team.reloadTeam')}</Button>}
      />
    )
    stuckPart = null
  } else if (!status) {
    teamPart = (
      <>
        <CycleProgressCard progress={undefined} />
        <Row gutter={[16, 16]}>
          {[0, 1].map((i) => (
            <Col key={i} {...PERSON_COL}>
              <Card size="small">
                <Skeleton active avatar paragraph={{ rows: 3 }} />
              </Card>
            </Col>
          ))}
        </Row>
      </>
    )
    stuckPart = (
      <>
        <Card title={t('team.stuck')}>
          <Skeleton active paragraph={{ rows: 3 }} />
        </Card>
        <Card title={t('team.waitingForReview')}>
          <Skeleton active paragraph={{ rows: 2 }} />
        </Card>
      </>
    )
  } else {
    teamPart = (
      <>
        <CycleProgressCard progress={status.cycle_progress} />
        <Row gutter={[16, 16]}>
          {status.people.map((person) => {
            const isMe = person.id === me?.id
            return (
              <Col key={person.id} {...PERSON_COL}>
                <PersonCard
                  person={person}
                  today={status.today}
                  isMe={isMe}
                  renderTake={isMe ? renderTake : undefined}
                  personalLimit={personalLimitOf(person.id)}
                  teamDaily={status.daily}
                />
              </Col>
            )
          })}
        </Row>
      </>
    )
    // Waiting for review sits with Stuck: both flag work, never people (U11).
    stuckPart = (
      <>
        <StuckPanel
          items={status.stuck}
          stuckAfterDays={status.stuck_after_days}
          today={status.today}
        />
        <WaitingForReviewPanel items={status.prs_waiting_review ?? []} />
      </>
    )
  }

  return (
    <Flex vertical gap={16}>
      <TitleRow status={status} />
      {/* The review banner, only when the queue is full (D-07, UI-SPEC §4); `wip` is
          optional-chained so a response from a server before 5.4 renders none. */}
      {status?.wip?.review && <ReviewQueueAlert review={status.wip.review} />}
      {/* Loads GET /team/settings itself, in parallel with the team status; each fails on its
          own (UI-SPEC §4). The Add override picker offers the roster once it has loaded. */}
      <WipLimitsControl people={status?.people ?? []} />
      {teamPart}
      <Row gutter={[16, 16]}>
        {stuckPart && (
          <Col {...STUCK_COL}>
            <Flex vertical gap={16}>
              {stuckPart}
            </Flex>
          </Col>
        )}
        <Col {...(stuckPart ? SPECS_COL : { xs: 24 })}>
          <SpecProgressPanel />
        </Col>
      </Row>
    </Flex>
  )
}
