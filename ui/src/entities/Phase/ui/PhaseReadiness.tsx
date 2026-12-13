import { Fragment } from 'react'
import { Flex, theme, Tooltip, Typography } from 'antd'
import { CheckOutlined, HourglassOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { getRoutePhase } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { PhaseLinkRef, PhaseRow } from '../model/types'
import { sortByNum } from '../lib/phaseNum'
import { phaseStatusWord } from '../lib/statusWord'

const { Text } = Typography

/**
 * A dependency number as a link to its phase (UI-SPEC U9): the text is just the number, and the
 * full title and status are one hover or focus away (`title`, Tooltip) and in the accessible name.
 * Titles stay React text (UI-SPEC "Untrusted text").
 */
export const PhaseDepLink = ({ dep }: { dep: PhaseLinkRef }) => {
  const { language, t } = useLanguageContext()
  const word = phaseStatusWord(dep.status, language)
  const hint = `${dep.num} · ${dep.title} · ${word}`
  return (
    <Tooltip title={hint}>
      <Link
        to={getRoutePhase(dep.num)}
        title={hint}
        aria-label={t('phase.depAria', { num: dep.num, title: dep.title, status: word })}
      >
        {dep.num}
      </Link>
    </Tooltip>
  )
}

/** `3, 4` with every number a link, in number order. */
const DepLinks = ({ deps }: { deps: PhaseLinkRef[] }) => (
  <>
    {sortByNum(deps).map((dep, i) => (
      <Fragment key={dep.num}>
        {i > 0 && ', '}
        <PhaseDepLink dep={dep} />
      </Fragment>
    ))}
  </>
)

type ReadinessPhase = Pick<PhaseRow, 'status' | 'depends_on'>

/**
 * Whether a phase can start (D-10, UI-SPEC U8). Only the dependencies that are not Done are
 * listed: `Waiting on 3, 4`. A TODO phase with none left reads `Ready`; an IN_PROGRESS phase with
 * none left reads nothing (it already started), and a Done phase never shows a line.
 */
export const PhaseReadiness = ({ phase }: { phase: ReadinessPhase }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  if (phase.status === 'DONE') return null
  const waiting = phase.depends_on.filter((dep) => dep.status !== 'DONE')
  const small = { fontSize: token.fontSizeSM }
  if (waiting.length > 0) {
    return (
      <Flex component="span" align="baseline" gap={4} style={{ minWidth: 0 }}>
        <HourglassOutlined aria-hidden style={{ color: token.colorTextSecondary, ...small }} />
        <Text type="secondary" style={{ ...small, overflowWrap: 'anywhere' }}>
          {t('phase.waitingOn')} <DepLinks deps={waiting} />
        </Text>
      </Flex>
    )
  }
  if (phase.status !== 'TODO') return null
  return (
    <Flex component="span" align="baseline" gap={4}>
      <CheckOutlined aria-hidden style={{ color: token.colorSuccess, ...small }} />
      <Text style={small}>{t('ticket.ready')}</Text>
    </Flex>
  )
}

/** `Blocks 6, 7, 8`: every phase that depends on this one, in number order; nothing when none. */
export const PhaseBlocks = ({ phase }: { phase: Pick<PhaseRow, 'blocks'> }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  if (phase.blocks.length === 0) return null
  return (
    <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
      {t('ticketDeps.blocks')} <DepLinks deps={phase.blocks} />
    </Text>
  )
}
