import { Collapse, Flex, Skeleton, Tag, theme, Typography } from 'antd'
import { PhaseNum, PhaseTitle, sortByNum, type PhaseRow } from '@/entities/Phase'
import { getRoutePhase } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'

const { Text } = Typography

interface Props {
  /** The overview's `backlog`: every 999.x phase. Absent while the roadmap loads: the header shows
   * without a count (UI-SPEC "Loading"). */
  rows?: PhaseRow[]
}

const BacklogRow = ({ row, first }: { row: PhaseRow; first: boolean }) => {
  const { token } = theme.useToken()
  return (
    <li
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex vertical gap={4}>
        <Flex gap={8} align="baseline">
          <PhaseNum num={row.num} decorative />
          <div style={{ flex: 1, minWidth: 0 }}>
            <PhaseTitle phase={row} to={getRoutePhase(row.num)} />
          </div>
          <Tag style={{ marginInlineEnd: 0, flex: 'none' }}>{row.area}</Tag>
        </Flex>
        {row.notes_md ? (
          // Why it was deferred, as plain text: markdown syntax shows as typed in this preview
          // line (the detail page renders it, sanitised). Two lines at most; the full text in title.
          <Text
            type="secondary"
            title={row.notes_md}
            style={{
              fontSize: token.fontSizeSM,
              display: '-webkit-box',
              WebkitLineClamp: 2,
              WebkitBoxOrient: 'vertical',
              overflow: 'hidden',
              overflowWrap: 'anywhere',
            }}
          >
            {row.notes_md}
          </Text>
        ) : null}
      </Flex>
    </li>
  )
}

/**
 * The backlog (D-03, D-11, UI-SPEC U10): one Collapse panel of the 999.x ideas in 999.N order,
 * collapsed on every visit (no stored state), so parked ideas stay out of the way.
 */
export const BacklogPanel = ({ rows }: Props) => {
  const { token } = theme.useToken()
  const items = rows ? sortByNum(rows) : null
  const header = (
    <Flex gap={8} align="baseline" wrap>
      <Text strong style={{ fontSize: token.fontSizeLG }}>
        Backlog
      </Text>
      {items ? (
        <Text type="secondary" title={plural(items.length, 'backlog item')}>
          {items.length}
        </Text>
      ) : null}
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        Ideas parked for later (999.x).
      </Text>
    </Flex>
  )
  const body = !items ? (
    <Skeleton active title={false} paragraph={{ rows: 2 }} />
  ) : items.length === 0 ? (
    <Text type="secondary">
      The backlog is empty. Number a phase 999.1 or higher to park an idea here.
    </Text>
  ) : (
    <ul role="list" aria-label="Backlog" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {items.map((row, i) => (
        <BacklogRow key={row.id} row={row} first={i === 0} />
      ))}
    </ul>
  )
  return <Collapse items={[{ key: 'backlog', label: header, children: body }]} />
}
