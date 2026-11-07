import { useEffect } from 'react'
import { Card, Col, Empty, Row, Space, Spin, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import {
  formatTicketKey,
  parseTicketRef,
  useGetTicketQuery,
  useListEventsQuery,
  useListTicketAttachmentsQuery,
} from '@/entities/Ticket'
import { TicketSidebar, TitleAndBody } from '@/features/EditTicket'
import { CopyBranchButton } from '@/features/CopyBranch'
import { CommentsFeed } from '@/widgets/CommentsFeed'
import { CommentForm } from '@/features/CommentForm'
import { ActivityTimeline } from '@/widgets/ActivityTimeline'
import { AttachmentsPanel } from '@/widgets/AttachmentsPanel'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'

const { Title } = Typography

const isNotFound = (error: unknown) =>
  getErrorCode(error) === 'not_found' ||
  (typeof error === 'object' && error !== null && 'status' in error && error.status === 404)

// `/tickets/:ref` takes `UL-42`, `ul-42`, `42` or `#42` (D-05). The ref is parsed before any
// request, so a malformed one never reaches the server. Once the ticket loads, the URL is
// replaced with its canonical key, which can only be the server's `UL-{id}` for that ticket.
export const TicketPage = () => {
  const { ref = '' } = useParams<{ ref: string }>()
  const navigate = useNavigate()
  const id = parseTicketRef(ref)
  const skip = id === null
  const ticketId = id ?? 0
  // currentData, not data: data keeps the previous ticket while the next one loads, which would
  // rewrite the URL to the wrong key.
  const { currentData: data, isFetching, error } = useGetTicketQuery(ticketId, { skip })
  const { data: events = [] } = useListEventsQuery(ticketId, { skip })
  const { data: attachments = [], refetch: refetchAttachments } = useListTicketAttachmentsQuery(
    ticketId, { skip },
  )

  useEffect(() => {
    if (data && data.id === id && data.key && ref !== data.key) {
      navigate(getRouteTicket(data.key), { replace: true })
    }
  }, [data, id, ref, navigate])

  if (id === null) {
    return <Empty description={`There's no ticket “${ref}”. Ticket keys look like UL-42.`} />
  }
  if (!data && isFetching) return <Spin />
  if (!data) {
    const description = !error || isNotFound(error)
      ? `${formatTicketKey(id)} doesn't exist. It may have been deleted.`
      : errorMessage(getErrorCode(error))
    return <Empty description={description} />
  }

  return (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={17}>
        <Space orientation="vertical" size={16} style={{ width: '100%' }}>
          <Card>
            <TitleAndBody
              ticket={data}
              actions={<CopyBranchButton branchName={data.branch_name} />}
            />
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
        <Space orientation="vertical" size={16} style={{ width: '100%' }}>
          <TicketSidebar ticket={data} />
          <Card size="small" title="Activity">
            <ActivityTimeline events={events} />
          </Card>
        </Space>
      </Col>
    </Row>
  )
}
