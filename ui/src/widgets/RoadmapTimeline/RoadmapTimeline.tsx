import type { CSSProperties } from 'react'
import { Card, Flex, Grid, theme, Typography } from 'antd'
import { CheckOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  OptionalTag,
  PhaseNum,
  PhaseTrackTag,
  formatPhaseDates,
  sortByNum,
  trackLine,
  trackWord,
  type PhaseRow,
  type RoadmapTrack,
} from '@/entities/Phase'
import { getRoutePhase } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { attentionLine, overallLine } from './timelineLines'
import {
  barSpan,
  buildScale,
  todayOffset,
  type TimelineScale,
  type TimelineWeek,
} from './timelineScale'

const { Text } = Typography

interface Props {
  /** Every numbered phase (the 999.x backlog has no plan and is left out by the caller too). */
  phases: PhaseRow[]
  /** The server's overall line (`GET /roadmap` `track`): the one place the signal is computed. */
  track: RoadmapTrack
  /** Adds where to set the dates to the empty line. */
  isLead: boolean
}

/** From md: the phase, the bars, the state. Below it each row stacks. */
const COLUMNS = 'minmax(180px, 260px) minmax(0, 1fr) 150px'
const BAR_CELL = 28
const BAR = 14

/** The colour a phase's bar fills with: its state, never a colour alone (the tag names it). */
const useFill = () => {
  const { token } = theme.useToken()
  return (state: string): string => {
    if (state === 'behind') return token.colorWarning
    if (state === 'overdue') return token.colorError
    if (state === 'upcoming') return token.colorTextQuaternary
    return token.colorSuccess
  }
}

/** `5 of 10 tickets done`, or `no tickets yet`. */
const countText = (p: PhaseRow, language: Language) =>
  p.progress.total === 0
    ? translate(language, 'phase.noTicketsYet')
    : translate(language, 'phase.progressDone', { done: p.progress.done, total: p.progress.total })

/** What a screen reader hears for one bar. */
const barLabel = (p: PhaseRow, language: Language) => {
  const dates =
    p.start_date && p.due_date
      ? formatPhaseDates(p.start_date, p.due_date)
      : translate(language, 'roadmap.barNoDates')
  const count =
    p.progress.total === 0
      ? translate(language, 'roadmap.barNoTickets')
      : translate(language, 'roadmap.barTicketsDone', {
          done: p.progress.done,
          total: p.progress.total,
        })
  return translate(language, 'phase.barAria', {
    num: p.num,
    dates,
    count,
    state: trackWord(p.track.state, language),
  })
}

/** Week lines behind the bars: one hairline at the start of each week. */
const useWeekGrid = (weeks: number): CSSProperties => {
  const { token } = theme.useToken()
  return {
    backgroundImage: `linear-gradient(to right, ${token.colorBorderSecondary} 1px, transparent 1px)`,
    backgroundSize: `${100 / weeks}% 100%`,
  }
}

/** The week labels over the bars. Narrow scales label every other week so numbers never touch. */
const WeekHeader = ({
  weeks,
  today,
  dense,
  language,
}: {
  weeks: TimelineWeek[]
  today: number | null
  dense: boolean
  language: Language
}) => {
  const { token } = theme.useToken()
  const step = dense && weeks.length > 8 ? 2 : 1
  return (
    <div aria-hidden style={{ position: 'relative', height: 34, minWidth: 0 }}>
      {weeks.map((week, i) =>
        i % step === 0 ? (
          <span
            key={week.day}
            style={{
              position: 'absolute',
              left: `${(i * 100) / weeks.length}%`,
              top: 0,
              paddingInlineStart: 3,
              fontSize: 11,
              lineHeight: '16px',
              whiteSpace: 'nowrap',
              color: token.colorTextSecondary,
            }}
          >
            {week.label}
          </span>
        ) : null,
      )}
      {today !== null && (
        <span
          style={{
            position: 'absolute',
            left: `${today}%`,
            bottom: 0,
            // Keeps the word inside the scale at either edge.
            transform: `translateX(${today < 8 ? '0' : today > 92 ? '-100%' : '-50%'})`,
            fontSize: 11,
            lineHeight: '16px',
            fontWeight: 600,
            whiteSpace: 'nowrap',
            color: token.colorPrimary,
          }}
        >
          {translate(language, 'roadmap.today')}
        </span>
      )}
    </div>
  )
}

