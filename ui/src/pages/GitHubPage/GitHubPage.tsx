import { Col, Flex, Row, Typography } from 'antd'
import { useGetGithubStatusQuery } from '@/entities/GitHub'
import { DeliveriesCard, JobsCard, ResyncCard, StatusCard } from '@/widgets/GitHubStatus'

const { Title, Text } = Typography

/**
 * The lead's GitHub page (`/github`, UI-SPEC U23, Contract 7): one place to see that the
 * automation is alive. It shows state only; every setting stays in the server env (anti-Jira).
 * `RequireLead` wraps the route and the server refuses members on every call.
 *
 * The org meta reads the same cached status query the Status card polls; this subscription adds
 * no polling of its own. Status and Resync sit side by side at `lg`; Scheduled jobs and Recent
 * deliveries are full width below; below `lg` everything stacks in that order (UI-SPEC
 * Contract 7). Every card loads and fails on its own; Resync all tickets is the only primary.
 */
export const GitHubPage = () => {
  const { data: status } = useGetGithubStatusQuery()
  return (
    <Flex vertical gap={16}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={3} style={{ margin: 0 }}>
          GitHub
        </Title>
        {status && <Text type="secondary">{status.org}</Text>}
      </Flex>
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <StatusCard />
        </Col>
        <Col xs={24} lg={12}>
          <ResyncCard />
        </Col>
        <Col span={24}>
          <JobsCard />
        </Col>
        <Col span={24}>
          <DeliveriesCard />
        </Col>
      </Row>
    </Flex>
  )
}
