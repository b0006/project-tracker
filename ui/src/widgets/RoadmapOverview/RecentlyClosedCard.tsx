import { useState } from 'react'
import { Alert, Button, Card, Flex, Grid, theme, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { PhaseNum, useListPhasesQuery, type PhaseRow } from '@/entities/Phase'
import { getRoutePhase } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

/** The overview lists the last 8 Done phases (D-10); more than that gets Show all. */
const RECENT = 8

/** `1 done phase` / `12 done phases`; Russian uses the numeral forms. */
const DONE_PHASE_FORMS: CountForms = {
  one: 'done phase',
  ruOne: 'закрытая фаза',
  ruFew: 'закрытые фазы',
  ruMany: 'закрытых фаз',
}

interface Props {
  /** The overview's `recently_closed`: the last 8 Done phases, newest closed first. */
  rows: PhaseRow[]
  /** `counts.DONE`: every Done phase, so the card knows whether there is more to show. */
  doneCount: number
}

const closedTime = (row: PhaseRow) => (row.closed_at ? new Date(row.closed_at).getTime() : 0)

/** Newest closed first; a Done phase with no date (never expected) goes last. */
const newestFirst = (rows: readonly PhaseRow[]) =>
  [...rows].sort((a, b) => closedTime(b) - closedTime(a))

const ClosedRow = ({ row, first, wide }: { row: PhaseRow; first: boolean; wide: boolean }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  return (
    <li
      style={{
        padding: '8px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      {/* Below md the closed date wraps under the title (UI-SPEC Contract 2). */}
      <Flex gap={8} align="baseline" wrap={!wide}>
        <PhaseNum num={row.num} decorative />
        <Link
          to={getRoutePhase(row.num)}
          className="phase-title-link"
          aria-label={t('phase.titleAria', { num: row.num, title: row.title })}
          title={row.title}
          style={{
            flex: 1,
            minWidth: 0,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
            color: token.colorText,
          }}
        >
          {row.title}
        </Link>
        {row.closed_at ? (
          <Text
            type="secondary"
            style={{
              fontSize: token.fontSizeSM,
              flex: 'none',
              flexBasis: wide ? undefined : '100%',
              paddingInlineStart: wide ? undefined : 64,
            }}
          >
            {t('roadmap.closedAt', { timestamp: formatTimestamp(row.closed_at, undefined, undefined, language) })}
          </Text>
        ) : null}
      </Flex>
    </li>
  )
}

/**
 * Recently closed (D-10, UI-SPEC U11): the last 8 Done phases as quiet one-line rows. With more
 * than 8, **Show all done phases** loads `GET /phases?view=done` once (skipped until asked; the
 * cache answers a second expand) and lists every Done phase newest closed first; the server
 * lists by number, so the card sorts. A failure stays inside the card with its own reload.
 */
export const RecentlyClosedCard = ({ rows, doneCount }: Props) => {
  const screens = Grid.useBreakpoint()
  const wide = !!screens.md
  const { language, t } = useLanguageContext()
  const [expanded, setExpanded] = useState(false)
  const all = useListPhasesQuery({ view: 'done' }, { skip: !expanded })
  const more = doneCount > RECENT

  const allRows = expanded && all.data ? newestFirst(all.data.phases) : null
  const shown = allRows ?? newestFirst(rows)
  const failed = expanded && all.isError && !all.isFetching

  return (
    <Card title={t('roadmap.recentlyClosed')} styles={wide ? undefined : { body: { padding: 16 } }}>
      {shown.length === 0 ? (
        <Text type="secondary">{t('roadmap.noneClosed')}</Text>
      ) : (
        <ul
          role="list"
          aria-label={t('roadmap.recentlyClosed')}
          style={{ listStyle: 'none', margin: 0, padding: 0 }}
        >
          {shown.map((row, i) => (
            <ClosedRow key={row.id} row={row} first={i === 0} wide={wide} />
          ))}
        </ul>
      )}
      {failed ? (
        <Alert
          type="error"
          showIcon
          title={t('roadmap.loadDoneFailed')}
          action={<Button onClick={() => void all.refetch()}>{t('roadmap.reloadDone')}</Button>}
          style={{ marginTop: 8 }}
        />
      ) : null}
      {more && !failed ? (
        allRows ? (
          // Own keys, so the Show all button's loading icon never carries over into this one.
          <Button
            key="fewer"
            type="link"
            onClick={() => setExpanded(false)}
            style={{ paddingInline: 0, marginTop: 8 }}
          >
            {t('roadmap.showFewer')}
          </Button>
        ) : (
          <Button
            key="all"
            type="link"
            loading={expanded && all.isFetching}
            onClick={() => setExpanded(true)}
            aria-label={t('roadmap.showAllAria', {
              count: counted(doneCount, language, DONE_PHASE_FORMS),
            })}
            style={{ paddingInline: 0, marginTop: 8 }}
          >
            {t('roadmap.showAll')}
          </Button>
        )
      ) : null}
    </Card>
  )
}
