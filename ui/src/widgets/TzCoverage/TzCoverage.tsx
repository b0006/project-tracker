import { useRef, type ReactNode } from 'react'
import { Card, Col, Empty, Flex, Row, Skeleton, Statistic, theme, Typography } from 'antd'
import type { TzCounts, TzOverview } from '@/entities/TzItem'
import { HEADER_HEIGHT } from '@/shared/const/layout'
import type { Language } from '@/shared/const/languages'
import { getRouteTz } from '@/shared/const/router'
import { counted, type CountForms, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { ItemsCard, type TzItemsNav } from './ItemsCard'
import { SectionsCard } from './SectionsCard'
import { UncoveredCard } from './UncoveredCard'
import { isTzEmpty } from './isTzEmpty'
import { useCardBody } from './useCardBody'

const { Text, Title } = Typography

interface Props {
  data: TzOverview
  /** Picks the empty-state body; the widget reads no role itself (the page passes it). */
  isLead: boolean
  /** The lead's empty-state action (05.3-08 Import ТЗ). Members never get it. */
  emptyActions?: ReactNode
  /**
   * The Items card's scope, role, URL params and setters (the page owns the URL). Absent: no Items
   * card, and the section titles and Show all stay plain (the cards alone).
   */
  items?: TzItemsNav
}

type TzTranslate = (key: TranslationKey, params?: Record<string, string | number>) => string

interface Tile {
  titleKey: TranslationKey
  value: (c: TzCounts) => number
  suffix?: string
  footer: (c: TzCounts, language: Language, t: TzTranslate) => string
}

const ITEM_FORMS: CountForms = {
  one: 'item',
  ruOne: 'пункт',
  ruFew: 'пункта',
  ruMany: 'пунктов',
}

// The headline tiles in UI-SPEC order (D-07, U4, U5). Every number is the server's: the two
// percentages are its floored done_pct and linked_pct, never computed here, with their counts in
// the footer; Uncovered is the in-scope items without a live ticket and Dropped the lead's drops.
const TILES: Tile[] = [
  {
    titleKey: 'tz.covered',
    value: (c) => c.done_pct,
    suffix: '%',
    footer: (c, language, t) =>
      t('tz.coveredFooter', {
        done: c.by_status.DONE,
        items: counted(c.total, language, ITEM_FORMS),
      }),
  },
  {
    titleKey: 'tz.planned',
    value: (c) => c.linked_pct,
    suffix: '%',
    footer: (c, _language, t) => t('tz.plannedFooter', { linked: c.linked, total: c.total }),
  },
  {
    titleKey: 'tz.uncovered',
    value: (c) => c.total - c.linked,
    footer: (_c, _language, t) => t('tz.uncoveredFooter'),
  },
  {
    titleKey: 'tz.dropped',
    value: (c) => c.dropped,
    footer: (_c, _language, t) => t('tz.droppedFooter'),
  },
]

const TileCard = ({ tile, counts }: { tile: Tile; counts: TzCounts }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  return (
    <Card size="small" style={{ height: '100%' }}>
      <Flex vertical gap={4}>
        <Statistic title={t(tile.titleKey)} value={tile.value(counts)} suffix={tile.suffix} />
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {tile.footer(counts, language, t)}
        </Text>
      </Flex>
    </Card>
  )
}

/** No ТЗ items at all (UI-SPEC Core elements "Empty state"): what happens next, by role. */
const EmptyTz = ({ isLead, actions }: { isLead: boolean; actions?: ReactNode }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  return (
    <Card>
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <Flex vertical gap={4} align="center">
            {/* Level 2 under the page title, at the 16px of a level-5 Title (R2 IN-01). */}
            <Title
              level={2}
              style={{
                margin: 0,
                fontSize: token.fontSizeHeading5,
                lineHeight: token.lineHeightHeading5,
              }}
            >
              {t('tz.emptyTitle')}
            </Title>
            <Text type="secondary">{isLead ? t('tz.emptyLead') : t('tz.emptyMember')}</Text>
          </Flex>
        }
      >
        {/* Members never get actions, even if some are passed (absent, not disabled). */}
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
 * The coverage while GET /tz loads (UI-SPEC loading "ТЗ page first load"): four small tile cards
 * with a one-row Skeleton, then Sections (8 rows), Uncovered (4 rows) and Items (8 rows) in their
 * final layout.
 */
export const TzCoverageSkeleton = () => {
  const cardBody = useCardBody()
  const { t } = useLanguageContext()
  return (
    <Flex vertical gap={24}>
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
          <Card title={t('tz.sections')} styles={cardBody}>
            <Skeleton active paragraph={{ rows: 8 }} />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Card title={t('tz.uncovered')} styles={cardBody}>
            <Skeleton active paragraph={{ rows: 4 }} />
          </Card>
        </Col>
      </Row>
      <Card title={t('tz.items')} styles={cardBody}>
        <Skeleton active paragraph={{ rows: 8 }} />
      </Card>
    </Flex>
  )
}

/**
 * The ТЗ coverage (D-07, D-13, UI-SPEC Contract 2): four tiles from the server's overall counts
 * (4 in a row from md, 2 × 2 below it), then Sections beside Uncovered from xl (16 / 8), one
 * column below xl. With no ТЗ items (the overview's sections empty) the empty state instead.
 */
export const TzCoverage = ({ data, isLead, emptyActions, items }: Props) => {
  const { token } = theme.useToken()
  const itemsRef = useRef<HTMLDivElement>(null)
  const itemsHeadingRef = useRef<HTMLDivElement>(null)
  // No ТЗ items at all: the empty state, and the Items card (with its request) never mounts.
  if (isTzEmpty(data)) return <EmptyTz isLead={isLead} actions={emptyActions} />

  // A jump into Items (UI-SPEC Contract 2): set the filter, scroll the card in below the header
  // (its scroll-margin-top) and put the focus on its heading.
  const jumpToItems = (patch: Parameters<TzItemsNav['onFiltersChange']>[0]) => {
    items?.onFiltersChange(patch)
    itemsRef.current?.scrollIntoView({ block: 'start' })
    itemsHeadingRef.current?.focus({ preventScroll: true })
  }
  return (
    <Flex vertical gap={24}>
      <Row gutter={[16, 16]}>
        {TILES.map((tile) => (
          <Col key={tile.titleKey} xs={12} md={6}>
            <TileCard tile={tile} counts={data.overall} />
          </Col>
        ))}
      </Row>
      <Row gutter={[24, 16]}>
        <Col xs={24} xl={16}>
          <SectionsCard
            sections={data.sections}
            onShowSection={items ? (section) => jumpToItems({ section }) : undefined}
          />
        </Col>
        <Col xs={24} xl={8}>
          <UncoveredCard
            rows={data.uncovered}
            itemHref={
              items?.itemHref ??
              ((code) => getRouteTz({ item: code, scope: data.scope === 'all' ? 'all' : undefined }))
            }
            onShowAll={items ? () => jumpToItems({ uncovered: true }) : undefined}
          />
        </Col>
      </Row>
      {items ? (
        // The jump target of the section titles and the Show all / Review links: it scrolls in
        // below the fixed header (64 + 16).
        <div
          id="tz-items"
          ref={itemsRef}
          style={{ scrollMarginTop: HEADER_HEIGHT + token.margin }}
        >
          <ItemsCard
            {...items}
            sections={data.sections}
            differsCount={data.differs_count}
            onReviewDiffers={() => jumpToItems({ differs: true })}
            headingRef={itemsHeadingRef}
          />
        </div>
      ) : null}
    </Flex>
  )
}
