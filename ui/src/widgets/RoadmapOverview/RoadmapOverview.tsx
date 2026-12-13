import type { ReactNode } from 'react'
import { Card, Col, Empty, Flex, Grid, Row, Skeleton, Statistic, theme, Typography } from 'antd'
import { sortByNum, type RoadmapResponse } from '@/entities/Phase'
import { counted, type CountForms, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { BacklogPanel } from './BacklogPanel'
import { OpenPhaseRow } from './OpenPhaseRow'
import { ProjectProgress, ProjectProgressSkeleton } from './ProjectProgress'
import { RecentlyClosedCard } from './RecentlyClosedCard'

const { Text, Title } = Typography

interface Props {
  data: RoadmapResponse
  /** Picks the empty-state body; the widget reads no role itself (the page passes it). */
  isLead: boolean
  /** The lead's empty-state buttons (05.2-08 New phase, 05.2-09 Import roadmap). Members: none. */
  emptyActions?: ReactNode
  /** The timeline card, shown under the tiles (the page composes it: a widget imports none). */
  timeline?: ReactNode
}

// The status tiles, in UI-SPEC order: counts only, no percentages or "complete" share (U3).
// The words come from the phase status keys and the nav; `en` stays exactly the old literals.
const TILES: { titleKey: TranslationKey; value: (c: RoadmapResponse['counts']) => number }[] = [
  { titleKey: 'phase.statusTodo', value: (c) => c.TODO },
  { titleKey: 'phase.statusInProgress', value: (c) => c.IN_PROGRESS },
  { titleKey: 'phase.statusDone', value: (c) => c.DONE },
  { titleKey: 'nav.backlog', value: (c) => c.backlog },
]

/** `1 open phase` / `15 open phases`; Russian picks the numeral form. */
const OPEN_PHASE_FORMS: CountForms = {
  one: 'open phase',
  ruOne: 'открытая фаза',
  ruFew: 'открытые фазы',
  ruMany: 'открытых фаз',
}

/** Card body padding: 16 below md, AntD's default 24 from md (UI-SPEC Component Inventory). */
const useCardBody = () => {
  const screens = Grid.useBreakpoint()
  return screens.md ? undefined : { body: { padding: 16 } }
}

/**
 * A card title with a 14px secondary count after it (UI-SPEC "Open phases card title"); the bare
 * number is named through its `countWord` in a title (`15 open phases`).
 */
const CountTitle = ({
  title,
  count,
  countWord,
}: {
  title: string
  count: number
  countWord: string
}) => {
  const { token } = theme.useToken()
  return (
    <Flex gap={8} align="baseline">
      <span>{title}</span>
      <Text
        type="secondary"
        title={countWord}
        style={{ fontWeight: 400, fontSize: token.fontSize }}
      >
        {count}
      </Text>
    </Flex>
  )
}

const isEmptyRoadmap = ({ counts }: RoadmapResponse) =>
  counts.TODO + counts.IN_PROGRESS + counts.DONE + counts.backlog === 0

/** No phases at all, backlog included (UI-SPEC Core elements): what to do next, by role. */
const EmptyRoadmap = ({ isLead, actions }: { isLead: boolean; actions?: ReactNode }) => {
  const { t } = useLanguageContext()
  return (
    <Card>
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <Flex vertical gap={4} align="center">
            <Title level={5} style={{ margin: 0 }}>
              {t('roadmap.emptyTitle')}
            </Title>
            <Text type="secondary">
              {isLead ? t('roadmap.emptyLead') : t('roadmap.emptyMember')}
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
}

/**
 * The overview while GET /roadmap loads (UI-SPEC loading row "Overview"): four small tile cards
 * with a one-row Skeleton, then the sections in their final layout with their own skeletons.
 */
export const RoadmapOverviewSkeleton = () => {
  const cardBody = useCardBody()
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={24}>
      <ProjectProgressSkeleton />
      <Row gutter={[16, 16]}>
        {TILES.map((tile) => (
          <Col key={tile.titleKey} xs={12} md={6}>
            <Card size="small">
              <Skeleton active title={false} paragraph={{ rows: 1 }} />
            </Card>
          </Col>
        ))}
      </Row>
      <Row gutter={[24, 16]}>
        <Col xs={24} xl={16}>
          <Card title={t('roadmap.openPhases')} styles={cardBody}>
            <Skeleton active paragraph={{ rows: 6 }} />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Flex vertical gap={16}>
            <Card title={t('roadmap.recentlyClosed')} styles={cardBody}>
              <Skeleton active paragraph={{ rows: 2 }} />
            </Card>
            <BacklogPanel />
          </Flex>
        </Col>
      </Row>
    </Flex>
  )
}

/**
 * The roadmap overview (D-10, D-11): the project progress bar, status tiles, then Open phases beside Recently closed and the
 * Backlog from xl (one column below it), or the empty state.
 * Reads no role; the page passes `isLead` and the lead's empty-state actions.
 */
export const RoadmapOverview = ({ data, isLead, emptyActions, timeline }: Props) => {
  const cardBody = useCardBody()
  const { language, t } = useLanguageContext()

  if (isEmptyRoadmap(data)) return <EmptyRoadmap isLead={isLead} actions={emptyActions} />

  // The server sends `open` in number order; sorting again keeps the list right if it ever doesn't.
  const open = sortByNum(data.open)

  return (
    <Flex vertical gap={24}>
      {/* First thing on the page: the whole project's tickets, done / in progress / not started. */}
      <ProjectProgress tickets={data.tickets} />
      <Row gutter={[16, 16]}>
        {TILES.map((tile) => (
          <Col key={tile.titleKey} xs={12} md={6}>
            <Card size="small">
              <Statistic title={t(tile.titleKey)} value={tile.value(data.counts)} />
            </Card>
          </Col>
        ))}
      </Row>
      {timeline}
      <Row gutter={[24, 16]}>
        <Col xs={24} xl={16}>
          <Card
            title={
              <CountTitle
                title={t('roadmap.openPhases')}
                count={open.length}
                countWord={counted(open.length, language, OPEN_PHASE_FORMS)}
              />
            }
            styles={cardBody}
          >
            {open.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('roadmap.noOpen')} />
            ) : (
              <ul
                role="list"
                aria-label={t('roadmap.openPhases')}
                style={{ listStyle: 'none', margin: 0, padding: 0 }}
              >
                {open.map((phase, i) => (
                  <OpenPhaseRow key={phase.id} phase={phase} first={i === 0} />
                ))}
              </ul>
            )}
          </Card>
        </Col>
        {/* From xl a right column; below it one column in the order Open, Recently closed, Backlog. */}
        <Col xs={24} xl={8}>
          <Flex vertical gap={16}>
            <RecentlyClosedCard rows={data.recently_closed} doneCount={data.counts.DONE} />
            <BacklogPanel rows={data.backlog} />
          </Flex>
        </Col>
      </Row>
    </Flex>
  )
}