/** One phase's bar on the week scale, with the today line through it. */
const BarCell = ({
  phase,
  scale,
  today,
  stretch = false,
  language,
}: {
  phase: PhaseRow
  scale: TimelineScale
  today: number | null
  /** Fill the grid row's height (from md) instead of a fixed one. */
  stretch?: boolean
  language: Language
}) => {
  const { token } = theme.useToken()
  const fill = useFill()
  const grid = useWeekGrid(scale.weeks.length)
  const span =
    phase.start_date && phase.due_date ? barSpan(scale, phase.start_date, phase.due_date) : null
  const closed = phase.track.state === 'done'
  const { done, total } = phase.progress
  const share = closed ? 100 : total > 0 ? Math.min(100, (done / total) * 100) : 0
  const label = barLabel(phase, language)
  return (
    <div
      data-testid={`timeline-bar-${phase.num}`}
      style={{
        position: 'relative',
        minWidth: 0,
        ...(stretch ? { alignSelf: 'stretch', minHeight: BAR_CELL } : { height: BAR_CELL }),
        ...grid,
      }}
    >
      {span && (
        <div
          role="img"
          aria-label={label}
          title={label}
          data-track={phase.track.state}
          style={{
            position: 'absolute',
            left: `${span.left}%`,
            width: `${span.width}%`,
            minWidth: 6,
            top: '50%',
            marginTop: -BAR / 2,
            height: BAR,
            boxSizing: 'border-box',
            borderRadius: 4,
            overflow: 'hidden',
            background: token.colorFillSecondary,
            // An optional phase reads as dashed, a required one as solid.
            border: `1px ${phase.optional ? 'dashed' : 'solid'} ${fill(phase.track.state)}`,
          }}
        >
          <div
            data-testid={`timeline-fill-${phase.num}`}
            style={{ width: `${share}%`, height: '100%', background: fill(phase.track.state) }}
          />
          {closed && (
            <CheckOutlined
              aria-hidden
              style={{
                position: 'absolute',
                insetInlineStart: 3,
                top: 1,
                fontSize: 10,
                color: token.colorTextLightSolid,
              }}
            />
          )}
        </div>
      )}
      {today !== null && (
        <div
          aria-hidden
          style={{
            position: 'absolute',
            left: `${today}%`,
            top: 0,
            bottom: 0,
            width: 2,
            marginInlineStart: -1,
            background: token.colorPrimary,
          }}
        />
      )}
    </div>
  )
}

/** The phase's name: the number chip and the theme as a link to the phase. */
const PhaseName = ({ phase, language }: { phase: PhaseRow; language: Language }) => {
  const { token } = theme.useToken()
  return (
    <Flex gap={8} align="baseline" style={{ minWidth: 0 }}>
      <PhaseNum num={phase.num} decorative />
      <Link
        to={getRoutePhase(phase.num)}
        className="phase-title-link"
        aria-label={translate(language, 'phase.titleAria', { num: phase.num, title: phase.title })}
        title={phase.title}
        style={{
          minWidth: 0,
          fontWeight: 600,
          color: token.colorText,
          overflowWrap: 'anywhere',
        }}
      >
        {phase.theme ?? phase.title}
      </Link>
    </Flex>
  )
}

/** Under the name: the dates, the optional star and what the plan expects. */
const PhaseMeta = ({
  phase,
  withCount,
  language,
}: {
  phase: PhaseRow
  withCount: boolean
  language: Language
}) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const line = trackLine(phase, language)
  const dates =
    phase.start_date && phase.due_date ? formatPhaseDates(phase.start_date, phase.due_date) : null
  const text = [dates, withCount ? countText(phase, language) : null, line]
    .filter((part): part is string => !!part)
    .join(' · ')
  return (
    <Flex wrap gap={8} align="center" style={{ minWidth: 0 }}>
      {withCount && <PhaseTrackTag state={phase.track.state} />}
      {phase.optional && <OptionalTag />}
      {text && (
        <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
          {text}
        </Text>
      )}
    </Flex>
  )
}

