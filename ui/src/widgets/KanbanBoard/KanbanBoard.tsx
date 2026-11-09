import { App, Card, Dropdown, Select, Space, Tag, Tooltip, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import {
  DndContext,
  useDraggable,
  useDroppable,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core'
import { CSS } from '@dnd-kit/utilities'
import {
  PRIORITIES,
  STATUSES,
  TicketBadges,
  TicketKey,
  formatTicketKey,
  usePatchTicketMutation,
  type Ticket,
  type TicketPriority,
  type TicketStatus,
} from '@/entities/Ticket'
import { useCycleLabels } from '@/entities/Cycle'
import { PrBadge } from '@/entities/GitHub'
import { useMeQuery } from '@/entities/User'
import { useGetWipQuery, type Wip } from '@/entities/Wip'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import { PRIORITY_COLOR, STATUS_COLOR, TYPE_COLOR } from '@/shared/lib/tickets/display'
import { useThemeContext } from '@/shared/lib/theme'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

// The "current" view set is what we display on the Board. Finished tickets go to Archive.
const COLUMNS: TicketStatus[] = ['TODO', 'IN_PROGRESS', 'IN_REVIEW', 'BLOCKED']

// URGENT → HIGH → MEDIUM → LOW within each column.
const PRIORITY_RANK: Record<TicketPriority, number> = {
  URGENT: 0,
  HIGH: 1,
  MEDIUM: 2,
  LOW: 3,
}

interface Props {
  tickets: Ticket[]
}

interface TicketCardProps {
  ticket: Ticket
  isMine: boolean
  mineBg: string
  mineBorder: string
  nameOf: (id: number) => string
  colorOf: (id: number) => string | undefined
  onPriorityChange: (id: number, priority: TicketPriority) => void
  onStatusChange: (id: number, status: TicketStatus) => void
}

function TicketCard({
  ticket: t,
  isMine,
  mineBg,
  mineBorder,
  nameOf,
  colorOf,
  onPriorityChange,
  onStatusChange,
}: TicketCardProps) {
  const { token } = theme.useToken()
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `ticket-${t.id}`,
    data: { ticketId: t.id, status: t.status },
  })

  const style: React.CSSProperties = {
    transform: CSS.Translate.toString(transform),
    cursor: isDragging ? 'grabbing' : 'grab',
    zIndex: isDragging ? 10 : undefined,
    boxShadow: isDragging ? '0 8px 24px rgba(0,0,0,0.18)' : undefined,
    touchAction: 'none',
    ...(isMine ? { background: mineBg, borderLeft: `3px solid ${mineBorder}` } : {}),
  }

  return (
    <div ref={setNodeRef} {...attributes} {...listeners}>
      <Card key={t.id} size="small" styles={{ body: { padding: token.paddingSM } }} style={style}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, justifyContent: 'space-between', marginBottom: 8 }}>
          <TicketKey id={t.id} ticketKey={t.key} />
          <Space size={4}>
            <Tag color={TYPE_COLOR[t.type]}>{t.type}</Tag>
            <Dropdown
              trigger={['click']}
              menu={{
                items: PRIORITIES.map((p) => ({
                  key: p,
                  label: <Tag color={PRIORITY_COLOR[p]} style={{ margin: 0 }}>{p}</Tag>,
                })),
                onClick: ({ key }) => onPriorityChange(t.id, key as TicketPriority),
                selectedKeys: [t.priority],
              }}
            >
              <Tag
                color={PRIORITY_COLOR[t.priority]}
                style={{ cursor: 'pointer', margin: 0 }}
                onPointerDown={(e) => e.stopPropagation()}
              >
                {t.priority}
              </Tag>
            </Dropdown>
          </Space>
        </div>
        <Link to={getRouteTicket(t.key || t.id)} onPointerDown={(e) => e.stopPropagation()}>
          <strong>{t.title}</strong>
        </Link>
        {/* The badge row renders only when a badge applies (mid-cycle, carried or a PR, D-25), so
            plain cards keep their height. The PR badge has no pointer handlers: a drag from it
            still moves the card. */}
        {(t.added_mid_cycle || t.carry_count > 0 || t.pr) && (
          <div style={{ marginTop: 4 }}>
            <Space size={4} wrap>
              <TicketBadges ticket={t} />
              <PrBadge pr={t.pr} />
            </Space>
          </div>
        )}
        <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 8 }}>
          <span
            style={{ flex: 1 }}
            onPointerDown={(e) => e.stopPropagation()}
          >
            <Select
              size="small"
              value={t.status}
              style={{ width: '100%' }}
              options={STATUSES.map((s) => ({ label: s, value: s }))}
              onChange={(v) => onStatusChange(t.id, v as TicketStatus)}
            />
          </span>
          {t.assignees.length > 0 && (
            <Space size={-6}>
              {t.assignees.map((uid) => (
                <Tooltip key={uid} title={nameOf(uid)}>
                  <span><UserAvatar name={nameOf(uid)} color={colorOf(uid)} size="small" /></span>
                </Tooltip>
              ))}
            </Space>
          )}
        </div>
      </Card>
    </div>
  )
}

interface ColumnCounterProps {
  status: TicketStatus
  /** Cards this board shows in the column (after the page's filters). */
  visible: number
  /** The `GET /wip` snapshot; undefined while it loads or when it failed (plain counts then). */
  wip: Wip | undefined
}

