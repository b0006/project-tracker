import { useState, type ReactNode } from 'react'
import {
  Breadcrumb,
  Button,
  Card,
  Col,
  Flex,
  Grid,
  Row,
  Skeleton,
  Tag,
  theme,
  Typography,
} from 'antd'
import { CalendarOutlined, EditOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  isBacklogNum,
  OptionalTag,
  PhaseNum,
  PhaseDates,
  PhaseProgress,
  PhaseTrackTag,
  trackLine,
  PhaseReadiness,
  PhaseStatusTag,
  sortByNum,
  type PhaseDetail as PhaseDetailData,
  type PhaseLinkRef,
} from '@/entities/Phase'
import { DeletePhaseAction, PhaseEditor, PhaseStatusSelect } from '@/features/EditPhase'
import { getRouteBoard, getRoutePhase, getRouteRoadmap } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'

const { Title, Text } = Typography

/** The board filtered to one label; encoded, so a label can never add query parameters. */
const boardForLabel = (label: string) => `${getRouteBoard()}?label=${encodeURIComponent(label)}`

/**
 * `Roadmap › Phase 5`, or `Roadmap › Backlog › 999.4` for a 999.x phase (UI-SPEC "Phase detail").
 * Built from the number alone, so the loading state shows it before the phase arrives.
 */
export const PhaseBreadcrumb = ({ num }: { num: string }) => {
  const { t } = useLanguageContext()
  return (
    <Breadcrumb
      items={[
        { title: <Link to={getRouteRoadmap()}>{t('nav.roadmap')}</Link> },
        ...(isBacklogNum(num)
          ? [{ title: t('nav.backlog') }, { title: num }]
          : [{ title: t('phase.crumbPhase', { num }) }]),
      ]}
    />
  )
}

/** The detail loading state: the breadcrumb stays, a title and 6 rows below it (UI-SPEC "Loading"). */
export const PhaseDetailSkeleton = ({ num }: { num: string }) => (
  <Flex vertical gap={16}>
    <PhaseBreadcrumb num={num} />
    <Skeleton active title paragraph={{ rows: 6 }} />
  </Flex>
)

/** Card body padding 16 below `md`, AntD's 24 from `md` (UI-SPEC Component Inventory). */
const useCardStyles = () => {
  const screens = Grid.useBreakpoint()
  return screens.md ? undefined : { body: { padding: 16 } }
}

const EmptyLine = ({ children }: { children: ReactNode }) => <Text type="secondary">{children}</Text>

/** One Depends on / Blocks row: number chip, the title as a one-line link, the status tag. */
const DepRow = ({ dep }: { dep: PhaseLinkRef }) => {
  const { t } = useLanguageContext()
  return (
    <li>
      <Flex gap={8} align="center" style={{ minWidth: 0 }}>
        <PhaseNum num={dep.num} decorative />
        <Link
          to={getRoutePhase(dep.num)}
          title={dep.title}
          aria-label={t('phase.titleAria', { num: dep.num, title: dep.title })}
          style={{
            flex: 1,
            minWidth: 0,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
          }}
        >
          {dep.title}
        </Link>
        <PhaseStatusTag status={dep.status} />
      </Flex>
    </li>
  )
}

const DepGroup = ({
  label,
  deps,
  empty,
}: {
  label: string
  deps: PhaseLinkRef[]
  empty: string
}) => {
  const { token } = theme.useToken()
  return (
    <Flex vertical gap={8}>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
        {label}
      </Text>
      {deps.length === 0 ? (
        <EmptyLine>{empty}</EmptyLine>
      ) : (
        <ul
          role="list"
          aria-label={label}
          style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: 8 }}
        >
          {sortByNum(deps).map((dep) => (
            <DepRow key={dep.num} dep={dep} />
          ))}
        </ul>
      )}
    </Flex>
  )
}

interface Props {
  phase: PhaseDetailData
  /** The lead's status Select, Edit phase, More menu and "Add … in Edit phase." hints; members
   * get none of them, absent rather than disabled (D-12, U26). The server refuses member writes
   * anyway. */
  isLead: boolean
  /** The phase's tickets table, composed by the page (widget → widget imports are not allowed). */
  ticketsSlot: ReactNode
}

/**
 * One phase (D-11, UI-SPEC Contract 3, U12): the header (breadcrumb, `num · theme`, scope line,
 * meta row, progress), then Goal and Success criteria on the left and Dependencies and Notes on
 * the right from `lg`, then the Tickets card at full width. Goal and notes render only through
 * the sanitised `Markdown`; titles, scopes and criteria are React text (UI-SPEC "Untrusted text").
 */
