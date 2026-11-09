import { useCallback, useState, type ReactNode } from 'react'
import { Alert, Button, Card, Empty, Flex, Grid, Skeleton, Space, Typography, theme } from 'antd'
import { CheckCircleOutlined } from '@ant-design/icons'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { formatCycleRange } from '@/entities/Cycle'
import {
  parseReportCycleRef,
  useGetTeamReportQuery,
  type MissingMember,
  type ReportWeek,
  type TeamReport,
} from '@/entities/Report'
import { useGetTeamChatQuery } from '@/entities/Telegram'
import { ReportWeekSelector } from '@/widgets/ReportWeekSelector'
import { TeamChatLine } from '@/features/ConnectTeamChat'
import { CopyTeamReportButton } from '@/features/CopyTeamReport'
import { CreateMissingDraftsButton } from '@/features/GenerateDrafts'
import { PostTeamReportButton } from '@/features/PostTeamReport'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteReport, getRouteTeamReport } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { plural } from '@/shared/lib/plural'
import { ChannelText } from '@/shared/ui/ChannelText'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

const HELPER = 'This is the text for «Еженедельные отчёты». It includes only submitted reports.'

/** The page's `?cycle=` value for links: this week is no param. */
const linkCycle = (ref: string) => (ref === 'current' ? undefined : ref)

const TitleRow = ({ team, cycleRef }: { team?: TeamReport; cycleRef?: string }) => {
  const navigate = useNavigate()
  return (
    <Flex align="baseline" justify="space-between" gap={8} wrap>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          Team report
        </Title>
        {team && (
          <Text type="secondary">
            {team.cycle.key} · {formatCycleRange(team.cycle.first_day, team.cycle.last_day)}
          </Text>
        )}
      </Flex>
      <Button
        type="link"
        style={{ paddingInline: 0 }}
        onClick={() => navigate(getRouteReport(cycleRef && linkCycle(cycleRef)))}
      >
        Open my report
      </Button>
    </Flex>
  )
}

/** Who has not submitted (U20): avatar, name and whether a draft exists. No times, no ranking. */
const MissingList = ({ missing }: { missing: MissingMember[] }) => {
  const { token } = theme.useToken()
  return (
    <Flex vertical gap={8}>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        Not submitted yet:
      </Text>
      <Flex vertical>
        {missing.map((m, i) => (
          <Flex
            key={m.id}
            align="center"
            gap={8}
            style={{
              padding: '8px 0',
              borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
            }}
          >
            <UserAvatar name={m.name} size="small" color={m.avatar_color} />
            <Text>{m.name}</Text>
            <Text type="secondary">{m.has_draft ? 'Draft started' : 'No draft yet'}</Text>
          </Flex>
        ))}
      </Flex>
    </Flex>
  )
}

const Submissions = ({ team }: { team: TeamReport }) => {
  const { token } = theme.useToken()
  if (team.expected === 0) {
    return (
      <Text type="secondary">
        No members on the roster yet. Leads' reports still appear in the text.
      </Text>
    )
  }
  if (team.missing.length === 0) {
    return (
      <Flex align="center" gap={8}>
        <CheckCircleOutlined style={{ color: token.colorSuccess }} />
        <Text>Everyone on the roster has submitted.</Text>
      </Flex>
    )
  }
  return <MissingList missing={team.missing} />
}

/**
 * The lead's team report (`/report/team`, UI-SPEC "Team report", D-03, D-05, D-11, D-12, D-24):
 * how many roster members submitted, who is missing (and whether **Create missing drafts** would
 * help), and the channel text the server built from the stored submissions, copied in one click.
 * Lead-only on the server; `RequireLead` wraps the route. The `cycle` value is checked before
 * anything is fetched, like My report.
 */
export const TeamReportPage = () => {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const ref = parseReportCycleRef(params.get('cycle'))
  if (ref === null) {
    return (
      <Flex vertical gap={16} style={{ maxWidth: 880 }}>
        <TitleRow />
        <Alert
          type="warning"
          showIcon
          title="That week isn't valid. Cycle keys look like 2026-W46."
          action={<Button onClick={() => navigate(getRouteTeamReport())}>Show this week</Button>}
        />
      </Flex>
    )
  }
  return <TeamWeekView key={ref} cycleRef={ref} />
}

/** Where and when the report went (T15): this visit's confirm, or the server's `posted`. */
interface Posted {
  chatTitle: string | null
  at: string
}

/** The line under the Team chat line after a post (UI-SPEC "Posted"). The title is React text. */
const PostedLine = ({ posted }: { posted: Posted }) => {
  const { token } = theme.useToken()
  return (
    <Space size={8} align="start">
      <CheckCircleOutlined aria-hidden style={{ color: token.colorSuccess }} />
      <Text style={{ overflowWrap: 'anywhere' }}>
        Posted to{' '}
        {posted.chatTitle ? (
          <Text strong style={{ overflowWrap: 'anywhere' }}>
            {posted.chatTitle}
          </Text>
        ) : (
          'the team chat'
        )}{' '}
        at {formatTimestamp(posted.at)}. If more people submit, you can post the updated report.
      </Text>
    </Space>
  )
}