/**
 * The roadmap on a week scale (ADR 0031): one row per numbered phase, a bar from its start date
 * to its due date filled by its tickets done, a line at today, closed phases solid with a check,
 * optional phases dashed, phases without dates listed with no bar. A bar whose fill stops left of
 * the today line is behind; the tag says so in words, from the server's `track`.
 */
export const RoadmapTimeline = ({ phases, track, isLead }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const wide = !!Grid.useBreakpoint().md
  const rows = sortByNum(phases)
  const scale = buildScale(rows, track.today)
  const small = { fontSize: token.fontSizeSM }
  const cardStyles = wide ? undefined : { body: { padding: 16 } }
  const title = (
    <Flex gap={8} align="center" wrap>
      <span>{t('roadmap.timeline')}</span>
      {scale && <PhaseTrackTag state={track.state} />}
    </Flex>
  )

  if (!scale) {
    return (
      <Card title={title} styles={cardStyles}>
        <Text type="secondary">
          {t('roadmap.noDatesYet')}
          {isLead ? t('roadmap.noDatesLead') : t('roadmap.noDatesMember')}
        </Text>
      </Card>
    )
  }

  const today = todayOffset(scale, track.today)
  const attention = attentionLine(track, language)
  const rowBorder = `1px solid ${token.colorBorderSecondary}`

  return (
    <Card title={title} styles={cardStyles}>
      <Flex vertical gap={12} style={{ minWidth: 0 }}>
        <Flex vertical gap={2}>
          <Text data-testid="timeline-overall">{overallLine(track, language)}</Text>
          {attention && (
            <Text type="secondary" style={small} data-testid="timeline-attention">
              {attention}
            </Text>
          )}
        </Flex>
        <div style={{ minWidth: 0 }}>
          {wide ? (
            <div style={{ display: 'grid', gridTemplateColumns: COLUMNS, columnGap: 16 }}>
              <span />
              <WeekHeader weeks={scale.weeks} today={today} dense={false} language={language} />
              <span />
            </div>
          ) : (
            <WeekHeader weeks={scale.weeks} today={today} dense language={language} />
          )}
          <ul
            role="list"
            aria-label={t('roadmap.timelineAria')}
            style={{ listStyle: 'none', margin: 0, padding: 0 }}
          >
            {rows.map((phase) => {
              const dated = !!phase.start_date && !!phase.due_date
              return wide ? (
                <li
                  key={phase.id}
                  style={{
                    display: 'grid',
                    gridTemplateColumns: COLUMNS,
                    columnGap: 16,
                    alignItems: 'center',
                    borderTop: rowBorder,
                  }}
                >
                  <Flex vertical gap={2} style={{ minWidth: 0, padding: '8px 0' }}>
                    <PhaseName phase={phase} language={language} />
                    <PhaseMeta phase={phase} withCount={false} language={language} />
                  </Flex>
                  {/* Stretched to the row, so the today line runs unbroken down the chart. */}
                  <BarCell phase={phase} scale={scale} today={today} stretch language={language} />
                  <Flex vertical gap={2} align="flex-start" style={{ padding: '8px 0' }}>
                    <PhaseTrackTag state={phase.track.state} />
                    <Text type="secondary" style={small}>
                      {countText(phase, language)}
                    </Text>
                  </Flex>
                </li>
              ) : (
                <li key={phase.id} style={{ borderTop: rowBorder, padding: '10px 0' }}>
                  <Flex vertical gap={6} style={{ minWidth: 0 }}>
                    <PhaseName phase={phase} language={language} />
                    <PhaseMeta phase={phase} withCount language={language} />
                    {/* A phase without dates has no bar: the row is just its name and state. */}
                    {dated && <BarCell phase={phase} scale={scale} today={today} language={language} />}
                  </Flex>
                </li>
              )
            })}
          </ul>
        </div>
      </Flex>
    </Card>
  )
}