export const PhaseDetail = ({ phase, isLead, ticketsSlot }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const cardStyles = useCardStyles()
  const backlog = isBacklogNum(phase.num)
  const heading = `${phase.num} · ${!backlog && phase.theme ? phase.theme : phase.title}`
  const small = { fontSize: token.fontSizeSM }
  const goal = phase.goal.trim()
  const notes = phase.notes_md?.trim() ?? ''
  const ticketCount = phase.tickets.length
  const planLine = trackLine(phase, language)
  const [editing, setEditing] = useState(false)

  return (
    <Flex vertical gap={24} style={{ minWidth: 0 }}>
      <Flex vertical gap={8} style={{ minWidth: 0 }}>
        <PhaseBreadcrumb num={phase.num} />
        <Title level={3} style={{ margin: 0, overflowWrap: 'anywhere' }}>
          {heading}
        </Title>
        {!backlog && phase.scope.length > 0 && (
          <Text type="secondary" style={{ overflowWrap: 'anywhere' }} data-testid="phase-scope">
            {phase.scope.join(', ')}
          </Text>
        )}
        <Flex wrap gap={8} align="center" style={{ minWidth: 0 }}>
          {/* A 999.x phase is always To do (D-03): the tag, never a Select, even for a lead. */}
          {isLead && !backlog ? (
            <PhaseStatusSelect phase={phase} />
          ) : (
            <PhaseStatusTag status={phase.status} />
          )}
          <Tag style={{ marginInlineEnd: 0 }}>{phase.area}</Tag>
          {phase.optional && <OptionalTag />}
          {phase.schedule && (
            <Flex component="span" align="baseline" gap={4} style={{ minWidth: 0 }}>
              <CalendarOutlined aria-hidden style={{ ...small, color: token.colorTextSecondary }} />
              <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
                {phase.schedule}
              </Text>
            </Flex>
          )}
          {phase.start_date && phase.due_date && (
            <>
              <PhaseDates phase={phase} />
              {/* A closed phase already says Done in its status. */}
              {phase.track.state !== 'done' && <PhaseTrackTag state={phase.track.state} />}
              {planLine && (
                <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
                  {planLine}
                </Text>
              )}
            </>
          )}
          {phase.spec_labels.map((label) => (
            <Link
              key={label}
              to={boardForLabel(label)}
              aria-label={t('phase.boardFilterAria', { label })}
            >
              <Tag style={{ marginInlineEnd: 0 }}>{label}</Tag>
            </Link>
          ))}
          {isLead && (
            <Flex
              gap={8}
              wrap
              style={screens.md ? { marginInlineStart: 'auto' } : { width: '100%' }}
              data-testid="phase-lead-actions"
            >
              <Button icon={<EditOutlined aria-hidden />} onClick={() => setEditing(true)}>
                {t('phase.edit')}
              </Button>
              <DeletePhaseAction phase={phase} />
            </Flex>
          )}
        </Flex>
        <div style={{ marginTop: 8, minWidth: 0 }}>
          <PhaseProgress num={phase.num} progress={phase.progress} showOpen />
        </div>
      </Flex>

      <Row gutter={[24, 16]}>
        <Col xs={24} lg={16} style={{ minWidth: 0 }}>
          <Flex vertical gap={16}>
            <Card title={t('phase.goal')} styles={cardStyles}>
              {goal ? (
                <Markdown>{phase.goal}</Markdown>
              ) : (
                <EmptyLine>{isLead ? t('phase.goalEmptyLead') : t('phase.goalEmpty')}</EmptyLine>
              )}
            </Card>
            <Card title={t('phase.successCriteria')} styles={cardStyles}>
              {phase.success_criteria.length > 0 ? (
                <ol
                  style={{
                    margin: 0,
                    paddingInlineStart: 24,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 8,
                  }}
                >
                  {phase.success_criteria.map((item, i) => (
                    <li key={i} style={{ overflowWrap: 'anywhere' }}>
                      {item}
                    </li>
                  ))}
                </ol>
              ) : (
                <EmptyLine>
                  {isLead ? t('phase.criteriaEmptyLead') : t('phase.criteriaEmpty')}
                </EmptyLine>
              )}
            </Card>
          </Flex>
        </Col>
        <Col xs={24} lg={8} style={{ minWidth: 0 }}>
          <Flex vertical gap={16}>
            <Card title={t('ticketDeps.title')} styles={cardStyles}>
              <Flex vertical gap={16}>
                <PhaseReadiness phase={phase} />
                <DepGroup
                  label={t('phase.dependsOn')}
                  deps={phase.depends_on}
                  empty={t('phase.dependsEmpty')}
                />
                <DepGroup
                  label={t('ticketDeps.blocks')}
                  deps={phase.blocks}
                  empty={t('phase.blocksEmpty')}
                />
              </Flex>
            </Card>
            {notes && (
              <Card
                title={backlog ? t('phase.whyDeferred') : t('phase.notes')}
                styles={cardStyles}
              >
                <Markdown>{notes}</Markdown>
              </Card>
            )}
          </Flex>
        </Col>
      </Row>

      <Card
        title={
          <span>
            {t('phase.ticketsCard')}{' '}
            <Text type="secondary" style={{ fontWeight: 400 }}>
              {ticketCount}
            </Text>
          </span>
        }
        styles={cardStyles}
        style={{ minWidth: 0 }}
      >
        {ticketCount === 0 ? (
          <EmptyLine>{t('phase.noTicketsInPhase')}</EmptyLine>
        ) : (
          ticketsSlot
        )}
      </Card>
      {isLead && (
        <PhaseEditor mode="edit" phase={phase} open={editing} onClose={() => setEditing(false)} />
      )}
    </Flex>
  )
}
