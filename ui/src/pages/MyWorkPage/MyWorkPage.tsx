import { Alert, Button, Card, Col, Flex, Grid, Row, Skeleton, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import { useGetDashboardQuery } from '@/entities/Dashboard'
import { CycleProgressCard, useGetMyWorkQuery, type MyWork } from '@/entities/Team'
import { selectUser } from '@/entities/User'
import { ReviewQueueAlert } from '@/entities/Wip'
import {
  MyCycleTicketsPanel,
  ReportStatusCard,
  ReviewsRequestedPanel,
  UpcomingMeetingsCard,
  WaitingOnYouPanel,
  YourDailyCard,
} from '@/widgets/MyWork'
import { RecentActivityPanel } from '@/widgets/RecentActivityPanel'
import { getRouteBacklog } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

/** `1 ticket` / `2 tickets` in English, the Russian three forms in `ru`. */
const ticketWord = (count: number, language: Language): string => {
  if (language === 'ru') {
    const mod10 = count % 10
    const mod100 = count % 100
    if (mod10 === 1 && mod100 !== 11) return 'тикет'
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return 'тикета'
    return 'тикетов'
  }
  return count === 1 ? 'ticket' : 'tickets'
}

const TitleRow = ({ work }: { work?: MyWork }) => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Flex justify="space-between" align="center" gap={8} wrap>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          {t('myWork.title')}
        </Title>
        {work && (
          <Text type="secondary">
            {work.cycle.key} · {formatCycleRange(work.cycle.first_day, work.cycle.last_day)}
          </Text>
        )}
      </Flex>
      {/* Default type: on My work the report card's button is the one primary (U8). */}
      <Button icon={<PlusOutlined />} onClick={() => navigate(getRouteBacklog())}>
        {t('myWork.newTicket')}
      </Button>
    </Flex>
  )
}

/**
 * Home (`/`, D-18, D-24, D-26, UI-SPEC "My work (/)"): my tickets in this week's cycle, the mentions waiting on me, the reviews requested from me, my report status,
 * and the week's progress, from one `/me/work` call; "Updates on tickets I watch" still comes from
 * `/dashboard` (Interaction Contract 4). No statistic tiles and no per-person numbers (DASH-02).
 *
 * Layout (Interaction Contract 7, U28): from `lg` This week on the left (16) and My report →
 * Your daily (05.4-12, U27) → Upcoming meetings (07-19, U31) → Waiting on you → Reviews requested → Cycle progress on the right (8); below `lg` one column with My report (then Your daily) first, in DOM order too,
 * because on Friday that is the thing to do. CSS `order` alone cannot give both a stacked right
 * column and that DOM order, so the breakpoint picks the arrangement. `lg === false` decides, so
 * the first render never flashes the stacked layout on a desktop.
 */
export const MyWorkPage = () => {
  const screens = Grid.useBreakpoint()
  const me = useSelector(selectUser)
  const { t, language } = useLanguageContext()
  const stacked = screens.lg === false
  // `currentData` keeps the cards on screen during a refetch (after a mark-read, on focus). Coming
  // back to Home always asks again: opening /report creates the draft and its autosaves change
  // the report status without touching the 'team' tag. Focus and reconnect refetch too
  // (Interaction Contract 4: no polling).
  const { currentData: work, isError, refetch } = useGetMyWorkQuery(undefined, {
    refetchOnMountOrArgChange: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
  })
  const { currentData: dashboard, isError: dashboardError } = useGetDashboardQuery()
  const reload = () => void refetch()

  const thisWeek = (
    <MyCycleTicketsPanel
      groups={work?.this_week}
      isError={isError}
      onReload={reload}
      today={work?.today}
    />
  )
  const report = <ReportStatusCard report={work?.report} isError={isError} onReload={reload} />
  // Right after My report in both layouts (U27); its own `/daily/me` load and error, so a failed
  // daily never hides the rest of My work.
  const daily = <YourDailyCard />
  // Right after Your daily in both layouts (D-17, U31, Interaction Contract 8): its own
  // `/meetings` load; it renders nothing while loading or when no meeting is coming.
  const meetings = <UpcomingMeetingsCard />
  // When /me/work fails, the tickets and report cards carry the error and the reload buttons;
  // the cards with no copy of their own step aside instead of loading forever.
  const failed = isError && !work
  const waiting = failed ? null : <WaitingOnYouPanel items={work?.waiting_on_you} today={work?.today} />
  // `reviews` is optional on the wire: a loaded response without it is an empty list, not a skeleton.
  const reviews = failed ? null : (
    <ReviewsRequestedPanel
      items={work ? (work.reviews ?? []) : undefined}
      hasHandle={!!me?.github_login}
      today={work?.today}
    />
  )
  const progress = failed ? null : (
    <CycleProgressCard progress={work?.cycle_progress} title={t('myWork.cycleProgress')} />
  )

  // A failed /dashboard keeps the card and says so, instead of a skeleton that never resolves.
  const updates = dashboard || dashboardError ? (
    <RecentActivityPanel
      title={t('myWork.updatesTitle')}
      events={dashboard?.my_watched_updates ?? []}
      emptyText={dashboard ? t('myWork.noUpdates') : t('myWork.updatesLoadError')}
    />
  ) : (
    <Card title={t('myWork.updatesTitle')} size="small">
      <Skeleton active paragraph={{ rows: 2 }} />
    </Card>
  )

  return (
    <Flex vertical gap={16}>
      <TitleRow work={work} />
      {/* Right under the title (UI-SPEC §9): the review queue first. Soft, never blocking (D-07).
          `wip` is optional-chained so a response from a server before 5.4 renders no banner. */}
      {work?.wip?.review && <ReviewQueueAlert review={work.wip.review} />}
      {/* Then my own limit (D-07): a warning with no action, and nothing is blocked. */}
      {work?.wip?.me?.over && (
        <Alert
          type="warning"
          showIcon
          title={
            <span style={{ overflowWrap: 'anywhere' }}>
              {t('myWork.wipOverLimit', {
                count: work.wip.me.count,
                tickets: ticketWord(work.wip.me.count, language),
                limit: work.wip.me.limit,
              })}
            </span>
          }
        />
      )}
      {stacked ? (
        <Flex vertical gap={16}>
          {report}
          {daily}
          {meetings}
          {thisWeek}
          {waiting}
          {reviews}
          {progress}
        </Flex>
      ) : (
        <Row gutter={[16, 16]}>
          <Col xs={24} lg={16}>
            {thisWeek}
          </Col>
          <Col xs={24} lg={8}>
            <Flex vertical gap={16}>
              {report}
              {daily}
              {meetings}
              {waiting}
              {reviews}
              {progress}
            </Flex>
          </Col>
        </Row>
      )}
      {updates}
    </Flex>
  )
}
