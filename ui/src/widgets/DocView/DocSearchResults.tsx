import type { CSSProperties } from 'react'
import { Alert, Button, Flex, Skeleton, Typography, theme } from 'antd'
import { Link } from 'react-router-dom'
import { LeadOnlyTag, useSearchDocsQuery, type DocSearchHit } from '@/entities/Doc'
import { getRouteDoc } from '@/shared/const/router'
import { counted } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Paragraph, Text, Title } = Typography

/** The server's page size; a full page means there may be more (UI-SPEC "Search"). */
export const DOC_SEARCH_LIMIT = 20
/** Fewer characters (after trimming) send nothing (D-10). */
export const DOC_SEARCH_MIN = 2

// FTS5 snippet() delimiters (05-06): a match sits between START and END. Section text never holds
// them (C0 controls are stripped when sections are built), so they can only come from snippet().
const START = '\u0002'
const END = '\u0003'

interface SnippetPart {
  text: string
  marked: boolean
}

const stripMarks = (s: string) => s.split(START).join('').split(END).join('')

/** A snippet as plain and marked text parts; never parsed as HTML (UI-SPEC U8, T-05-25). A stray
 * or unbalanced delimiter is dropped, never shown. */
const splitSnippet = (snippet: string): SnippetPart[] => {
  const parts: SnippetPart[] = []
  const push = (text: string, marked: boolean) => {
    const clean = stripMarks(text)
    if (clean) parts.push({ text: clean, marked })
  }
  const [head, ...rest] = snippet.split(START)
  push(head, false)
  for (const chunk of rest) {
    const end = chunk.indexOf(END)
    if (end === -1) {
      push(chunk, true)
    } else {
      push(chunk.slice(0, end), true)
      push(chunk.slice(end + 1), false)
    }
  }
  return parts
}

const ONE_LINE: CSSProperties = {
  display: 'block',
  maxWidth: '100%',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

const ResultRow = ({ hit }: { hit: DocSearchHit }) => {
  const { token } = theme.useToken()
  // A hit before the first heading links to the page itself and reads as the page title.
  const label = hit.anchor ? hit.heading : hit.page_title
  return (
    <Flex vertical style={{ padding: '8px 0', minWidth: 0 }} data-testid="doc-search-hit">
      <Flex align="center" gap={8} style={{ minWidth: 0 }}>
        <Link
          to={getRouteDoc(hit.path, hit.anchor || undefined)}
          title={label}
          style={{ ...ONE_LINE, minWidth: 0 }}
        >
          {label}
        </Link>
        {hit.visibility === 'lead' && <LeadOnlyTag />}
      </Flex>
      <Text type="secondary" style={{ fontSize: token.fontSizeSM, ...ONE_LINE }}>
        {hit.page_title} · <Text code>{`/docs/${hit.path}`}</Text>
      </Text>
      <div
        style={{
          color: token.colorTextSecondary,
          display: '-webkit-box',
          WebkitLineClamp: 2,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden',
          overflowWrap: 'anywhere',
        }}
      >
        {splitSnippet(hit.snippet).map((part, i) =>
          part.marked ? (
            <mark
              key={i}
              style={{ background: token.colorWarningBg, color: 'inherit', padding: 0 }}
            >
              {part.text}
            </mark>
          ) : (
            <span key={i}>{part.text}</span>
          ),
        )}
      </div>
    </Flex>
  )
}

interface Props {
  /** The query from the URL (`/docs?q=`). */
  q: string
}

/**
 * Docs search results in the content column (D-10, UI-SPEC "Search", Contract 7): section hits
 * from pages the reader may see, each a deep link to its heading, with the matches highlighted.
 * The count line is a polite live region, so a finished search is announced once.
 */
export const DocSearchResults = ({ q }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const query = q.trim()
  const tooShort = query.length < DOC_SEARCH_MIN
  // `currentData`: a new query shows its skeleton, never the previous query's rows.
  const { currentData, isError, refetch } = useSearchDocsQuery(
    { q: query, limit: DOC_SEARCH_LIMIT },
    { skip: tooShort },
  )
  const small: CSSProperties = { fontSize: token.fontSizeSM }
  const hits = currentData?.hits
  const empty = hits !== undefined && hits.length === 0

  let body
  if (tooShort) {
    body = (
      <Text type="secondary" style={small}>
        {t('docs.searchTooShort')}
      </Text>
    )
  } else if (hits) {
    body = empty ? (
      <Paragraph type="secondary">{t('docs.noResults')}</Paragraph>
    ) : (
      <>
        <Flex vertical gap={8}>
          {hits.map((hit) => (
            <ResultRow key={`${hit.path}#${hit.anchor}`} hit={hit} />
          ))}
        </Flex>
        {hits.length >= DOC_SEARCH_LIMIT && (
          <Text type="secondary" style={{ ...small, display: 'block', marginTop: 8 }}>
            {t('docs.firstTwenty')}
          </Text>
        )}
      </>
    )
  } else if (isError) {
    body = (
      <Alert
        type="error"
        showIcon
        title={t('docs.searchFailed')}
        action={<Button onClick={() => void refetch()}>{t('docs.searchAgain')}</Button>}
      />
    )
  } else {
    body = <Skeleton active paragraph={{ rows: 3 }} />
  }

  return (
    <div style={{ maxWidth: 760, minWidth: 0 }} data-testid="doc-search-results">
      <Title level={5} style={{ margin: 0, overflowWrap: 'anywhere' }}>
        {empty
          ? t('docs.noSectionsMatch', { query })
          : t('docs.resultsFor', { query })}
      </Title>
      <Text
        type="secondary"
        aria-live="polite"
        style={{ ...small, display: 'block', marginBottom: 8 }}
      >
        {hits && !empty
          ? counted(hits.length, language, {
              one: 'section',
              ruOne: 'раздел',
              ruFew: 'раздела',
              ruMany: 'разделов',
            })
          : ''}
      </Text>
      {body}
    </div>
  )
}
