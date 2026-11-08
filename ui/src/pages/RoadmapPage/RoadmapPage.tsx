import { Flex, Typography } from 'antd'
import { useGetRoadmapQuery } from '@/entities/Phase'
import { RoadmapOverview } from '@/widgets/RoadmapOverview'

const { Title, Text } = Typography

/** `/roadmap` (D-11): the overview for every signed-in user; lead controls arrive in 05.2-08/09. */
export const RoadmapPage = () => {
  // Ticket progress changes over MCP all day: refetch on focus, reconnect and every visit (U32).
  const { data } = useGetRoadmapQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  })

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
      {data && <RoadmapOverview data={data} />}
    </Flex>
  )
}
