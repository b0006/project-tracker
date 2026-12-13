import { App, Card, Dropdown, Select, Space, Tag, Tooltip, Typography, theme } from 'antd'
import type { GlobalToken } from 'antd'
import { WarningOutlined } from '@ant-design/icons'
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
import { useCycleLabels, weekJoinNote } from '@/entities/Cycle'
import { PrBadge } from '@/entities/GitHub'
import { useMeQuery } from '@/entities/User'
import { toastWithWipWarnings, useGetWipQuery, wipWarningLines, type Wip } from '@/entities/Wip'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { counted, translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { PRIORITY_COLOR, STATUS_COLOR, TYPE_COLOR } from '@/shared/lib/tickets/display'
import { useThemeContext } from '@/shared/lib/theme'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

// `4 tickets` in English, `4 тикета` in `ru` (the In progress counter's accessible name).
const TICKET_FORMS = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

// The "current" view set is what we display on the Board. Finished tickets go to Archive.
const COLUMNS: TicketStatus[] = ['TODO', 'IN_PROGRESS', 'IN_REVIEW', 'BLOCKED']
// A column never squeezes below this; on a phone the columns scroll sideways in their own box.
const KANBAN_COLUMN_MIN_WIDTH = 220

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
  /** A roster name by user id; undefined for someone not on the roster. */
  nameOf: (id: number) => string | undefined
}

interface CounterState {
  text: string
  color: string
  warn: boolean
  /** Tooltip lines; the accessible name is the same sentences after the column label. */
  lines: string[]
  label: string
}

// The In review state (D-03, D-05): the team-wide queue against its limit, never the filtered
// card count. Full (exactly at the limit) and over read differently: warning text, then red plus
// an icon. A board that shows fewer cards than the queue says why.
function reviewState(
  review: Wip['review'],
  visible: number,
  token: GlobalToken,
  language: Language,
): CounterState {
  const { count, limit } = review
  let line = translate(language, 'board.reviewLine', { count, limit })
  let color = token.colorTextSecondary
  let state = ''
  if (review.over) {
    line = translate(language, 'board.reviewOver', { count, limit })
    color = token.colorError
    state = translate(language, 'board.reviewStateOver')
  } else if (review.full) {
    line = translate(language, 'board.reviewFull', { count, limit })
    color = token.colorWarningText
    state = translate(language, 'board.reviewStateFull')
  }
  const extra =
    visible < count ? [translate(language, 'board.teamWide', { visible })] : []
  return {
    text: `${count} / ${limit}`,
    color,
    warn: review.over,
    lines: [line, ...extra],
    label: [
      translate(language, 'board.reviewAria', { count, limit, state }),
      ...extra,
    ].join(' '),
  }
}

// The In progress state (D-05, U4): the visible card count, plus a warning naming only the
// people over their limit, in the server's roster order. Nobody under the limit is named.
function progressState(
  people: Wip['people'],
  visible: number,
  nameOf: ColumnCounterProps['nameOf'],
  token: GlobalToken,
  language: Language,
): CounterState | null {
  const over = people.filter((p) => p.over)
  if (over.length === 0) return null
  const teammate = translate(language, 'wip.teammateFallback')
  const names = over.map((p) => `${nameOf(p.user_id) ?? teammate} ${p.count}/${p.limit}`)
  const line = translate(language, 'board.overWip', { names: names.join(', ') })
  const visibleWord = counted(visible, language, TICKET_FORMS)
  return {
    text: String(visible),
    color: token.colorError,
    warn: true,
    lines: [line],
    label: translate(language, 'board.inProgressAria', { visible: visibleWord, line }),
  }
}

// The counter next to a column's status tag (D-05, UI-SPEC §2). TODO and BLOCKED, and every
// header while /wip is missing, show the plain visible count. Only a counter with a tooltip is
// focusable; the tooltip opens on hover, focus and tap, and its meaning is in the aria-label
// (role="img", the StuckTag pattern, so screen readers read the label). Icons are aria-hidden;
// names render as React text only.
function ColumnCounter({ status, visible, wip, nameOf }: ColumnCounterProps) {
  const { token } = theme.useToken()
  const { language } = useLanguageContext()
  const state =
    wip && status === 'IN_REVIEW'
      ? reviewState(wip.review, visible, token, language)
      : wip && status === 'IN_PROGRESS'
        ? progressState(wip.people, visible, nameOf, token, language)
        : null
  if (!state) return <Text type="secondary">{visible}</Text>
  return (
    <Tooltip
      title={state.lines.map((l) => <div key={l}>{l}</div>)}
      trigger={['hover', 'focus', 'click']}
    >
      <span role="img" tabIndex={0} aria-label={state.label}>
        <Space size={4}>
          <Text style={{ color: state.color }}>{state.text}</Text>
          {state.warn && <WarningOutlined aria-hidden="true" style={{ color: token.colorError }} />}
        </Space>
      </span>
    </Tooltip>
  )
}

interface ColumnProps {
  status: TicketStatus
  items: Ticket[]
  wip: Wip | undefined
  nameOf: ColumnCounterProps['nameOf']
  columnHeaderBg: string
  children: React.ReactNode
}

function Column({ status, items, wip, nameOf, columnHeaderBg, children }: ColumnProps) {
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
          <ColumnCounter status={status} visible={items.length} wip={wip} nameOf={nameOf} />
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
  const { t, language } = useLanguageContext()
  const [patchTicket] = usePatchTicketMutation()
  const { isDarkMode } = useThemeContext()
  const { data: me } = useMeQuery()
  const { nameOf, colorOf, byId } = useUsersById()
  const rosterName = (id: number) => byId.get(id)?.name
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
      const added = weekJoinNote(status, before, res, currentCycle?.key, language)
      const warnings = wipWarningLines(res.wip_warnings ?? [], me?.id, rosterName, language)
      // Over a WIP limit: one toast whose line 1 is the spec's "UL-41 → IN_PROGRESS. Saved." with
      // the week suffix, then the warnings (D-06, D-07, U6). Without warnings the board's existing
      // success line stays as it was. The move is saved; nothing here reverts or disables it.
      const line =
        warnings.length > 0
          ? [`${moved}. ${t('board.saved')}`, added].filter(Boolean).join(' ')
          : added
            ? `${moved}. ${added}`
            : moved
      toastWithWipWarnings(message, line, warnings)
    } catch (e) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  const changePriority = async (id: number, priority: TicketPriority) => {
    try {
      const res = await patchTicket({ id, patch: { priority } }).unwrap()
      message.success(`${res.key || formatTicketKey(id)} → ${priority}`)
    } catch (e) {
      message.error(errorMessage(getErrorCode(e), language))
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
      {/* The columns scroll sideways in their own box, so a phone-width page never does. */}
      <div role="region" aria-label={t('board.columns')} style={{ overflowX: 'auto', maxWidth: '100%' }}>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: `repeat(${COLUMNS.length}, minmax(${KANBAN_COLUMN_MIN_WIDTH}px, 1fr))`,
            gap: 12,
          }}
        >
          {columns.map(({ status, items }) => (
            <Column
              key={status}
              status={status}
              items={items}
              wip={status === 'IN_REVIEW' || status === 'IN_PROGRESS' ? wip : undefined}
              nameOf={rosterName}
              columnHeaderBg={columnHeaderBg}
            >
              {items.map((ticket) => {
                const isMine = me ? ticket.assignees.includes(me.id) : false
                return (
                  <TicketCard
                    key={ticket.id}
                    ticket={ticket}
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
      </div>
    </DndContext>
  )
}
