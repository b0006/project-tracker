import { Alert, Button, Card, Col, Flex, Row, Skeleton, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { formatCycleRange } from '@/entities/Cycle'
import { useTeamStatusQuery, type TeamStatus, type TeamTicket } from '@/entities/Team'
import { selectUser } from '@/entities/User'
import { PersonCard, StuckPanel } from '@/widgets/TeamView'
import { TakeButton } from '@/features/TakeTicket'

const { Title, Text } = Typography

const TitleRow = ({ status }: { status?: TeamStatus }) => (
  <Flex align="baseline" gap={8} wrap>
    <Title level={3} style={{ margin: 0 }}>
      Team
    </Title>
    {status && (
      <Text type="secondary">
        {status.cycle.key} · {formatCycleRange(status.cycle.first_day, status.cycle.last_day)}
      </Text>
    )}
  </Flex>
)

const PERSON_COL = { xs: 24, md: 12, xxl: 8 } as const

/**
 * The Team page (`/team`, D-14, UI-SPEC "Team (/team)"): one card per teammate in the server's
 * order (name order). The UI never sorts or groups people by activity, load or status, and shows
 * no per-person numbers.
 */
export const TeamPage = () => {
  const me = useSelector(selectUser)
  // `currentData` keeps the cards on screen during a refetch (after Take, on focus).
  const { currentData: status, isError, refetch } = useTeamStatusQuery()
  // Take assigns the caller, so only my own card gets the button (U12). A successful take
  // invalidates the 'team' tag; a conflict refetches before the warning shows.
  const renderTake = (t: TeamTicket) => (
    <TakeButton ticket={t} size="small" onConflict={refetch} />
  )

  let body
  if (isError && !status) {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the team."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload team</Button>}
      />
    )
  } else if (!status) {
    body = (
      <Row gutter={[16, 16]}>
        {[0, 1].map((i) => (
          <Col key={i} {...PERSON_COL}>
            <Card size="small">
              <Skeleton active avatar paragraph={{ rows: 3 }} />
            </Card>
          </Col>
        ))}
      </Row>
    )
  } else {
    body = (
      <>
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
                />
              </Col>
            )
          })}
        </Row>
        <StuckPanel items={status.stuck} stuckAfterDays={status.stuck_after_days} />
      </>
    )
  }

  return (
    <Flex vertical gap={16}>
      <TitleRow status={status} />
      {body}
    </Flex>
  )
}
