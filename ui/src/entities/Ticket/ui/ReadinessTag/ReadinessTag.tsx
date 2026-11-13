import { Fragment, type CSSProperties } from 'react'
import { Flex, Tag, theme } from 'antd'
import { CheckOutlined, HourglassOutlined, NodeIndexOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { getRouteTicket } from '@/shared/const/router'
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
 * The readiness tags (Phase 9 D-10, D-16): `Ready`, `Blocked by UL-7, UL-8` and `Blocks 3`.
 * Outlined, with an icon and sentence-case words, so `Blocked by` never reads as the filled red
 * BLOCKED status tag and color is never the only cue. `readinessView` decides which apply; this
 * only draws them. Keys and titles are React text and `Link` children, never HTML.
 */
export const ReadinessTag = ({ status, readiness, titles }: Props) => {
  const { token } = theme.useToken()
  const view = readinessView(status, readiness)
  if (isReadinessEmpty(view)) return null
  return (
    <Flex wrap gap={4} align="center">
      {view.ready && (
        <Tag variant="outlined" color="success" icon={<CheckOutlined aria-hidden />} style={TAG_STYLE}>
          Ready
        </Tag>
      )}
      {view.blockedBy.length > 0 && (
        <Tag
          variant="outlined"
          icon={<HourglassOutlined aria-hidden style={{ color: token.colorWarning }} />}
          style={TAG_STYLE}
        >
          Blocked by{' '}
          {view.blockedBy.map((key, i) => (
            <Fragment key={key}>
              {i > 0 && ', '}
              <KeyLink ticketKey={key} title={titles?.[key]} />
            </Fragment>
          ))}
        </Tag>
      )}
      {view.blocksCount > 0 && (
        <Tag
          variant="outlined"
          icon={<NodeIndexOutlined aria-hidden style={{ color: token.colorTextSecondary }} />}
          style={TAG_STYLE}
        >
          Blocks {view.blocksCount}
        </Tag>
      )}
    </Flex>
  )
}
