import { Card, Col, Empty, Row, Space, Spin, Typography } from 'antd'
import { useParams } from 'react-router-dom'
import {
  useGetTicketQuery,
  useListEventsQuery,
  useListTicketAttachmentsQuery,
} from '@/entities/Ticket'
import { TicketSidebar, TitleAndBody } from '@/features/EditTicket'
import { CommentsFeed } from '@/widgets/CommentsFeed'
import { CommentForm } from '@/features/CommentForm'
import { ActivityTimeline } from '@/widgets/ActivityTimeline'
import { AttachmentsPanel } from '@/widgets/AttachmentsPanel'

const { Title } = Typography

export const TicketPage = () => {
  const { id } = useParams<{ id: string }>()
  const ticketId = Number(id)
  const { data, isLoading } = useGetTicketQuery(ticketId, { skip: Number.isNaN(ticketId) })
  const { data: events = [] } = useListEventsQuery(ticketId, { skip: Number.isNaN(ticketId) })
  const { data: attachments = [], refetch: refetchAttachments } = useListTicketAttachmentsQuery(
    ticketId, { skip: Number.isNaN(ticketId) },
  )

  if (isLoading) return <Spin />
  if (!data) return <Empty description={`Ticket #${id} not found.`} />

  return (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={17}>
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card>
            <TitleAndBody ticket={data} />
          </Card>
          <AttachmentsPanel attachments={attachments} onChanged={refetchAttachments} />
          <Card>
            <Title level={5} style={{ marginTop: 0 }}>Comments</Title>
            <CommentsFeed ticketId={ticketId} />
            <div style={{ marginTop: 16 }}>
              <CommentForm ticketId={ticketId} />
            </div>
          </Card>
        </Space>
      </Col>
      <Col xs={24} lg={7}>
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <TicketSidebar ticket={data} />
          <Card size="small" title="Activity">
            <ActivityTimeline events={events} />
          </Card>
        </Space>
      </Col>
    </Row>
  )
}
