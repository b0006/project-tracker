import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { Alert, Button, Flex, Grid, Skeleton, Tag, theme, Tooltip, Typography } from 'antd'
import { ExportOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  useGetPhaseGraphQuery,
  type PhaseGraphOutside,
  type PhaseGraphTicket,
} from '@/entities/Phase'
import {
  NeedStateIcon,
  ReadinessTag,
  TicketKey,
  WontFixTag,
  type TicketStatus,
} from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import './PhaseDependencyGraph.css'

const { Text, Title } = Typography

/** `1 ticket` / `3 tickets` on the level headings. */
const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

// How long a card stays outlined after a Needs chip jumped to it (UI-SPEC Color "Graph target").
const HIGHLIGHT_MS = 2000
// A level column from md up (UI-SPEC Spacing "Fixed widths").
const COLUMN_WIDTH = 240

const LIST: CSSProperties = { listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }

// Two lines at most; a long or Russian title wraps anywhere inside the clamp (UI-SPEC Contract 9).
const TITLE_CLAMP: CSSProperties = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  overflowWrap: 'anywhere',
}

// One line with an ellipsis; it is the row's flexible part, so the keys and tags never shrink.
const TITLE_ONE_LINE: CSSProperties = {
  flex: '1 1 120px',
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

// A key never breaks mid-token; its neighbours wrap instead (G-02-13).
const NOWRAP: CSSProperties = { whiteSpace: 'nowrap' }

/** `UL-12` → 12; the order inside a level (UI-SPEC Contract 6: by key number). */
const keyNumber = (key: string) => Number(/(\d+)$/.exec(key)?.[1] ?? Number.MAX_SAFE_INTEGER)

const StatusTag = ({ status }: { status: string }) => (
  <Tag color={STATUS_COLOR[status as TicketStatus] ?? 'default'} style={{ marginInlineEnd: 0 }}>
    {status}
  </Tag>
)

/** `smooth` unless the user asked for reduced motion. */
const scrollBehavior = (): ScrollBehavior =>
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ? 'auto'
    : 'smooth'

interface CardProps {
  ticket: PhaseGraphTicket
  inPhase: ReadonlySet<string>
  highlighted: boolean
  onJump: (key: string) => void
}

const GraphCard = ({ ticket, inPhase, highlighted, onJump }: CardProps) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  // A key the server put in `needs` but that is not on the graph is drawn as outside: a link
  // always works, a jump to a missing card would not.
  const needs = (ticket.needs ?? []).filter((key) => inPhase.has(key))
  const outside = [
    ...(ticket.needs ?? []).filter((key) => !inPhase.has(key)),
    ...(ticket.needs_outside ?? []),
  ]
  return (
    <li
      role="listitem"
      id={`graph-${ticket.key}`}
      tabIndex={-1}
      style={{
        background: token.colorBgContainer,
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: token.borderRadiusLG,
        padding: `${token.paddingXS}px ${token.paddingSM}px`,
        minWidth: 0,
        outline: highlighted ? `2px solid ${token.colorPrimary}` : undefined,
        outlineOffset: highlighted ? 2 : undefined,
      }}
    >
      <Flex vertical gap={4}>
        <Flex wrap gap={8} align="center">
          <TicketKey id={ticket.id} ticketKey={ticket.key} />
          <StatusTag status={ticket.status} />
        </Flex>
        <Link to={getRouteTicket(ticket.key)} title={ticket.title} style={TITLE_CLAMP}>
          {ticket.title}
        </Link>
        <ReadinessTag status={ticket.status} readiness={ticket.readiness} />
        {needs.length + outside.length > 0 && (
          <Flex wrap gap={8} align="center" style={{ fontSize: token.fontSizeSM }}>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {t('ticketDeps.needs')}
            </Text>
            {needs.map((key) => (
              <Tooltip key={key} title={t('phase.showInGraph')}>
                <Button
                  type="link"
                  size="small"
                  className="phase-graph-chip"
                  aria-label={t('phase.jumpAria', { key })}
                  onClick={() => onJump(key)}
                  style={{
                    color: token.colorText,
                    fontSize: token.fontSizeSM,
                    padding: 0,
                    height: 'auto',
                    ...NOWRAP,
                  }}
                >
                  {key}
                </Button>
              </Tooltip>
            ))}
            {outside.map((key) => (
              <Tooltip key={key} title={t('phase.outsideTitle')}>
                <Link
                  to={getRouteTicket(key)}
                  aria-label={t('phase.outsideLinkAria', { key })}
                  style={NOWRAP}
                >
                  {key} <ExportOutlined aria-hidden />
                </Link>
              </Tooltip>
            ))}
          </Flex>
        )}
      </Flex>
    </li>
  )
}

