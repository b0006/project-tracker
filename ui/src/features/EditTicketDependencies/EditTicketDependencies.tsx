import { useEffect, useId, useMemo, useRef, useState, type CSSProperties, type Key, type ReactNode } from 'react'
import { Alert, App, Button, Card, Flex, Grid, Segmented, Space, Spin, Tag, Typography, theme } from 'antd'
import { ApartmentOutlined, CloseOutlined, PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import {
  DependencyTree,
  MAX_NEEDS,
  NEEDS_CAP_LINE,
  NeedStateIcon,
  ReadinessTag,
  TicketKey,
  WontFixTag,
  dependencyErrorParts,
  treeKeys,
  useAddDependencyMutation,
  useGetDependencyTreeQuery,
  useRemoveDependencyMutation,
  type DependencyLinkArgs,
  type DependencyRef,
  type DependencyTreeAnswer,
  type SearchHit,
  type Ticket,
  type TicketReadiness,
  type TicketStatus,
} from '@/entities/Ticket'
import { selectCanAssignOthers, useLazyMeQuery } from '@/entities/User'
import { getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import { STATUS_COLOR } from '@/shared/lib/tickets/display'
import { DependencyPicker } from './DependencyPicker'

const { Text } = Typography

type Group = 'needs' | 'blocks'

// A title in a row: two lines at most, the full title on hover (UI-SPEC long-text).
const CLAMP: CSSProperties = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  overflowWrap: 'anywhere',
}

const LIST: CSSProperties = { listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }

/** Open first, then closed; inside each by key number (UI-SPEC "Needs order", "Blocks order"). */
const ordered = (rows: readonly DependencyRef[] | undefined) =>
  [...(rows ?? [])].sort((a, b) => Number(a.closed) - Number(b.closed) || a.id - b.id)

/** The row's status tag, or the won't fix tag in its place (UI-SPEC P6). */
const StatusTag = ({ status }: { status: string }) =>
  status === 'WONTFIX' ? (
    <WontFixTag />
  ) : (
    <Tag color={STATUS_COLOR[status as TicketStatus] ?? 'default'} style={{ marginInlineEnd: 0 }}>
      {status}
    </Tag>
  )

// Ids of the card's focusable controls, for the focus moves after a remove or an Esc.
const plusId = (group: Group) => `plus:${group}`
const removeId = (group: Group, key: string) => `remove:${group}:${key}`

interface RowProps {
  row: DependencyRef
  group: Group
  /** The × (editors only): its accessible name and title. */
  remove?: {
    label: string
    title: string
    loading: boolean
    disabled: boolean
    size: 'small' | 'middle'
    /** Its control id, for the focus move after a remove. */
    control: string
    onClick: () => void
  }
}

/**
 * One row (UI-SPEC "Needs row", "Blocks row"): ✓ / ✗ (Needs only), the key, the status tag and
 * the × at the right; then the title as a link, clamped to two lines.
 */
const DependencyRow = ({ row, group, remove }: RowProps) => (
  <li>
    <Flex vertical gap={4}>
      <Flex gap={8} align="flex-start" justify="space-between">
        <Flex wrap gap={4} align="center" style={{ minWidth: 0 }}>
          {group === 'needs' && <NeedStateIcon status={row.status} />}
          <TicketKey id={row.id} ticketKey={row.key} />
          <StatusTag status={row.status} />
        </Flex>
        {remove && (
          <Button
            data-dep-control={remove.control}
            type="text"
            size={remove.size}
            icon={<CloseOutlined aria-hidden />}
            aria-label={remove.label}
            title={remove.title}
            loading={remove.loading}
            disabled={remove.disabled}
            onClick={remove.onClick}
            style={{ flex: 'none' }}
          />
        )}
      </Flex>
      <Link to={getRouteTicket(row.key)} title={row.title} style={CLAMP}>
        {row.title}
      </Link>
    </Flex>
  </li>
)

interface TreeSectionProps {
  id: string
  ticket: { id: number; key: string }
  initialGroup: Group
}

/**
 * The tree section under the lists (D-03, UI-SPEC P13, Contract 3), mounted by Show tree: a
 * Needs | Blocks switch, Expand all / Collapse all and the tree itself, fetched only while the
 * section is open. Level 1 is expanded on each load and on a direction change.
 */
const TreeSection = ({ id, ticket, initialGroup }: TreeSectionProps) => {
  const { token } = theme.useToken()
  const [direction, setGroup] = useState<Group>(initialGroup)
  const { currentData, isError, refetch } = useGetDependencyTreeQuery({ ...ticket, direction })
  const keys = useMemo(() => (currentData ? treeKeys(currentData) : { level1: [], all: [] }), [currentData])

  // Controlled expansion, reset to level 1 whenever a new answer arrives (a load, a direction
  // change, a refetch after a link change), adjusted during render as DocsTree does.
  const [expanded, setExpanded] = useState<Key[]>([])
  const [seen, setSeen] = useState<DependencyTreeAnswer | undefined>(undefined)
  if (seen !== currentData) {
    setSeen(currentData)
    setExpanded(keys.level1)
  }
  const allExpanded = keys.all.length > 0 && keys.all.every((k) => expanded.includes(k))

  let body: ReactNode
  if (currentData) {
    body = (
      <DependencyTree tree={currentData} direction={direction} expandedKeys={expanded} onExpand={setExpanded} />
    )
  } else if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the tree."
        action={
          <Button type="link" size="small" onClick={() => void refetch()}>
            Try again
          </Button>
        }
      />
    )
  } else {
    body = (
      <Flex gap={8} align="center">
        <Spin size="small" />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Loading the tree…
        </Text>
      </Flex>
    )
  }

  return (
    <Flex id={id} vertical gap={8}>
      <Flex wrap gap={8} align="center" justify="space-between">
        <Segmented<Group>
          size="small"
          aria-label="Tree direction"
          options={[
            { label: 'Needs', value: 'needs' },
            { label: 'Blocks', value: 'blocks' },
          ]}
          value={direction}
          onChange={setGroup}
        />
        {keys.all.length > 0 && (
          <Button type="link" size="small" onClick={() => setExpanded(allExpanded ? [] : keys.all)}>
            {allExpanded ? 'Collapse all' : 'Expand all'}
          </Button>
        )}
      </Flex>
      {body}
    </Flex>
  )
}

