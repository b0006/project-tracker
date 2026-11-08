import { Alert, Button, Flex, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { useGetRoadmapQuery } from '@/entities/Phase'
import { selectIsLead } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { RoadmapOverview, RoadmapOverviewSkeleton } from '@/widgets/RoadmapOverview'

const { Title, Text } = Typography

/**
 * `/roadmap` (D-11): the overview for every signed-in user. It always says what is going on:
 * loading, failed with a way to retry, empty, or the open phases. Lead controls (New phase,
 * Import roadmap) arrive with 05.2-08 and 05.2-09, in the header and the `emptyActions` slot.
 */
export const RoadmapPage = () => {
  const isLead = useSelector(selectIsLead)
  useDocumentTitle(`Roadmap · ${APP_NAME}`)
  // Ticket progress changes over MCP all day: refetch on focus, reconnect and every visit (U32).
  const { data, isError, refetch } = useGetRoadmapQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  })

  let body
  if (isError && !data) {
    // One query feeds every section, so one Alert replaces the tiles and the sections.
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the roadmap."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload roadmap</Button>}
      />
    )
  } else if (!data) {
    body = <RoadmapOverviewSkeleton />
  } else {
    body = <RoadmapOverview data={data} isLead={isLead} />
  }

  return (
    <Flex vertical gap={16}>
      <div>
        <Title level={3} style={{ margin: 0 }}>
          Roadmap
        </Title>
        <Text type="secondary">
          What the team builds next, phase by phase. Open a phase for its goal, success criteria and
          tickets.
        </Text>
      </div>
      {body}
    </Flex>
  )
}
