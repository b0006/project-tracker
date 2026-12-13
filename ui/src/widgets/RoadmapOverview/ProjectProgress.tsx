import type { CSSProperties } from 'react'
import { Card, Flex, Grid, Skeleton, theme, Typography } from 'antd'
import type { RoadmapResponse } from '@/entities/Phase'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { shares } from './shares'

const { Text } = Typography

type ProjectTickets = RoadmapResponse['tickets']

/** The bar's height in px. */
const BAR = 14

/** `1 ticket` / `452 tickets`. */
const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

/** `1 won't-fix ticket` / `11 won't-fix tickets`. */
const WONTFIX_FORMS: CountForms = {
  one: "won't-fix ticket",
  ruOne: 'отклонённый тикет',
  ruFew: 'отклонённых тикета',
  ruMany: 'отклонённых тикетов',
}

interface Segment {
  key: 'done' | 'in_progress' | 'remaining'
  labelKey: 'phase.statusDone' | 'phase.statusInProgress' | 'report.tagNotStarted'
  count: number
  pct: number
  color: string
  /** What the segment holds, for its tooltip. */
  hint: string
}

const useSegments = (tickets: ProjectTickets): Segment[] => {
  const { token } = theme.useToken()
  const { done, in_progress, remaining, total, by_status } = tickets
  const [donePct, progressPct, remainingPct] = shares([done, in_progress, remaining], total)
  const of = (statuses: string[]) =>
    statuses.map((s) => `${s} ${by_status[s] ?? 0}`).join(', ')
  return [
    {
      key: 'done',
      labelKey: 'phase.statusDone',
      count: done,
      pct: donePct,
      color: token.colorSuccess,
      hint: of(['DONE']),
    },
    {
      key: 'in_progress',
      labelKey: 'phase.statusInProgress',
      count: in_progress,
      pct: progressPct,
      color: token.colorPrimary,
      hint: of(['IN_PROGRESS', 'IN_REVIEW']),
    },
    {
      key: 'remaining',
      labelKey: 'report.tagNotStarted',
      count: remaining,
      pct: remainingPct,
      color: token.colorFillSecondary,
      hint: of(['TODO', 'BACKLOG', 'IDEA', 'BLOCKED']),
    },
  ]
}

const segmentWord = (s: Segment, label: string) => `${label}: ${s.count} (${s.pct}%)`

/** The `useSegments` order, so the bar tooltips find their label. */
const SEGMENT_INDEX: Record<Segment['key'], number> = { done: 0, in_progress: 1, remaining: 2 }

/** The card body padding the other roadmap cards use: 16 below md, AntD's default from md. */
const useCardBody = () => {
  const screens = Grid.useBreakpoint()
  return screens.md ? undefined : { body: { padding: 16 } }
}

const Dot = ({ color, border }: { color: string; border: string }) => (
  <span
    aria-hidden
    style={{
      display: 'inline-block',
      width: 10,
      height: 10,
      borderRadius: 2,
      background: color,
      border: `1px solid ${border}`,
      boxSizing: 'border-box',
    }}
  />
)

/** The card while GET /roadmap loads. */
export const ProjectProgressSkeleton = () => {
  const { t } = useLanguageContext()
  return (
    <Card title={t('roadmap.projectProgress')} styles={useCardBody()}>
      <Skeleton active title={false} paragraph={{ rows: 2 }} />
    </Card>
  )
}

/**
 * One bar for the whole project: every ticket in any phase or none, split into Done (DONE),
 * In progress (IN_PROGRESS and IN_REVIEW) and Not started (IDEA, BACKLOG, TODO, BLOCKED), each
 * with its count and share. WONTFIX is out of the total and named under the bar. The counts come
 * from the server (`GET /roadmap` → `tickets`), never from paging the ticket list.
 */
export const ProjectProgress = ({ tickets }: { tickets: ProjectTickets }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const cardBody = useCardBody()
  const segments = useSegments(tickets)
  const labels = segments.map((s) => t(s.labelKey))
  const { total, wontfix } = tickets
  const title = (
    <Flex gap={8} align="baseline">
      <span>{t('roadmap.projectProgress')}</span>
      <Text type="secondary" style={{ fontWeight: 400, fontSize: token.fontSize }}>
        {counted(total, language, TICKET_FORMS)}
      </Text>
    </Flex>
  )
  const track: CSSProperties = {
    display: 'flex',
    height: BAR,
    borderRadius: 4,
    overflow: 'hidden',
    background: token.colorFillSecondary,
  }
  return (
    <Card title={title} styles={cardBody} data-testid="project-progress">
      <Flex vertical gap={12}>
        <div
          role="img"
          aria-label={t('roadmap.progressAria', {
            count: counted(total, language, TICKET_FORMS),
            segments: segments.map((s, i) => segmentWord(s, labels[i])).join(', '),
          })}
          style={track}
        >
          {total > 0 &&
            segments
              .filter((s) => s.count > 0 && s.key !== 'remaining')
              .map((s) => (
                <div
                  key={s.key}
                  data-testid={`project-progress-bar-${s.key}`}
                  title={`${segmentWord(s, labels[SEGMENT_INDEX[s.key]])} · ${s.hint}`}
                  style={{
                    width: `${(s.count / total) * 100}%`,
                    minWidth: 2,
                    height: '100%',
                    background: s.color,
                  }}
                />
              ))}
        </div>
        <Flex gap={24} wrap align="baseline">
          {segments.map((s, i) => (
            <Flex
              key={s.key}
              gap={8}
              align="center"
              title={s.hint}
              data-testid={`project-progress-${s.key}`}
            >
              <Dot color={s.color} border={s.key === 'remaining' ? token.colorBorder : s.color} />
              <Text>{labels[i]}</Text>
              <Text strong>{s.count}</Text>
              <Text type="secondary">{s.pct}%</Text>
            </Flex>
          ))}
          {wontfix > 0 && (
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              {t('roadmap.wontfixNotCounted', { count: counted(wontfix, language, WONTFIX_FORMS) })}
            </Text>
          )}
        </Flex>
      </Flex>
    </Card>
  )
}