interface LevelProps {
  n: number
  tickets: PhaseGraphTicket[]
  inPhase: ReadonlySet<string>
  highlighted: string | null
  onJump: (key: string) => void
}

const LevelList = ({ n, tickets, inPhase, highlighted, onJump }: LevelProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  return (
    <Flex vertical gap={8}>
      <Flex gap={8} align="baseline" wrap>
        <Text strong>{t('phase.levelWord', { n })}</Text>
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {counted(tickets.length, language, TICKET_FORMS)}
        </Text>
      </Flex>
      <ul role="list" aria-label={t('phase.levelWord', { n })} style={LIST}>
        {tickets.map((t) => (
          <GraphCard
            key={t.key}
            ticket={t}
            inPhase={inPhase}
            highlighted={highlighted === t.key}
            onJump={onJump}
          />
        ))}
      </ul>
    </Flex>
  )
}

/** A relation line: `for UL-150, UL-151` or `needs UL-150`. */
const Relation = ({ text }: { text: string }) => {
  const { token } = theme.useToken()
  return (
    <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
      {text}
    </Text>
  )
}

const OutsideRow = ({ row, children }: { row: PhaseGraphOutside; children: ReactNode }) => (
  <li>
    <Flex wrap gap={8} align="center">
      {children}
      <Link to={getRouteTicket(row.key)} title={row.title} style={TITLE_ONE_LINE}>
        {row.title}
      </Link>
    </Flex>
  </li>
)

/**
 * Outside this phase (UI-SPEC P18): outside tickets an in-phase ticket needs, and outside tickets
 * that need an in-phase ticket. A sub-group with no rows is left out; the caller leaves the whole
 * section out when nothing outside is named.
 */
const OutsideSection = ({ outside }: { outside: PhaseGraphOutside[] }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const byKey = (a: PhaseGraphOutside, b: PhaseGraphOutside) => keyNumber(a.key) - keyNumber(b.key)
  const neededBy = outside.filter((o) => (o.needed_by ?? []).length > 0).sort(byKey)
  const waiting = outside.filter((o) => (o.needs ?? []).length > 0).sort(byKey)
  const label = (text: string) => (
    <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
      {text}
    </Text>
  )
  const neededLabel = t('phase.outsideNeededBy')
  const waitingLabel = t('phase.outsideWaiting')
  return (
    <Flex vertical gap={16}>
      <Title level={4} style={{ fontSize: token.fontSizeLG, margin: 0 }}>
        {t('phase.outsideTitle')}
      </Title>
      {neededBy.length > 0 && (
        <Flex vertical gap={8}>
          {label(neededLabel)}
          <ul aria-label={neededLabel} style={LIST}>
            {neededBy.map((row) => (
              <OutsideRow key={row.key} row={row}>
                <NeedStateIcon status={row.status} />
                <TicketKey id={row.id} ticketKey={row.key} />
                {row.status === 'WONTFIX' ? <WontFixTag /> : <StatusTag status={row.status} />}
                <Relation text={t('phase.relFor', { list: (row.needed_by ?? []).join(', ') })} />
              </OutsideRow>
            ))}
          </ul>
        </Flex>
      )}
      {waiting.length > 0 && (
        <Flex vertical gap={8}>
          {label(waitingLabel)}
          <ul aria-label={waitingLabel} style={LIST}>
            {waiting.map((row) => (
              <OutsideRow key={row.key} row={row}>
                <TicketKey id={row.id} ticketKey={row.key} />
                <StatusTag status={row.status} />
                <Relation text={t('phase.relNeeds', { list: (row.needs ?? []).join(', ') })} />
              </OutsideRow>
            ))}
          </ul>
        </Flex>
      )}
    </Flex>
  )
}

