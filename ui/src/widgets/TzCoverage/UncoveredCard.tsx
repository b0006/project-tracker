import { Button, Card, Empty, Flex, theme, Typography } from 'antd'
import { OptionalTag } from '@/entities/Phase'
import { TzCode, TzStatusTag, type TzUncoveredRow } from '@/entities/TzItem'
import { type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { CountTitle } from './CountTitle'
import { useCardBody } from './useCardBody'

const { Text } = Typography

/** Rows shown before the "Show all" link (UI-SPEC U16). */
const SHOWN = 10

const UNCOVERED_FORMS: CountForms = {
  one: 'uncovered item',
  ruOne: 'непокрытый пункт',
  ruFew: 'непокрытых пункта',
  ruMany: 'непокрытых пунктов',
}

/**
 * One uncovered item: the code as a link to its single-item view, the status, Optional when
 * optional; then the Russian text clamped to 2 lines with the full text as its title (React text).
 */
const UncoveredItem = ({
  row,
  first,
  href,
}: {
  row: TzUncoveredRow
  first: boolean
  href: string
}) => {
  const { token } = theme.useToken()
  return (
    <li
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex vertical gap={4}>
        <Flex wrap gap={4} align="center">
          <TzCode code={row.code} to={href} />
          <TzStatusTag status={row.status} />
          {row.optional && <OptionalTag />}
        </Flex>
        <div
          lang="ru"
          title={row.text}
          style={{
            display: '-webkit-box',
            WebkitLineClamp: 2,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
            overflowWrap: 'anywhere',
          }}
        >
          {row.text}
        </div>
      </Flex>
    </li>
  )
}

/**
 * The Uncovered card: the in-scope items with no live ticket, in spec order, the first 10. With
 * more, and `onShowAll`, it ends with a link that shows them all in the Items card (U16). Each
 * code links to `itemHref(code)`, which the page builds from its URL (the widget reads none).
 */
export const UncoveredCard = ({
  rows,
  itemHref,
  onShowAll,
}: {
  rows: TzUncoveredRow[]
  itemHref: (code: string) => string
  onShowAll?: () => void
}) => {
  const { token } = theme.useToken()
  const cardBody = useCardBody()
  const { t } = useLanguageContext()
  return (
    <Card
      title={
        <CountTitle
          title={t('tz.uncovered')}
          count={rows.length}
          unit={UNCOVERED_FORMS}
        />
      }
      styles={cardBody}
    >
      {rows.length === 0 ? (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('tz.everythingCovered')} />
      ) : (
        <Flex vertical gap={8} align="flex-start">
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('tz.uncoveredHint')}
          </Text>
          <ul
            role="list"
            aria-label={t('tz.uncoveredItemsAria')}
            style={{ listStyle: 'none', margin: 0, padding: 0, alignSelf: 'stretch' }}
          >
            {rows.slice(0, SHOWN).map((row, i) => (
              <UncoveredItem key={row.code} row={row} first={i === 0} href={itemHref(row.code)} />
            ))}
          </ul>
          {rows.length > SHOWN && onShowAll ? (
            <Button type="link" onClick={onShowAll} style={{ paddingInline: 0 }}>
              {t('tz.showAllUncovered', { count: rows.length })}
            </Button>
          ) : null}
        </Flex>
      )}
    </Card>
  )
}
