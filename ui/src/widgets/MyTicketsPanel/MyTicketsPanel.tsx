import { Card, Empty, List, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { TicketKey, type Ticket } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { PRIORITY_COLOR, STATUS_COLOR } from '@/shared/lib/tickets/display'

const { Text } = Typography

interface Props {
  tickets: Ticket[]
}

export const MyTicketsPanel = ({ tickets }: Props) => (
  <Card title="My open tickets" size="small">
    {tickets.length === 0 ? (
      <Empty description="Nothing assigned to you right now." />
    ) : (
      <List
        size="small"
        dataSource={tickets}
        renderItem={(ticket) => (
          <List.Item>
            <Link to={getRouteTicket(ticket.key || ticket.id)} style={{ flex: 1 }}>
              <TicketKey id={ticket.id} ticketKey={ticket.key} />{' '}
              <Text strong>{ticket.title}</Text>
            </Link>
            <Tag color={STATUS_COLOR[ticket.status] ?? 'default'}>{ticket.status}</Tag>
            <Tag color={PRIORITY_COLOR[ticket.priority] ?? 'default'}>{ticket.priority}</Tag>
          </List.Item>
        )}
      />
    )}
  </Card>
)
