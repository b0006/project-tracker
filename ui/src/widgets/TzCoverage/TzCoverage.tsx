import { Card, Col, Flex, Row, Statistic, theme, Typography } from 'antd'
import type { TzCounts, TzOverview } from '@/entities/TzItem'
import { plural } from '@/shared/lib/plural'
import { SectionsCard } from './SectionsCard'
import { UncoveredCard } from './UncoveredCard'

const { Text } = Typography

interface Props {
  data: TzOverview
  /** The widget reads no role itself; the page passes it (UI-SPEC FSD Placement). */
  isLead: boolean
}

interface Tile {
  title: string
  value: (c: TzCounts) => number
  suffix?: string
  footer: (c: TzCounts) => string
}

// The headline tiles in UI-SPEC order (D-07, U4, U5). Every number is the server's: the two
// percentages are its floored done_pct and linked_pct, never computed here, with their counts in
// the footer; Uncovered is the in-scope items without a live ticket and Dropped the lead's drops.
const TILES: Tile[] = [
  {
    title: 'Covered',
    value: (c) => c.done_pct,
    suffix: '%',
    footer: (c) => `${c.by_status.DONE} of ${plural(c.total, 'item')} done`,
  },
  {
    title: 'Planned',
    value: (c) => c.linked_pct,
    suffix: '%',
    footer: (c) => `${c.linked} of ${c.total} linked to tickets`,
  },
  { title: 'Uncovered', value: (c) => c.total - c.linked, footer: () => 'no ticket yet' },
  { title: 'Dropped', value: (c) => c.dropped, footer: () => 'not counted' },
]

const TileCard = ({ tile, counts }: { tile: Tile; counts: TzCounts }) => {
  const { token } = theme.useToken()
  return (
    <Card size="small" style={{ height: '100%' }}>
      <Flex vertical gap={4}>
        <Statistic title={tile.title} value={tile.value(counts)} suffix={tile.suffix} />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {tile.footer(counts)}
        </Text>
      </Flex>
    </Card>
  )
}

/**
 * The ТЗ coverage (D-07, D-13, UI-SPEC Contract 2): four tiles from the server's overall counts
 * (4 in a row from md, 2 × 2 below it), then Sections beside Uncovered from xl (16 / 8), one
 * column below xl.
 */
export const TzCoverage = ({ data }: Props) => (
  <Flex vertical gap={24}>
    <Row gutter={[16, 16]}>
      {TILES.map((tile) => (
        <Col key={tile.title} xs={12} md={6}>
          <TileCard tile={tile} counts={data.overall} />
        </Col>
      ))}
    </Row>
    <Row gutter={[24, 16]}>
      <Col xs={24} xl={16}>
        <SectionsCard sections={data.sections} />
      </Col>
      <Col xs={24} xl={8}>
        <UncoveredCard rows={data.uncovered} />
      </Col>
    </Row>
  </Flex>
)