interface Props {
  ticket: Ticket
}

/**
 * The ticket page Dependencies card (Phase 9 D-02, D-07, D-10, D-12, D-16; UI-SPEC Contract 3):
 * the ticket's readiness, what it needs (✓ closed / ✗ open) and what it blocks. The rows come
 * from the ticket's own `dependencies` block, so they render with the ticket and need no second
 * request. A lead or a sub-lead (`selectCanAssignOthers`) links one ticket per pick from either
 * side and unlinks with one click; each change is a single-link PUT or DELETE, never a whole-list
 * PATCH (D-19), and the answer's invalidations refetch the ticket. A plain member reads the same
 * card without controls (P8); the server is the guard either way.
 */
export const EditTicketDependencies = ({ ticket }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const canEdit = useSelector(selectCanAssignOthers)
  const [fetchMe] = useLazyMeQuery()
  const [addDependency] = useAddDependencyMutation()
  const [removeDependency] = useRemoveDependencyMutation()
  const [picking, setPicking] = useState<Group | null>(null)
  const [treeOpen, setTreeOpen] = useState(false)
  const treeId = useId()
  // The control whose request is running (`plus:needs`, `remove:blocks:UL-57`, …), null when idle.
  const [pending, setPending] = useState<string | null>(null)

  const deps = ticket.dependencies
  const needs = useMemo(() => ordered(deps?.needs), [deps])
  const blocks = useMemo(() => ordered(deps?.blocks), [deps])
  const excluded = useMemo(() => [...needs, ...blocks].map((r) => r.key), [needs, blocks])
  const titles = useMemo(() => Object.fromEntries(needs.map((r) => [r.key, r.title])), [needs])
  // Single answers carry `readiness`; an older cached copy is read from the lists the same way.
  const readiness: TicketReadiness = ticket.readiness ?? {
    ready: deps?.ready,
    blocked_by: deps?.blocked_by ?? needs.filter((r) => !r.closed).map((r) => r.key),
    blocks_count: blocks.filter((r) => !r.closed).length,
  }
  const atCap = needs.length >= MAX_NEEDS
  const busy = pending !== null

  // Where focus goes once the running request is done (or the picker folded back): a control
  // marked with `data-dep-control`, looked up in the card body after the render that enabled it.
  const body = useRef<HTMLDivElement>(null)
  const focusTarget = useRef<string | null>(null)
  useEffect(() => {
    const id = focusTarget.current
    if (id === null || pending !== null) return
    focusTarget.current = null
    body.current?.querySelector<HTMLElement>(`[data-dep-control="${id}"]`)?.focus()
  })

  // One guard for the whole card, set before the request starts: `pending` disables the other
  // controls only after React re-renders, and a second click or pick can land in that gap (the
  // ТЗ card's UAT 7). A double click therefore sends one request.
  const inFlight = useRef(false)
  const run = async (control: string, link: DependencyLinkArgs, add: boolean, after?: string) => {
    if (inFlight.current) return
    inFlight.current = true
    setPending(control)
    try {
      if (add) await addDependency(link).unwrap()
      else await removeDependency(link).unwrap()
      if (after !== undefined) focusTarget.current = after
    } catch (e) {
      // The mutation's invalidations run on a failure too, so the ticket and every tree refetch
      // and the card shows the server's state.
      const { line, detail } = dependencyErrorParts(e)
      message.error(
        <>
          {line}
          {detail !== undefined && ` ${detail}`}
        </>,
      )
      // The sub-lead flag may have been removed: load the current one, so the controls match
      // what the server allows (Phase 8 P12).
      if (getErrorCode(e) === 'forbidden') void fetchMe()
    } finally {
      inFlight.current = false
      setPending(null)
    }
  }

  const self = { id: ticket.id, key: ticket.key }
  const pick = (group: Group, hit: SearchHit) => {
    const other = { id: hit.ticket_id, key: hit.ticket_key }
    const link = group === 'needs' ? { ticket: self, dependsOn: other } : { ticket: other, dependsOn: self }
    void run(plusId(group), link, true)
  }
  const unlink = (group: Group, rows: DependencyRef[], i: number) => {
    const row = rows[i]
    const other = { id: row.id, key: row.key }
    const link = group === 'needs' ? { ticket: self, dependsOn: other } : { ticket: other, dependsOn: self }
    // Focus moves to the next row's ×, or to the group's + button after the last row (P12).
    const next = rows[i + 1]
    void run(removeId(group, row.key), link, false, next ? removeId(group, next.key) : plusId(group))
  }

  const small = { fontSize: token.fontSizeSM }
  const size = screens.md ? 'small' : 'middle'

  const group = (name: Group, rows: DependencyRef[]): ReactNode => {
    const isNeeds = name === 'needs'
    const label = isNeeds ? 'Needs' : 'Blocks'
    const disabledPlus = busy || (isNeeds && atCap)
    return (
      <Flex vertical gap={8}>
        <Text type="secondary" style={small}>
          {label}
          {rows.length > 0 && <span> {rows.length}</span>}
        </Text>
        {rows.length > 0 ? (
          <ul aria-label={label} style={LIST}>
            {rows.map((row, i) => {
              const id = removeId(name, row.key)
              return (
                <DependencyRow
                  key={row.key}
                  row={row}
                  group={name}
                  remove={
                    canEdit
                      ? {
                          label: isNeeds
                            ? `Remove ${row.key} from what ${ticket.key} needs`
                            : `Remove ${ticket.key} from what ${row.key} needs`,
                          title: isNeeds ? 'Remove from Needs' : 'Remove from Blocks',
                          loading: pending === id,
                          disabled: busy && pending !== id,
                          size,
                          control: id,
                          onClick: () => unlink(name, rows, i),
                        }
                      : undefined
                  }
                />
              )
            })}
          </ul>
        ) : (
          <Text type="secondary">
            {isNeeds ? 'Needs nothing. This ticket can start any time.' : 'No ticket needs this one.'}
          </Text>
        )}
        {canEdit &&
          (picking === name && !(isNeeds && atCap) ? (
            <DependencyPicker
              ariaLabel={isNeeds ? `Find a ticket ${ticket.key} needs` : `Find a ticket that needs ${ticket.key}`}
              self={ticket.key}
              excluded={excluded}
              busy={pending === plusId(name)}
              onPick={(hit) => pick(name, hit)}
              onClose={(reason) => {
                if (reason === 'escape') focusTarget.current = plusId(name)
                setPicking(null)
              }}
            />
          ) : (
            <div>
              <Button
                data-dep-control={plusId(name)}
                type="dashed"
                size={size}
                icon={<PlusOutlined aria-hidden />}
                aria-label={
                  isNeeds ? `Needs: add a ticket ${ticket.key} needs` : `Blocks: add a ticket that needs ${ticket.key}`
                }
                disabled={disabledPlus}
                onClick={() => setPicking(name)}
              >
                {label}
              </Button>
              {isNeeds && atCap && (
                <div>
                  <Text type="secondary" style={small}>
                    {NEEDS_CAP_LINE}
                  </Text>
                </div>
              )}
            </div>
          ))}
      </Flex>
    )
  }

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
      <div ref={body} aria-busy={busy}>
        <Flex vertical gap={16}>
          {/* The full Blocked by list (no +n); nothing for a closed ticket (D-02, D-16). */}
          <ReadinessTag status={ticket.status} readiness={readiness} full titles={titles} />
          {group('needs', needs)}
          {group('blocks', blocks)}
          {(needs.length > 0 || blocks.length > 0) && (
            <Flex vertical gap={8} align="flex-start">
              <Button
                type="link"
                size="small"
                aria-expanded={treeOpen}
                aria-controls={treeId}
                onClick={() => setTreeOpen((o) => !o)}
                style={{ paddingInline: 0 }}
              >
                {treeOpen ? 'Hide tree' : 'Show tree'}
              </Button>
              {treeOpen && (
                <div style={{ width: '100%', minWidth: 0 }}>
                  <TreeSection
                    id={treeId}
                    ticket={{ id: ticket.id, key: ticket.key }}
                    initialGroup={needs.length > 0 ? 'needs' : 'blocks'}
                  />
                </div>
              )}
            </Flex>
          )}
        </Flex>
      </div>
    </Card>
  )
}
