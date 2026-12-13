import { useEffect } from 'react'
import { Card, Col, Empty, Row, Space, Spin, Typography } from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import {
  TicketBadges,
  formatTicketKey,
  parseTicketRef,
  useGetTicketQuery,
  useListEventsQuery,
  useListTicketAttachmentsQuery,
} from '@/entities/Ticket'
import { TicketSidebar, TitleAndBody } from '@/features/EditTicket'
import { EditTicketDependencies } from '@/features/EditTicketDependencies'
import { EditTicketTz } from '@/features/EditTicketTz'
import { CopyBranchButton } from '@/features/CopyBranch'
import { TakeButton } from '@/features/TakeTicket'
import { CommentsFeed } from '@/widgets/CommentsFeed'
import { CommentForm } from '@/features/CommentForm'
import { ActivityTimeline } from '@/widgets/ActivityTimeline'
import { AttachmentsPanel } from '@/widgets/AttachmentsPanel'
import { DevelopmentPanel } from '@/widgets/DevelopmentPanel'
import { TicketDocLinks } from '@/widgets/TicketDocLinks'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { TicketCycleLink, TicketCycleRow } from './ui/TicketCycleRow'

const { Title } = Typography

const CLOSED = ['DONE', 'WONTFIX']

const isNotFound = (error: unknown) =>
  getErrorCode(error) === 'not_found' ||
  (typeof error === 'object' && error !== null && 'status' in error && error.status === 404)

// `/tickets/:ref` takes `UL-42`, `ul-42`, `42` or `#42` (D-05). The ref is parsed before any
// request, so a malformed one never reaches the server. Once the ticket loads, the URL is
// replaced with its canonical key, which can only be the server's `UL-{id}` for that ticket.
export const TicketPage = () => {
  const { language, t } = useLanguageContext()
  const { ref = '' } = useParams<{ ref: string }>()
  const navigate = useNavigate()
  const id = parseTicketRef(ref)
  const skip = id === null
  const ticketId = id ?? 0
  // currentData, not data: data keeps the previous ticket while the next one loads, which would
  // rewrite the URL to the wrong key. Refetched on focus and reconnect: most of the team edits
  // tickets over MCP, and whole-list fields (ТЗ links, assignees) are sent from this copy, so a
  // tab left open must not send back a list a teammate has changed since (ui-features WR-01).
  const { currentData: data, isFetching, error } = useGetTicketQuery(ticketId, {
    skip,
    refetchOnFocus: true,
    refetchOnReconnect: true,
  })
  // The timeline refetches with it, so a teammate's change the card now shows has its Activity
  // line too (R2 IN-03).
  const { data: events = [] } = useListEventsQuery(ticketId, {
    skip,
    refetchOnFocus: true,
    refetchOnReconnect: true,
  })
  const { data: attachments = [], refetch: refetchAttachments } = useListTicketAttachmentsQuery(
    ticketId, { skip },
  )

  useEffect(() => {
    if (data && data.id === id && data.key && ref !== data.key) {
      navigate(getRouteTicket(data.key), { replace: true })
    }
  }, [data, id, ref, navigate])

  if (id === null) {
    return <Empty description={t('ticket.noSuchTicket', { ref })} />
  }
  if (!data && isFetching) return <Spin />
  if (!data) {
    const description = !error || isNotFound(error)
      ? t('ticket.notExist', { key: formatTicketKey(id) })
      : errorMessage(getErrorCode(error), language)
    return <Empty description={description} />
  }

  const hasBadges = data.added_mid_cycle || data.carry_count > 0
  // Badges and the cycle link sit muted under the title (UI-SPEC "Badges", ticket page).
  const meta = hasBadges || data.cycle_key ? (
    <Space size={8} wrap>
      <TicketBadges ticket={data} />
      {data.cycle_key && <TicketCycleLink cycleKey={data.cycle_key} />}
    </Space>
  ) : undefined
  // Anyone may take an open ticket nobody owns (D-20, U10); the slot keeps EditTicket free of
  // the TakeTicket feature.
  const canTake = !CLOSED.includes(data.status) && data.assignees.length === 0

  return (
    <Row gutter={[16, 16]}>
      <Col xs={24} lg={17}>
        <Space orientation="vertical" size={16} style={{ width: '100%' }}>
          <Card>
            <TitleAndBody
              ticket={data}
              actions={<CopyBranchButton branchName={data.branch_name} />}
              meta={meta}
            />
          </Card>
          {/* Second card on every breakpoint: the code status shows before comments (U2). */}
          <DevelopmentPanel
            ticketRef={data.key || formatTicketKey(data.id)}
            ticketKey={data.key || formatTicketKey(data.id)}
            branchName={data.branch_name}
          />
          <AttachmentsPanel attachments={attachments} onChanged={refetchAttachments} />
          <Card>
            <Title level={5} style={{ marginTop: 0 }}>{t('ticket.comments')}</Title>
            <CommentsFeed ticketId={ticketId} />
            <div style={{ marginTop: 16 }}>
              <CommentForm ticketId={ticketId} />
            </div>
          </Card>
        </Space>
      </Col>
      <Col xs={24} lg={7}>
        <Space orientation="vertical" size={16} style={{ width: '100%' }}>
          <TicketSidebar
            ticket={data}
            cycleSlot={<TicketCycleRow ticket={data} />}
            takeSlot={
              canTake ? (
                <TakeButton
                  ticket={{ id: data.id, key: data.key, title: data.title }}
                  block
                  ariaLabel={t('ticket.takeKeyAria', { key: data.key })}
                />
              ) : undefined
            }
          />
          {/* Phase 9 (D-10, UI-SPEC P4): what this ticket needs and blocks, directly under the
              sidebar and before the ТЗ card. A separate feature, so EditTicket stays free of it. */}
          <EditTicketDependencies ticket={data} />
          {/* A separate feature under the sidebar, before Docs (D-14, U18): EditTicket stays free
              of it. Always shown, even with no links, since it is where links are made. */}
          <EditTicketTz ticket={data} />
          <TicketDocLinks links={data.doc_links ?? []} />
          <Card size="small" title={t('ticket.activity')}>
            <ActivityTimeline events={events} />
          </Card>
        </Space>
      </Col>
    </Row>
  )
}
