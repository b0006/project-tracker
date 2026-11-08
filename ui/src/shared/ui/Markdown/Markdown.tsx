import type { CSSProperties, ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeSanitize from 'rehype-sanitize'
import { Link } from 'react-router-dom'
import { theme } from 'antd'
import { getRouteTicket } from '@/shared/const/router'
import { formatTicketKey, parseTicketRef } from '@/shared/lib/tickets/ticketKey'
import { hastText, rehypeHeadingIds } from './rehypeHeadingIds'

interface Props {
  children: string
  /** Docs mode: h1-h6 get the server's anchors as ids (set after sanitising), h1-h4 a link slot,
   * and the docs typography (headings on the four app sizes, code, tables, blockquotes). */
  headingIds?: boolean
  /** Rendered after each h1-h4's text in docs mode (the Copy link button, from a higher layer). */
  renderHeadingLink?: (anchor: string, text: string) => ReactNode
  /** `#42` autolinks to UL-42 (default). Docs mode passes false: `#` numbers are common there. */
  ticketHashRefs?: boolean
}

type Token = ReturnType<typeof theme.useToken>['token']

const HEADING_TAGS = ['h1', 'h2', 'h3', 'h4'] as const
const EXTERNAL = /^(https?:|mailto:)/i
const HTTP = /^https?:/i
const NEW_TAB = { target: '_blank', rel: 'noopener noreferrer' } as const

/**
 * The in-app path for an href, or null. A single leading `/` (never `//` or `/\`, which browsers
 * read as another host) is a path in this app; an absolute http(s) URL counts only when its
 * origin is exactly this window's origin. Everything else leaves the app (D-09, D-17, U29).
 */
const inAppPath = (href: string): string | null => {
  if (href.startsWith('/')) return href[1] === '/' || href[1] === '\\' ? null : href
  if (!HTTP.test(href)) return null
  try {
    const url = new URL(href)
    return url.origin === window.location.origin ? `${url.pathname}${url.search}${url.hash}` : null
  } catch {
    return null
  }
}

const hostOf = (href: string): string => {
  try {
    return new URL(href).host || href
  } catch {
    return href
  }
}

const headingStyles = (token: Token): Record<(typeof HEADING_TAGS)[number], CSSProperties> => {
  const base: CSSProperties = { fontWeight: 600, scrollMarginTop: 80 }
  return {
    h1: { ...base, fontSize: token.fontSizeHeading3, lineHeight: 1.3333, margin: '0 0 16px' },
    h2: {
      ...base,
      fontSize: token.fontSizeLG,
      lineHeight: 1.5,
      margin: '32px 0 8px',
      paddingBottom: 8,
      borderBottom: `1px solid ${token.colorBorderSecondary}`,
    },
    h3: { ...base, fontSize: token.fontSize, margin: '24px 0 8px' },
    h4: { ...base, fontSize: token.fontSize, margin: '16px 0 8px', color: token.colorTextSecondary },
  }
}

/**
 * Renders markdown, sanitised by rehype-sanitize (no raw HTML). Autolinks `UL-42`, `ul-42` and
 * (unless `ticketHashRefs` is false) `#42` ticket refs to their detail pages. Links to this app
 * open in the same tab as router links, other http(s) and mailto links in a new tab; external
 * images render as links because the CSP allows only same-origin images. Wide code blocks and
 * tables scroll inside their own box.
 */
export const Markdown = ({
  children,
  headingIds = false,
  renderHeadingLink,
  ticketHashRefs = true,
}: Props) => {
  const { token } = theme.useToken()
  if (!children) return <span style={{ color: token.colorTextTertiary }}>—</span>

  const ticketRe = ticketHashRefs ? TICKET_RE : TICKET_KEY_RE
  const cellBorder = `1px solid ${token.colorBorderSecondary}`

  const components: Components = {
    img: ({ src, alt }) => {
      const url = typeof src === 'string' ? src : ''
      if (url && inAppPath(url) !== null) {
        return <img src={url} alt={alt ?? ''} style={{ maxWidth: '100%', borderRadius: 4 }} />
      }
      if (url && HTTP.test(url)) {
        return (
          <a href={url} {...NEW_TAB}>
            Image: {alt || hostOf(url)}
          </a>
        )
      }
      return alt ? <>{alt}</> : null
    },
    a: ({ href, children: inner }) => {
      if (!href) return <>{inner}</>
      const path = inAppPath(href)
      if (path !== null) return <Link to={path}>{inner}</Link>
      if (href.startsWith('#')) return <a href={href}>{inner}</a>
      if (EXTERNAL.test(href)) {
        return (
          <a href={href} {...NEW_TAB}>
            {inner}
          </a>
        )
      }
      return <>{inner}</>
    },
    p: ({ children: inner }) => (
      <p style={{ margin: '0 0 8px 0', overflowWrap: 'anywhere' }}>
        {autolinkTickets(inner, ticketRe)}
      </p>
    ),
    li: ({ children: inner }) => (
      <li style={{ overflowWrap: 'anywhere' }}>{autolinkTickets(inner, ticketRe)}</li>
    ),
    pre: ({ children: inner }) => (
      <pre
        style={{
          overflowX: 'auto',
          maxWidth: '100%',
          ...(headingIds && {
            fontFamily: token.fontFamilyCode,
            fontSize: token.fontSizeSM,
            lineHeight: 1.6667,
            background: token.colorFillTertiary,
            border: cellBorder,
            borderRadius: token.borderRadiusSM,
            padding: 16,
            margin: '0 0 8px',
          }),
        }}
      >
        {inner}
      </pre>
    ),
    table: ({ children: inner }) => (
      <div style={{ overflowX: 'auto', maxWidth: '100%', margin: '0 0 8px' }}>
        <table style={headingIds ? { borderCollapse: 'collapse' } : undefined}>{inner}</table>
      </div>
    ),
  }

  if (headingIds) {
    const styles = headingStyles(token)
    for (const Tag of HEADING_TAGS) {
      components[Tag] = ({ node, id, children: inner }) => (
        <Tag id={id} tabIndex={-1} style={styles[Tag]}>
          {inner}
          {id !== undefined && renderHeadingLink?.(id, node ? hastText(node) : '')}
        </Tag>
      )
    }
    const cell: CSSProperties = { border: cellBorder, padding: '4px 8px' }
    components.th = ({ children: inner, style }) => (
      <th style={{ ...style, ...cell, background: token.colorFillTertiary, fontWeight: 600 }}>
        {inner}
      </th>
    )
    components.td = ({ children: inner, style }) => <td style={{ ...style, ...cell }}>{inner}</td>
    components.strong = ({ children: inner }) => <strong style={{ fontWeight: 600 }}>{inner}</strong>
    components.blockquote = ({ children: inner }) => (
      <blockquote
        style={{
          margin: '0 0 8px',
          padding: '0 0 0 12px',
          borderLeft: `4px solid ${token.colorBorder}`,
          color: token.colorTextSecondary,
        }}
      >
        {inner}
      </blockquote>
    )
  }

  return (
    <div className="markdown-body" style={{ lineHeight: 1.6, overflowWrap: 'anywhere' }}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={headingIds ? [rehypeSanitize, rehypeHeadingIds] : [rehypeSanitize]}
        components={components}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}

/**
 * Walks the React children produced by react-markdown and, in any string leaf,
 * replaces tokens like `#42` or `ul-42` with <Link to="/tickets/UL-42">UL-42</Link> (D-27).
 */
function autolinkTickets(children: React.ReactNode, re: RegExp): React.ReactNode {
  if (typeof children === 'string') return replaceTicketRefs(children, re)
  if (Array.isArray(children)) return children.map((c, i) => (
    <span key={i}>{typeof c === 'string' ? replaceTicketRefs(c, re) : c}</span>
  ))
  return children
}

// A standalone `UL-n` or `#n`: no letter, digit, `_`, `#` or `-` right before it (so `abc#42` and
// `XUL-42` stay text) and no word character right after it (so `UL-42x` stays text). The number
// must also pass parseTicketRef, so `#0` and over-long ids are not links.
const TICKET_RE = /(?<![\w#-])(?:UL-|#)([0-9]+)(?!\w)/gi
// Docs mode (`ticketHashRefs` false): only the unambiguous `UL-n` form (UI-SPEC U21).
const TICKET_KEY_RE = /(?<![\w#-])UL-([0-9]+)(?!\w)/gi

function replaceTicketRefs(text: string, re: RegExp): React.ReactNode {
  const parts: React.ReactNode[] = []
  let last = 0
  for (const m of text.matchAll(re)) {
    const idx = m.index ?? 0
    const id = parseTicketRef(m[1])
    if (id === null) continue
    if (idx > last) parts.push(text.slice(last, idx))
    parts.push(
      <Link key={`${idx}-${id}`} to={getRouteTicket(id)}>
        {formatTicketKey(id)}
      </Link>
    )
    last = idx + m[0].length
  }
  if (last < text.length) parts.push(text.slice(last))
  return parts
}
