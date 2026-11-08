import { createContext, useContext, useMemo, type CSSProperties, type JSX, type ReactNode } from 'react'
import ReactMarkdown, { type Components, type ExtraProps, type Options } from 'react-markdown'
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

type HeadingTag = 'h1' | 'h2' | 'h3' | 'h4'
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

const headingStyles = (token: Token): Record<HeadingTag, CSSProperties> => {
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

interface MdContextValue {
  token: Token
  docs: boolean
  ticketRe: RegExp
  headingStyle: ReturnType<typeof headingStyles>
  renderHeadingLink?: (anchor: string, text: string) => ReactNode
}

// What the module-level components below read. Passing it through context (not closures built in
// render) keeps every component identity stable, so a re-render (a refetch on focus, a new
// `renderHeadingLink`) updates headings and their Copy link in place instead of remounting them,
// and focus on a heading or its button survives (WR-03).
const MdContext = createContext<MdContextValue | null>(null)

const useMd = (): MdContextValue => {
  const value = useContext(MdContext)
  if (!value) throw new Error('Markdown components render only inside <Markdown>')
  return value
}

type Props_<T extends keyof JSX.IntrinsicElements> = JSX.IntrinsicElements[T] & ExtraProps

const MdImg = ({ src, alt }: Props_<'img'>) => {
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
}

const MdLink = ({ href, children: inner }: Props_<'a'>) => {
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
}

const MdParagraph = ({ children: inner }: Props_<'p'>) => {
  const { ticketRe } = useMd()
  return (
    <p style={{ margin: '0 0 8px 0', overflowWrap: 'anywhere' }}>
      {autolinkTickets(inner, ticketRe)}
    </p>
  )
}

const MdListItem = ({ children: inner }: Props_<'li'>) => {
  const { ticketRe } = useMd()
  return <li style={{ overflowWrap: 'anywhere' }}>{autolinkTickets(inner, ticketRe)}</li>
}

const MdPre = ({ children: inner }: Props_<'pre'>) => {
  const { token, docs } = useMd()
  return (
    <pre
      style={{
        overflowX: 'auto',
        maxWidth: '100%',
        ...(docs && {
          fontFamily: token.fontFamilyCode,
          fontSize: token.fontSizeSM,
          lineHeight: 1.6667,
          background: token.colorFillTertiary,
          border: `1px solid ${token.colorBorderSecondary}`,
          borderRadius: token.borderRadiusSM,
          padding: 16,
          margin: '0 0 8px',
        }),
      }}
    >
      {inner}
    </pre>
  )
}

const MdTable = ({ children: inner }: Props_<'table'>) => {
  const { docs } = useMd()
  return (
    <div style={{ overflowX: 'auto', maxWidth: '100%', margin: '0 0 8px' }}>
      <table style={docs ? { borderCollapse: 'collapse' } : undefined}>{inner}</table>
    </div>
  )
}

const BASE_COMPONENTS: Components = {
  img: MdImg,
  a: MdLink,
  p: MdParagraph,
  li: MdListItem,
  pre: MdPre,
  table: MdTable,
}

/** A docs-mode h1-h4: the server's anchor as its id, focusable for deep links, the link slot. */
const docHeading = (Tag: HeadingTag) =>
  function DocHeading({ node, id, children: inner }: Props_<typeof Tag>) {
    const { headingStyle, renderHeadingLink } = useMd()
    return (
      <Tag id={id} tabIndex={-1} style={headingStyle[Tag]}>
        {inner}
        {id !== undefined && renderHeadingLink?.(id, node ? hastText(node) : '')}
      </Tag>
    )
  }

const cellStyle = (token: Token): CSSProperties => ({
  border: `1px solid ${token.colorBorderSecondary}`,
  padding: '4px 8px',
})

const DocTh = ({ children: inner, style }: Props_<'th'>) => {
  const { token } = useMd()
  return (
    <th
      style={{ ...style, ...cellStyle(token), background: token.colorFillTertiary, fontWeight: 600 }}
    >
      {inner}
    </th>
  )
}

const DocTd = ({ children: inner, style }: Props_<'td'>) => {
  const { token } = useMd()
  return <td style={{ ...style, ...cellStyle(token) }}>{inner}</td>
}

const DocStrong = ({ children: inner }: Props_<'strong'>) => (
  <strong style={{ fontWeight: 600 }}>{inner}</strong>
)

const DocBlockquote = ({ children: inner }: Props_<'blockquote'>) => {
  const { token } = useMd()
  return (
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

const DOCS_COMPONENTS: Components = {
  ...BASE_COMPONENTS,
  h1: docHeading('h1'),
  h2: docHeading('h2'),
  h3: docHeading('h3'),
  h4: docHeading('h4'),
  th: DocTh,
  td: DocTd,
  strong: DocStrong,
  blockquote: DocBlockquote,
}

type PluggableList = NonNullable<Options['rehypePlugins']>

const BASE_REHYPE: PluggableList = [rehypeSanitize]
const DOCS_REHYPE: PluggableList = [rehypeSanitize, rehypeHeadingIds]
const REMARK: PluggableList = [remarkGfm]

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
  const ticketRe = ticketHashRefs ? TICKET_RE : TICKET_KEY_RE
  const ctx = useMemo<MdContextValue>(
    () => ({
      token,
      docs: headingIds,
      ticketRe,
      headingStyle: headingStyles(token),
      renderHeadingLink,
    }),
    [token, headingIds, ticketRe, renderHeadingLink],
  )
  if (!children) return <span style={{ color: token.colorTextTertiary }}>—</span>

  return (
    <div className="markdown-body" style={{ lineHeight: 1.6, overflowWrap: 'anywhere' }}>
      <MdContext.Provider value={ctx}>
        <ReactMarkdown
          remarkPlugins={REMARK}
          rehypePlugins={headingIds ? DOCS_REHYPE : BASE_REHYPE}
          components={headingIds ? DOCS_COMPONENTS : BASE_COMPONENTS}
        >
          {children}
        </ReactMarkdown>
      </MdContext.Provider>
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
