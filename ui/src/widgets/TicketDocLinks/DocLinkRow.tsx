import { Flex, Tooltip, Typography, theme } from 'antd'
import { ExclamationCircleOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import type { TicketDocLink } from '@/entities/Ticket'
import { getRouteDoc } from '@/shared/const/router'

const { Text } = Typography

interface Props {
  link: TicketDocLink
}

const MISSING_TOOLTIP =
  "This link points to a doc that isn't there anymore. It may have been renamed. Edit the link in the description or comment."

const ELLIPSIS = {
  display: 'block',
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
} as const

/**
 * One row of the ticket Docs card (UI-SPEC "Ticket page Docs card", U28). An existing section is
 * "{page} › {section}", an existing page its title, both one router link into the Docs section.
 * A missing target (`exists: false`: gone, renamed, or a page hidden from the reader, D-19) names
 * the stale `/docs/…` path with a warning icon and "Missing section" (the page is still there) or
 * "Missing page", and stays a link, so the doc page shows its notice or its 404. Titles, headings
 * and paths are React text, never markup.
 */
export const DocLinkRow = ({ link }: Props) => {
  const { token } = theme.useToken()
  const anchor = link.anchor ?? undefined
  const to = getRouteDoc(link.path, anchor)

  if (!link.exists) {
    const shown = `/docs/${link.path}${anchor ? `#${anchor}` : ''}`
    return (
      // Hover and focus: the explanation is reachable by keyboard too (as on RepoTag).
      <Tooltip title={MISSING_TOOLTIP} trigger={['hover', 'focus']}>
        <Link to={to} style={{ display: 'block', minWidth: 0 }}>
          <Flex align="center" gap={8} wrap style={{ minWidth: 0 }}>
            <ExclamationCircleOutlined aria-hidden style={{ color: token.colorWarning }} />
            <Text code type="secondary" title={shown} style={{ ...ELLIPSIS, maxWidth: '100%' }}>
              {shown}
            </Text>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {link.page_title ? 'Missing section' : 'Missing page'}
            </Text>
          </Flex>
        </Link>
      </Tooltip>
    )
  }

  const text = anchor
    ? `${link.page_title ?? ''} › ${link.section_heading ?? ''}`
    : (link.page_title ?? '')
  return (
    <Link to={to} title={text} style={ELLIPSIS}>
      {text}
    </Link>
  )
}