/** The jump target, its 2 s highlight, and the timer that a new jump resets and unmount clears. */
const useJump = () => {
  const [highlighted, setHighlighted] = useState<string | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(
    () => () => {
      if (timer.current !== null) clearTimeout(timer.current)
    },
    [],
  )
  const jump = (key: string) => {
    // The id is built from a server key, never from HTML (T-09-31).
    const target = document.getElementById(`graph-${key}`)
    if (!target) return
    target.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: scrollBehavior() })
    // preventScroll: the scroll above (smooth or not) is the one that moves the view.
    target.focus({ preventScroll: true })
    setHighlighted(key)
    if (timer.current !== null) clearTimeout(timer.current)
    timer.current = setTimeout(() => {
      timer.current = null
      setHighlighted(null)
    }, HIGHLIGHT_MS)
  }
  return { highlighted, jump }
}

interface Props {
  /** The phase number, already checked by the page. */
  num: string
}

/**
 * The phase's tickets in levels by dependency depth (Phase 9 D-03, UI-SPEC Contract 6, P17, P18):
 * level 0 needs nothing in the phase, every other ticket sits one level after the last ticket it
 * needs here. No graph library and no edges: the levels carry the structure, and each card's
 * Needs chips jump to the card they name. From md the levels are 240 px columns in a region that
 * scrolls sideways on its own; below md they stack and nothing scrolls sideways. Titles and keys
 * are React text, never HTML.
 */
export const PhaseDependencyGraph = ({ num }: Props) => {
  // The phase query's refetch flags: ticket statuses and links change over MCP all day (D-18).
  const { currentData, isError, isFetching, refetch } = useGetPhaseGraphQuery(
    { num },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const { token } = theme.useToken()
  const wide = !!Grid.useBreakpoint().md
  const { t } = useLanguageContext()
  const { highlighted, jump } = useJump()
  // A failure with nothing to show: the Alert, inside the graph only, so the page and the Table
  // view are untouched (UI-SPEC "Graph load failed"). A refetch in flight after Reload graph
  // shows the skeleton again.
  if (!currentData && isError && !isFetching) {
    return (
      <Alert
        type="error"
        showIcon
        title={t('phase.graphLoadFailed')}
        description={t('roadmap.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('phase.reloadGraph')}</Button>}
      />
    )
  }
  if (!currentData) return <Skeleton active paragraph={{ rows: 4 }} />

  const tickets = currentData.tickets ?? []
  const outside = currentData.outside ?? []
  const byKey = new Map(tickets.map((t) => [t.key, t]))
  const inPhase: ReadonlySet<string> = new Set(byKey.keys())
  const levels = (currentData.levels ?? []).map((keys) =>
    (keys ?? [])
      .map((key) => byKey.get(key))
      .filter((t): t is PhaseGraphTicket => t !== undefined)
      .sort((a, b) => keyNumber(a.key) - keyNumber(b.key)),
  )
  const noLinks = levels.length <= 1 && outside.length === 0

  const levelLists = levels.map((list, n) => (
    <LevelList
      key={n}
      n={n}
      tickets={list}
      inPhase={inPhase}
      highlighted={highlighted}
      onJump={jump}
    />
  ))

  return (
    <Flex vertical gap={24}>
      <Flex vertical gap={16}>
        {noLinks ? (
          <Text type="secondary">{t('phase.graphNoLinks')}</Text>
        ) : (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('phase.graphIntro')}
          </Text>
        )}
        {wide ? (
          <div
            role="region"
            aria-label={t('phase.graphAria', { num })}
            tabIndex={0}
            style={{ overflowX: 'auto', paddingBottom: 4 }}
          >
            <Flex gap={16} align="flex-start">
              {levels.map((_, n) => (
                <div
                  key={n}
                  style={{
                    flex: `0 0 ${COLUMN_WIDTH}px`,
                    width: COLUMN_WIDTH,
                    background: token.colorFillQuaternary,
                    padding: token.paddingXS,
                    borderRadius: token.borderRadiusLG,
                  }}
                >
                  {levelLists[n]}
                </div>
              ))}
            </Flex>
          </div>
        ) : (
          <Flex vertical gap={24}>
            {levelLists}
          </Flex>
        )}
      </Flex>
      {outside.length > 0 && <OutsideSection outside={outside} />}
    </Flex>
  )
}
