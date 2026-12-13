import { Fragment, type CSSProperties } from 'react'
import { Flex, Tag, theme, Tooltip } from 'antd'
import { CheckOutlined, HourglassOutlined, NodeIndexOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { TicketReadiness } from '../../model/types'
import { isReadinessEmpty, readinessView } from '../../lib/readiness'

interface Props {
  /** The ticket's own status: a closed ticket shows nothing, a started one never reads Ready. */
  status: string
  /** The row's readiness; absent (an old cached row) renders nothing. */
  readiness?: TicketReadiness | null
  /** The ticket card: list every open key. Otherwise (tables, graph cards) the first 3 and `+n`. */
  full?: boolean
  /** Titles by key, when known (the ticket card), for each key link's accessible name. */
  titles?: Record<string, string>
}

// The tag wraps between keys inside its cell or card, never past it (UI-SPEC Contract 2).
const TAG_STYLE: CSSProperties = { whiteSpace: 'normal', maxWidth: '100%', marginInlineEnd: 0 }
// A key never breaks mid-token; its neighbours wrap instead (G-02-13).
const KEY_STYLE: CSSProperties = { whiteSpace: 'nowrap' }

// Tables and graph cards show this many keys, then `+n` (UI-SPEC zero-one-many).
const SHOWN_KEYS = 3

const KeyLink = ({ ticketKey, title }: { ticketKey: string; title?: string }) => (
  <Link
    to={getRouteTicket(ticketKey)}
    style={KEY_STYLE}
    aria-label={title ? `${ticketKey}: ${title}` : undefined}
  >
    {ticketKey}
  </Link>
)

/**
 * `+2`: focusable, its Tooltip opens on hover and on focus, and its label lists the hidden keys,
 * so nothing is hover-only (UI-SPEC Contract 8).
 */
const MoreKeys = ({ keys }: { keys: string[] }) => {
  const { t } = useLanguageContext()
  const list = keys.join(', ')
  return (
    <Tooltip title={list} trigger={['hover', 'focus']}>
      <span tabIndex={0} aria-label={t('ticket.moreKeys', { count: keys.length, list })} style={KEY_STYLE}>
        +{keys.length}
      </span>
    </Tooltip>
  )
}

/**
 * The readiness tags (Phase 9 D-10, D-16): `Ready`, `Blocked by UL-7, UL-8` and `Blocks 3`.
 * Outlined, with an icon and sentence-case words, so `Blocked by` never reads as the filled red
 * BLOCKED status tag and color is never the only cue. `readinessView` decides which apply; this
 * only draws them. Keys and titles are React text and `Link` children, never HTML.
 */
export const ReadinessTag = ({ status, readiness, full = false, titles }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const view = readinessView(status, readiness)
  if (isReadinessEmpty(view)) return null
  const shown = full ? view.blockedBy : view.blockedBy.slice(0, SHOWN_KEYS)
  const hidden = full ? [] : view.blockedBy.slice(SHOWN_KEYS)
  return (
    <Flex wrap gap={4} align="center">
      {view.ready && (
        <Tag variant="outlined" color="success" icon={<CheckOutlined aria-hidden />} style={TAG_STYLE}>
          {t('ticket.ready')}
        </Tag>
      )}
      {view.blockedBy.length > 0 && (
        <Tag
          variant="outlined"
          icon={<HourglassOutlined aria-hidden style={{ color: token.colorWarning }} />}
          style={TAG_STYLE}
        >
          {t('ticket.blockedBy')}{' '}
          {shown.map((key, i) => (
            <Fragment key={key}>
              {i > 0 && ', '}
              <KeyLink ticketKey={key} title={titles?.[key]} />
            </Fragment>
          ))}
          {hidden.length > 0 && (
            <>
              {' '}
              <MoreKeys keys={hidden} />
            </>
          )}
        </Tag>
      )}
      {view.blocksCount > 0 && (
        <Tag
          variant="outlined"
          icon={<NodeIndexOutlined aria-hidden style={{ color: token.colorTextSecondary }} />}
          style={TAG_STYLE}
        >
          {t('ticket.blocksCount', { count: view.blocksCount })}
        </Tag>
      )}
    </Flex>
  )
}