const TeamWeekView = ({ cycleRef }: { cycleRef: string }) => {
  const navigate = useNavigate()
  const screens = Grid.useBreakpoint()
  // `currentData` belongs to this week only; a refetch (after Create missing drafts) keeps it.
  // Members submit while the lead has the tab open: coming back to it (focus, reconnect, or this
  // page again) asks the server again, so Copy team report never copies a stale text (UI1-WR-03).
  const { currentData: team, error, isError, refetch } = useGetTeamReportQuery(
    { cycle: cycleRef },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  // The team chat is read once here and passed down (UI-SPEC Contract 3, 4). Its loading or
  // failure never holds up the card or Copy: the line alone shows it.
  const teamChat = useGetTeamChatQuery(undefined, { refetchOnFocus: true })
  // The Posted line lives for this week's view (the view is keyed by the week).
  const [posted, setPosted] = useState<Posted | null>(null)
  const onPosted = useCallback((chatTitle: string | null, at: string) => setPosted({ chatTitle, at }), [])
  const { refetch: refetchTeamChat } = teamChat
  const onTeamChatChanged = useCallback(() => void refetchTeamChat(), [refetchTeamChat])
  const week: ReportWeek =
    team?.week ?? (cycleRef === 'current' ? 'current' : cycleRef === 'previous' ? 'previous' : 'past')
  const code = isError && !team ? getErrorCode(error) : null

  const header = (
    <Flex vertical gap={16}>
      <TitleRow team={team} cycleRef={cycleRef} />
      <ReportWeekSelector
        week={week}
        cycleKey={team?.cycle.key}
        onSelect={(cycle) => navigate(getRouteTeamReport(cycle))}
      />
    </Flex>
  )

  let body: ReactNode
  if (code === 'not_found') {
    body = (
      <Empty
        description={
          cycleRef === 'previous' ? 'No team report for last week.' : `No team report for ${cycleRef}.`
        }
      />
    )
  } else if (code === 'invalid_cycle_key') {
    // A week after this one (R2-WR-04): never a connection error with a Reload that always fails.
    body = (
      <Alert
        type="warning"
        showIcon
        title="There is no team report for that week yet. Reports exist only for this week and earlier."
        action={<Button onClick={() => navigate(getRouteTeamReport())}>Show this week</Button>}
      />
    )
  } else if (code !== null) {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the team report."
        description={code === 'forbidden' ? errorMessage(code) : 'Check your connection and try again.'}
        action={<Button onClick={() => void refetch()}>Reload team report</Button>}
      />
    )
  } else if (!team) {
    body = (
      <>
        <Card title="Submissions">
          <Skeleton active paragraph={{ rows: 3 }} />
        </Card>
        <Card title="Channel text">
          <Skeleton active paragraph={{ rows: 3 }} />
        </Card>
      </>
    )
  } else {
    const empty = team.team_text === ''
    const chat = teamChat.data
    // T11: Post is the card's one primary once it can post; otherwise Copy stays primary.
    const postable = !!chat?.enabled && chat.bound && !chat.broken
    // Below sm the buttons stack full width, primary first (UI-SPEC Responsive layout).
    const phone = !screens.sm
    const post = (
      <PostTeamReportButton
        key="post"
        cycleKey={team.cycle.key}
        empty={empty}
        teamChat={chat}
        primary={postable}
        block={phone}
        onPosted={onPosted}
        onTeamChatChanged={onTeamChatChanged}
      />
    )
    const copyButton = (
      <CopyTeamReportButton
        key="copy"
        text={team.team_text}
        disabled={empty}
        type={postable ? 'default' : 'primary'}
        block={phone}
      />
    )
    const buttons = phone && !postable ? [copyButton, post] : [post, copyButton]
    const actions = (
      <Flex vertical={phone} wrap={!phone} gap={8}>
        {buttons}
      </Flex>
    )
    const lacksDraft = team.missing.some((m) => !m.has_draft)
    body = (
      <>
        <Card
          // AntD's Card head is already the contract's 16/600 heading style (UI-REVIEW fix 3).
          title={`${team.submitted}/${team.expected} submitted`}
          extra={
            team.editable ? (
              <CreateMissingDraftsButton cycle={cycleRef} disabled={!lacksDraft} />
            ) : undefined
          }
        >
          <Submissions team={team} />
        </Card>
        <Card title="Channel text" extra={screens.md ? actions : undefined}>
          <Flex vertical gap={16}>
            <TeamChatLine teamChat={teamChat} />
            {posted && <PostedLine posted={posted} />}
            {!screens.md && actions}
            <Text type="secondary">
              {HELPER}
              {team.missing.length > 0 &&
                ` ${plural(team.missing.length, 'person', 'people')} ${team.missing.length === 1 ? "hasn't" : "haven't"} submitted yet.` +
                  ' Copying now leaves them out.'}
            </Text>
            {empty ? (
              <Empty description={`Nobody has submitted a report for ${team.cycle.key} yet.`} />
            ) : (
              <ChannelText text={team.team_text} maxHeight={480} />
            )}
          </Flex>
        </Card>
      </>
    )
  }

  return (
    <Flex vertical gap={16} style={{ maxWidth: 880 }}>
      {header}
      {body}
    </Flex>
  )
}
