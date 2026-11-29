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
const countText = (p: PhaseRow) =>
  p.progress.total === 0 ? 'No tickets yet' : `${p.progress.done} / ${p.progress.total} done`

/** What a screen reader hears for one bar. */
const barLabel = (p: PhaseRow) => {
  const dates = p.start_date && p.due_date ? formatPhaseDates(p.start_date, p.due_date) : 'no dates'
  const count =
    p.progress.total === 0
      ? 'no tickets yet'
      : `${p.progress.done} of ${p.progress.total} tickets done`
  return `Phase ${p.num}: ${dates}, ${count}, ${trackWord(p.track.state)}`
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
}: {
  weeks: TimelineWeek[]
  today: number | null
  dense: boolean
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
          Today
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
}: {
  phase: PhaseRow
  scale: TimelineScale
  today: number | null
  /** Fill the grid row's height (from md) instead of a fixed one. */
  stretch?: boolean
}) => {
  const { token } = theme.useToken()
  const fill = useFill()
  const grid = useWeekGrid(scale.weeks.length)
  const span =
    phase.start_date && phase.due_date ? barSpan(scale, phase.start_date, phase.due_date) : null
  const closed = phase.track.state === 'done'
  const { done, total } = phase.progress
  const share = closed ? 100 : total > 0 ? Math.min(100, (done / total) * 100) : 0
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
          aria-label={barLabel(phase)}
          title={barLabel(phase)}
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
const PhaseName = ({ phase }: { phase: PhaseRow }) => {
  const { token } = theme.useToken()
  return (
    <Flex gap={8} align="baseline" style={{ minWidth: 0 }}>
      <PhaseNum num={phase.num} decorative />
      <Link
        to={getRoutePhase(phase.num)}
        className="phase-title-link"
        aria-label={`Phase ${phase.num}: ${phase.title}`}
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
const PhaseMeta = ({ phase, withCount }: { phase: PhaseRow; withCount: boolean }) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  const line = trackLine(phase)
  const dates =
    phase.start_date && phase.due_date ? formatPhaseDates(phase.start_date, phase.due_date) : null
  const text = [dates, withCount ? countText(phase) : null, line]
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
  const wide = !!Grid.useBreakpoint().md
  const rows = sortByNum(phases)
  const scale = buildScale(rows, track.today)
  const small = { fontSize: token.fontSizeSM }
  const cardStyles = wide ? undefined : { body: { padding: 16 } }
  const title = (
    <Flex gap={8} align="center" wrap>
      <span>Timeline</span>
      {scale && <PhaseTrackTag state={track.state} />}
    </Flex>
  )

  if (!scale) {
    return (
      <Card title={title} styles={cardStyles}>
        <Text type="secondary">
          No phase has dates yet.
          {isLead
            ? ' Open a phase, choose Edit phase and set its start and due dates to see it here.'
            : ' Your lead sets them; the timeline appears here then.'}
        </Text>
      </Card>
    )
  }

  const today = todayOffset(scale, track.today)
  const attention = attentionLine(track)
  const rowBorder = `1px solid ${token.colorBorderSecondary}`

  return (
    <Card title={title} styles={cardStyles}>
      <Flex vertical gap={12} style={{ minWidth: 0 }}>
        <Flex vertical gap={2}>
          <Text data-testid="timeline-overall">{overallLine(track)}</Text>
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
              <WeekHeader weeks={scale.weeks} today={today} dense={false} />
              <span />
            </div>
          ) : (
            <WeekHeader weeks={scale.weeks} today={today} dense />
          )}
          <ul
            role="list"
            aria-label="Roadmap timeline"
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
                    <PhaseName phase={phase} />
                    <PhaseMeta phase={phase} withCount={false} />
                  </Flex>
                  {/* Stretched to the row, so the today line runs unbroken down the chart. */}
                  <BarCell phase={phase} scale={scale} today={today} stretch />
                  <Flex vertical gap={2} align="flex-start" style={{ padding: '8px 0' }}>
                    <PhaseTrackTag state={phase.track.state} />
                    <Text type="secondary" style={small}>
                      {countText(phase)}
                    </Text>
                  </Flex>
                </li>
              ) : (
                <li key={phase.id} style={{ borderTop: rowBorder, padding: '10px 0' }}>
                  <Flex vertical gap={6} style={{ minWidth: 0 }}>
                    <PhaseName phase={phase} />
                    <PhaseMeta phase={phase} withCount />
                    {/* A phase without dates has no bar: the row is just its name and state. */}
                    {dated && <BarCell phase={phase} scale={scale} today={today} />}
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
