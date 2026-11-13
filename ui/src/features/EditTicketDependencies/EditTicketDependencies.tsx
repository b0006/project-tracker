import { useMemo, useRef, useState, type CSSProperties } from 'react'
import { App, Button, Card, Flex, Grid, Space, Tag, Typography, theme } from 'antd'
import { ApartmentOutlined, PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import {
  NeedStateIcon,
  TicketKey,
  WontFixTag,
  useAddDependencyMutation,
  type DependencyRef,
  type SearchHit,
  type Ticket,
  type TicketStatus,
} from '@/entities/Ticket'
import { selectCanAssignOthers } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { DependencyPicker } from './DependencyPicker'

const { Text } = Typography

// A title in a row: two lines at most, the full title on hover (UI-SPEC long-text).
const CLAMP: CSSProperties = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  overflowWrap: 'anywhere',
}

const LIST: CSSProperties = { listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }

/** Open first, then closed; inside each by key number (UI-SPEC "Needs order"). */
const ordered = (rows: readonly DependencyRef[]) =>
  [...rows].sort((a, b) => Number(a.closed) - Number(b.closed) || a.id - b.id)

const StatusTag = ({ status }: { status: string }) =>
  status === 'WONTFIX' ? (
    <WontFixTag />
  ) : (
    <Tag color={STATUS_COLOR[status as TicketStatus] ?? 'default'} style={{ marginInlineEnd: 0 }}>
      {status}
    </Tag>
  )

interface RowProps {
  row: DependencyRef
  /** Needs rows draw ✓ / ✗ first. */
  withState: boolean
}

const DependencyRow = ({ row, withState }: RowProps) => (
  <li>
    <Flex vertical gap={4}>
      <Flex wrap gap={4} align="center" style={{ minWidth: 0 }}>
        {withState && <NeedStateIcon status={row.status} />}
        <TicketKey id={row.id} ticketKey={row.key} />
        <StatusTag status={row.status} />
      </Flex>
      <Link to={getRouteTicket(row.key)} title={row.title} style={CLAMP}>
        {row.title}
      </Link>
    </Flex>
  </li>
)

interface Props {
  ticket: Ticket
}

/**
 * The ticket page Dependencies card (Phase 9 D-02, D-07, D-10, D-12; UI-SPEC Contract 3): what
 * the ticket needs and whether those are closed. The rows come from the ticket's own
 * `dependencies` block, so they render with the ticket. A lead or a sub-lead links one ticket per
 * pick with a single-link PUT (never a whole-list PATCH, D-19).
 */
export const EditTicketDependencies = ({ ticket }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const canEdit = useSelector(selectCanAssignOthers)
  const [addDependency] = useAddDependencyMutation()
  const [picking, setPicking] = useState(false)
  const [busy, setBusy] = useState(false)

  const needs = useMemo(() => ordered(ticket.dependencies?.needs ?? []), [ticket.dependencies])
  const excluded = useMemo(() => [ticket.key, ...needs.map((r) => r.key)], [ticket.key, needs])

  const self = { id: ticket.id, key: ticket.key }
  const inFlight = useRef(false)
  const addNeed = async (hit: SearchHit) => {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    try {
      await addDependency({ ticket: self, dependsOn: { id: hit.ticket_id, key: hit.ticket_key } }).unwrap()
    } catch (e) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  const small = { fontSize: token.fontSizeSM }
  const size = screens.md ? 'small' : 'middle'
  return (
    <Card
      size="small"
      title={
        <Space size={8}>
          <ApartmentOutlined aria-hidden />
          Dependencies
        </Space>
      }
    >
      <Flex vertical gap={8}>
        <Text type="secondary" style={small}>
          Needs
          {needs.length > 0 && ` ${needs.length}`}
        </Text>
        {needs.length > 0 ? (
          <ul aria-label="Needs" style={LIST}>
            {needs.map((row) => (
              <DependencyRow key={row.key} row={row} withState />
            ))}
          </ul>
        ) : (
          <Text type="secondary">Needs nothing. This ticket can start any time.</Text>
        )}
        {canEdit &&
          (picking ? (
            <DependencyPicker
              ariaLabel={`Find a ticket ${ticket.key} needs`}
              excluded={excluded}
              busy={busy}
              onPick={(hit) => void addNeed(hit)}
              onClose={() => setPicking(false)}
            />
          ) : (
            <div>
              <Button
                type="dashed"
                size={size}
                icon={<PlusOutlined aria-hidden />}
                aria-label={`Needs: add a ticket ${ticket.key} needs`}
                onClick={() => setPicking(true)}
              >
                Needs
              </Button>
            </div>
          ))}
      </Flex>
    </Card>
  )
}
