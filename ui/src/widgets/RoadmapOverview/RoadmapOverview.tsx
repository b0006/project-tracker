import type { ReactNode } from 'react'
import { Card, Col, Empty, Flex, Grid, Row, Skeleton, Statistic, theme, Typography } from 'antd'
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

const { Text, Title } = Typography

interface Props {
  data: RoadmapResponse
  /** Picks the empty-state body; the widget reads no role itself (the page passes it). */
  isLead: boolean
  /** The lead's empty-state buttons (05.2-08 New phase, 05.2-09 Import roadmap). Members: none. */
  emptyActions?: ReactNode
}

// The status tiles, in UI-SPEC order: counts only, no percentages or "complete" share (U3).
const TILES: { title: string; value: (c: RoadmapResponse['counts']) => number }[] = [
  { title: 'To do', value: (c) => c.TODO },
  { title: 'In progress', value: (c) => c.IN_PROGRESS },
  { title: 'Done', value: (c) => c.DONE },
  { title: 'Backlog', value: (c) => c.backlog },
]

/** Card body padding: 16 below md, AntD's default 24 from md (UI-SPEC Component Inventory). */
const useCardBody = () => {
  const screens = Grid.useBreakpoint()
  return screens.md ? undefined : { body: { padding: 16 } }
}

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

const isEmptyRoadmap = ({ counts }: RoadmapResponse) =>
  counts.TODO + counts.IN_PROGRESS + counts.DONE + counts.backlog === 0

/** No phases at all, backlog included (UI-SPEC Core elements): what to do next, by role. */
const EmptyRoadmap = ({ isLead, actions }: { isLead: boolean; actions?: ReactNode }) => (
  <Card>
    <Empty
      image={Empty.PRESENTED_IMAGE_SIMPLE}
      description={
        <Flex vertical gap={4} align="center">
          <Title level={5} style={{ margin: 0 }}>
            No roadmap yet
          </Title>
          <Text type="secondary">
            {isLead
              ? 'Import the roadmap file, or add the first phase by hand.'
              : 'Your lead adds the phases here. Check back later.'}
          </Text>
        </Flex>
      }
    >
      {/* Members never get actions, even if some are passed (absent, not disabled; U26). */}
      {isLead && actions ? (
        <Flex gap={8} justify="center" wrap>
          {actions}
        </Flex>
      ) : null}
    </Empty>
  </Card>
)

/**
 * The overview while GET /roadmap loads (UI-SPEC loading row "Overview"): four small tile cards
 * with a one-row Skeleton, then the sections in their final layout with their own skeletons.
 */
export const RoadmapOverviewSkeleton = () => {
  const cardBody = useCardBody()
  return (
    <Flex vertical gap={24}>
      <Row gutter={[16, 16]}>
        {TILES.map((tile) => (
          <Col key={tile.title} xs={12} md={6}>
            <Card size="small">
              <Skeleton active title={false} paragraph={{ rows: 1 }} />
            </Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[24, 16]}>
        <Col xs={24} xl={16}>
          <Card title="Open phases" styles={cardBody}>
            <Skeleton active paragraph={{ rows: 6 }} />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Card title="Recently closed" styles={cardBody}>
            <Skeleton active paragraph={{ rows: 2 }} />
          </Card>
        </Col>
      </Row>
    </Flex>
  )
}

/**
 * The roadmap overview (D-10, D-11): status tiles and the Open phases list, or the empty state.
 * Reads no role; the page passes `isLead` and the lead's empty-state actions.
 */
export const RoadmapOverview = ({ data, isLead, emptyActions }: Props) => {
  const screens = Grid.useBreakpoint()
  const wide = !!screens.md
  const cardBody = useCardBody()

  if (isEmptyRoadmap(data)) return <EmptyRoadmap isLead={isLead} actions={emptyActions} />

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
