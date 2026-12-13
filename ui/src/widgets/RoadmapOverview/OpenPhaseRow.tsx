import { Flex, Grid, Tag, theme, Typography } from 'antd'
import { CalendarOutlined } from '@ant-design/icons'
import {
  OptionalTag,
  PhaseBlocks,
  PhaseDates,
  PhaseNum,
  PhaseProgress,
  PhaseReadiness,
  PhaseStatusTag,
  PhaseTitle,
  PhaseTrackTag,
  trackLine,
  type PhaseRow,
} from '@/entities/Phase'
import { getRoutePhase } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

/** Lines 2 and 3 start under the title from md: the 56px chip plus the 8px gap (UI-SPEC 3xl). */
const INDENT = 64

/**
 * One open phase (D-10, D-11, UI-SPEC Contract 2, U4, U6), three lines:
 * 1. number chip, the theme + scope link, the status tag and the Optional tag;
 * 2. (12px, wraps) the area tag, the schedule, the dates with the on-track tag (ADR 0031; only
 *    for a phase with dates), readiness and blocks;
 * 3. the ticket progress bar (at most 320px) and its count, or "No tickets yet".
 * From md lines 2-3 are indented under the title. Below md the chip and the tags take line 1 and
 * the title its own full-width line: a 100-character title next to them would get ~60px at 320px.
 * Text always wraps; this list never ellipsizes a title.
 */
export const OpenPhaseRow = ({ phase, first }: { phase: PhaseRow; first: boolean }) => {
  const { token } = theme.useToken()
  const { language } = useLanguageContext()
  const wide = !!Grid.useBreakpoint().md
  const small = { fontSize: token.fontSizeSM }
  const title = <PhaseTitle phase={phase} to={getRoutePhase(phase.num)} />
  const tags = (
    <>
      <PhaseStatusTag status={phase.status} />
      {phase.optional && <OptionalTag />}
    </>
  )
  const indent = wide ? { paddingInlineStart: INDENT } : undefined
  const planLine = trackLine(phase, language)
  return (
    <li
      style={{
        padding: '16px 0',
        borderTop: first ? undefined : `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Flex vertical gap={8}>
        {wide ? (
          <Flex gap={8} align="baseline">
            <PhaseNum num={phase.num} decorative />
            <div style={{ flex: 1, minWidth: 0 }}>{title}</div>
            {tags}
          </Flex>
        ) : (
          <>
            <Flex gap={8} align="baseline" wrap>
              <PhaseNum num={phase.num} decorative />
              {tags}
            </Flex>
            <div style={{ minWidth: 0, overflowWrap: 'anywhere' }}>{title}</div>
          </>
        )}
        <Flex wrap gap={8} align="baseline" style={{ ...small, ...indent, minWidth: 0 }}>
          <Tag style={{ marginInlineEnd: 0, flex: 'none' }}>{phase.area}</Tag>
          {phase.schedule ? (
            <Flex component="span" align="baseline" gap={4} style={{ minWidth: 0 }}>
              <CalendarOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
              <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
                {phase.schedule}
              </Text>
            </Flex>
          ) : null}
          {phase.start_date && phase.due_date ? (
            <>
              <PhaseDates phase={phase} />
              <PhaseTrackTag state={phase.track.state} />
              {planLine && (
                <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
                  {planLine}
                </Text>
              )}
            </>
          ) : null}
          <PhaseReadiness phase={phase} />
          <PhaseBlocks phase={phase} />
        </Flex>
        <div style={indent}>
          <PhaseProgress num={phase.num} progress={phase.progress} maxWidth={320} />
        </div>
      </Flex>
    </li>
  )
}
