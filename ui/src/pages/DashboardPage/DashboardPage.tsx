import { Button, Card, Col, Row, Spin, Statistic, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { selectUser } from '@/entities/User'
import { useGetDashboardQuery } from '@/entities/Dashboard'
import { MyTicketsPanel } from '@/widgets/MyTicketsPanel'
import { RecentActivityPanel } from '@/widgets/RecentActivityPanel'
import { getRouteBacklog, getRouteMyBacklog } from '@/shared/const/router'

const { Title } = Typography

export const DashboardPage = () => {
  const user = useSelector(selectUser)
  const navigate = useNavigate()
  const { data, isLoading } = useGetDashboardQuery()

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>
          Welcome, {user?.name ?? ''}
        </Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => navigate(getRouteBacklog())}>
          New ticket
        </Button>
      </div>

      {isLoading && <Spin />}

      {data && (
        <>
          <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic title="Open" value={data.stats.open} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic title="In progress" value={data.stats.in_progress} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card size="small">
                <Statistic title="Blocked" value={data.stats.blocked} />
              </Card>
            </Col>
            <Col xs={12} md={6}>
              <Card
                size="small"
                hoverable
                onClick={() => navigate(getRouteMyBacklog())}
                style={{ cursor: 'pointer' }}
              >
                <Statistic title="My backlog" value={data.stats.my_backlog} />
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]}>
            <Col xs={24} lg={12}>
              <MyTicketsPanel tickets={data.my_open_tickets} />
            </Col>
            <Col xs={24} lg={12}>
              <RecentActivityPanel
                title="Updates on tickets I watch"
                events={data.my_watched_updates}
                emptyText="No updates on tickets you watch."
              />
            </Col>
          </Row>
        </>
      )}
    </div>
  )
}