// The counter next to a column's status tag (D-05, UI-SPEC §2). In review reads the server's
// team-wide queue against its limit; every other header (and every header while /wip is missing)
// shows the plain visible count. Only a counter with a tooltip is focusable; its aria-label carries
// the tooltip's meaning, since role="img" makes screen readers read the label (the StuckTag pattern).
function ColumnCounter({ status, visible, wip }: ColumnCounterProps) {
  if (status === 'IN_REVIEW' && wip) {
    const { count, limit } = wip.review
    return (
      <Tooltip title={`Review queue: ${count} of ${limit}.`} trigger={['hover', 'focus', 'click']}>
        <span role="img" tabIndex={0} aria-label={`In review: ${count} of ${limit}.`}>
          <Text type="secondary">{`${count} / ${limit}`}</Text>
        </span>
      </Tooltip>
    )
  }
  return <Text type="secondary">{visible}</Text>
}

interface ColumnProps {
  status: TicketStatus
  items: Ticket[]
  wip: Wip | undefined
  columnHeaderBg: string
  children: React.ReactNode
}

function Column({ status, items, wip, columnHeaderBg, children }: ColumnProps) {
  const { token } = theme.useToken()
  const { setNodeRef, isOver } = useDroppable({
    id: `column-${status}`,
    data: { status },
  })

  const dropStyle: React.CSSProperties = {
    display: 'grid',
    gap: 8,
    minHeight: 40,
    padding: 4,
    borderRadius: 6,
    background: isOver ? 'rgba(82, 196, 26, 0.08)' : 'transparent',
    transition: 'background 0.15s ease',
  }

  return (
    <div>
      <div style={{ padding: '8px 12px', background: columnHeaderBg, borderRadius: 6, marginBottom: 8 }}>
        <Space wrap size={4}>
          <Tag color={STATUS_COLOR[status]}>{status}</Tag>
          <ColumnCounter status={status} visible={items.length} wip={wip} />
        </Space>
      </div>
      <div ref={setNodeRef} style={dropStyle}>
        {children}
        {items.length === 0 && (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM, padding: 8 }}>—</Text>
        )}
      </div>
    </div>
  )
}

export const KanbanBoard = ({ tickets }: Props) => {
  const { message } = App.useApp()
  const [patchTicket] = usePatchTicketMutation()
  const { isDarkMode } = useThemeContext()
  const { data: me } = useMeQuery()
  const { nameOf, colorOf } = useUsersById()
  const { current: currentCycle } = useCycleLabels()
  // The WIP snapshot drives the In progress / In review counters. Loading or failed reads as
  // undefined, so the headers fall back to the plain counts and the board shows no error.
  const { data: wipData, isError: wipFailed } = useGetWipQuery(undefined, { refetchOnFocus: true })
  const wip = wipFailed ? undefined : wipData
  const columnHeaderBg = isDarkMode ? '#1f1f1f' : '#fafafa'

  // Distance activation keeps clicks (on the title link, priority dropdown,
  // status select) working — only a real drag gesture (≥5px) starts DnD.
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
  )

  // Tinted background + left accent border to make "my tickets" pop out at a glance.
  const mineBg = isDarkMode ? '#2b2611' : '#fffbe6'
  const mineBorder = isDarkMode ? '#d89614' : '#faad14'

  const columns = COLUMNS.map((status) => ({
    status,
    items: tickets
      .filter((t) => t.status === status)
      .slice()
      .sort((a, b) => PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]),
  }))

  const changeStatus = async (id: number, status: TicketStatus) => {
    const before = tickets.find((t) => t.id === id)?.cycle_key ?? null
    try {
      const res = await patchTicket({ id, patch: { status } }).unwrap()
      const moved = `${res.key || formatTicketKey(id)} → ${status}`
      // A move into IN_PROGRESS adds the ticket to the active week (D-22). Say so only when the
      // server's cycle_key actually changed to this week, and claim mid-cycle work only when the
      // server says added_mid_cycle (an early-activated next week joins as planned work).
      const thisWeek = currentCycle?.key
      const joined =
        status === 'IN_PROGRESS' &&
        !!res.cycle_key &&
        res.cycle_key !== before &&
        (!thisWeek || res.cycle_key === thisWeek)
      if (!joined) message.success(moved)
      else if (res.added_mid_cycle) message.success(`${moved}. Added to this week as mid-cycle work.`)
      else message.success(`${moved}. Added to this week.`)
    } catch (e) {
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  const changePriority = async (id: number, priority: TicketPriority) => {
    try {
      const res = await patchTicket({ id, patch: { priority } }).unwrap()
      message.success(`${res.key || formatTicketKey(id)} → ${priority}`)
    } catch (e) {
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event
    if (!over) return
    const sourceStatus = active.data.current?.status as TicketStatus | undefined
    const targetStatus = over.data.current?.status as TicketStatus | undefined
    const ticketId = active.data.current?.ticketId as number | undefined
    if (!sourceStatus || !targetStatus || !ticketId) return
    if (sourceStatus === targetStatus) return
    changeStatus(ticketId, targetStatus)
  }

  return (
    <DndContext sensors={sensors} onDragEnd={handleDragEnd}>
      <div style={{ display: 'grid', gridTemplateColumns: `repeat(${COLUMNS.length}, 1fr)`, gap: 12 }}>
        {columns.map(({ status, items }) => (
          <Column
            key={status}
            status={status}
            items={items}
            wip={status === 'IN_REVIEW' || status === 'IN_PROGRESS' ? wip : undefined}
            columnHeaderBg={columnHeaderBg}
          >
            {items.map((t) => {
              const isMine = me ? t.assignees.includes(me.id) : false
              return (
                <TicketCard
                  key={t.id}
                  ticket={t}
                  isMine={isMine}
                  mineBg={mineBg}
                  mineBorder={mineBorder}
                  nameOf={nameOf}
                  colorOf={colorOf}
                  onPriorityChange={changePriority}
                  onStatusChange={changeStatus}
                />
              )
            })}
          </Column>
        ))}
      </div>
    </DndContext>
  )
}
