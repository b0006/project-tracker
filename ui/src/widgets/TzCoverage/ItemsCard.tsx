import { Fragment, type Ref } from 'react'
import { Card, Skeleton, Typography } from 'antd'
import { useListTzItemsQuery, type TzItemRow } from '@/entities/TzItem'
import { CountTitle } from './CountTitle'
import { ItemRow } from './ItemRow'
import { useCardBody } from './useCardBody'

const { Text } = Typography

export type TzScope = 'required' | 'all'

export interface ItemsCardProps {
  scope: TzScope
  /** The page passes the role; the widget reads none (FSD). */
  isLead: boolean
}

/** A section group heading before its first row (UI-SPEC "Group heading"). */
const GroupHeading = ({ item, first }: { item: TzItemRow; first: boolean }) => (
  <li style={{ marginTop: first ? 0 : 24 }}>
    <div role="heading" aria-level={3} style={{ display: 'flex', gap: 8, alignItems: 'baseline' }}>
      <Text strong lang="ru" style={{ overflowWrap: 'anywhere', minWidth: 0 }}>
        {item.section_title}
      </Text>
      <Text code style={{ whiteSpace: 'nowrap', flex: 'none' }}>
        {item.section}
      </Text>
    </div>
  </li>
)

/** The rows in the server's order (section order, then number), a heading before each section. */
const ItemList = ({ items, isLead }: { items: TzItemRow[]; isLead: boolean }) => (
  <ul role="list" aria-label="ТЗ items" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
    {items.map((item, i) => {
      const newSection = i === 0 || items[i - 1].section !== item.section
      return (
        <Fragment key={item.code}>
          {newSection && <GroupHeading item={item} first={i === 0} />}
          <ItemRow item={item} isLead={isLead} first={newSection} />
        </Fragment>
      )
    })}
  </ul>
)

/**
 * The Items card (D-08, UI-SPEC U10, U11): every ТЗ item the server returns for the scope, with
 * its text, status and tickets. Never a Table and never paged: at most 191 rows. Ticket statuses,
 * and the suggestions with them, change over MCP all day: refetch on focus, reconnect and visit.
 */
export const ItemsCard = ({
  scope,
  isLead,
  headingRef,
}: ItemsCardProps & { headingRef?: Ref<HTMLDivElement> }) => {
  const cardBody = useCardBody()
  const { data } = useListTzItemsQuery(
    { scope },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const items = data?.items
  const title = (
    <div ref={headingRef} tabIndex={-1} style={{ outline: 'none' }}>
      {items ? <CountTitle title="Items" count={items.length} unit="item" /> : 'Items'}
    </div>
  )
  return (
    <Card title={title} styles={cardBody}>
      {items ? (
        <ItemList items={items} isLead={isLead} />
      ) : (
        <Skeleton active paragraph={{ rows: 8 }} />
      )}
    </Card>
  )
}
