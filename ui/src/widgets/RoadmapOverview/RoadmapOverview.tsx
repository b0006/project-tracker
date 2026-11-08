import { Card, Col, Empty, Flex, Grid, Row, Statistic, theme, Typography } from 'antd'
import {
  OptionalTag,
  PhaseNum,
  PhaseStatusTag,
  PhaseTitle,
  sortByNum,
  type PhaseRow,
  type RoadmapResponse,
} from '@/entities/Phase'
import { getRoutePhase } from '@/shared/const/router'

const { Text } = Typography

interface Props {
  data: RoadmapResponse
}

// The status tiles, in UI-SPEC order: counts only, no percentages or "complete" share (U3).
const TILES: { title: string; value: (c: RoadmapResponse['counts']) => number }[] = [
  { title: 'To do', value: (c) => c.TODO },
  { title: 'In progress', value: (c) => c.IN_PROGRESS },
  { title: 'Done', value: (c) => c.DONE },
  { title: 'Backlog', value: (c) => c.backlog },
]

/** A card title with a 14px secondary count after it (UI-SPEC "Open phases card title"). */
const CountTitle = ({ title, count }: { title: string; count: number }) => {
  const { token } = theme.useToken()
  return (
    <Flex gap={8} align="baseline">
      <span>{title}</span>
      <Text type="secondary" style={{ fontWeight: 400, fontSize: token.fontSize }}>
        {count}
      </Text>
    </Flex>
  )
}

const OpenPhaseRow = ({
  phase,
  first,
  wide,
}: {
  phase: PhaseRow
  first: boolean
  wide: boolean
}) => {
  const { token } = theme.useToken()
  const title = <PhaseTitle phase={phase} to={getRoutePhase(phase.num)} />
  const tags = (
    <>
      <PhaseStatusTag status={phase.status} />
      {phase.optional && <OptionalTag />}
    </>
  )
  return (
    <li
      style={{
        padding: '16px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      {wide ? (
        <Flex gap={8} align="baseline">
          <PhaseNum num={phase.num} decorative />
          <div style={{ flex: 1, minWidth: 0 }}>{title}</div>
          {tags}
        </Flex>
      ) : (
        // Below md the title gets its own full-width line (UI-SPEC U6): a 100-character title
        // next to a chip and a tag would get ~60px at 320px.
        <Flex vertical gap={8}>
          <Flex gap={8} align="baseline" wrap>
            <PhaseNum num={phase.num} decorative />
            {tags}
          </Flex>
          <div style={{ minWidth: 0 }}>{title}</div>
        </Flex>
      )}
    </li>
  )
}

/**
 * The roadmap overview (D-10, D-11): status tiles and the Open phases list. Reads no role; the
 * page decides what a lead sees around it.
 */
export const RoadmapOverview = ({ data }: Props) => {
  const screens = Grid.useBreakpoint()
  const wide = !!screens.md
  const cardBody = wide ? undefined : { body: { padding: 16 } }
  // The server sends `open` in number order; sorting again keeps the list right if it ever doesn't.
  const open = sortByNum(data.open)

  return (
    <Flex vertical gap={24}>
      <Row gutter={[16, 16]}>
        {TILES.map((tile) => (
          <Col key={tile.title} xs={12} md={6}>
            <Card size="small">
              <Statistic title={tile.title} value={tile.value(data.counts)} />
            </Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[24, 16]}>
        <Col xs={24} xl={16}>
          <Card title={<CountTitle title="Open phases" count={open.length} />} styles={cardBody}>
            {open.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No open phases. Every numbered phase is done, or the rest wait in the backlog."
              />
            ) : (
              <ul
                role="list"
                aria-label="Open phases"
                style={{ listStyle: 'none', margin: 0, padding: 0 }}
              >
                {open.map((phase, i) => (
                  <OpenPhaseRow key={phase.id} phase={phase} first={i === 0} wide={wide} />
                ))}
              </ul>
            )}
          </Card>
        </Col>
      </Row>
    </Flex>
  )
}
