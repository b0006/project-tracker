import type { MouseEvent } from 'react'
import { Alert, Button, Result, Skeleton, Typography, theme } from 'antd'
import { useNavigate } from 'react-router-dom'
import { useGetDocPageQuery } from '@/entities/Doc'
import { getErrorCode } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDocs } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { Markdown } from '@/shared/ui/Markdown'

const { Text, Title } = Typography

/** Answers that mean "there is no page here for you" (D-19: a hidden page is a missing one). */
const NOT_FOUND_CODES = new Set(['not_found', 'invalid_doc_path'])

interface NotFoundProps {
  /** The path the reader asked for (the URL splat), shown as code; never a request path. */
  path: string
}

/**
 * The docs 404 (UI-SPEC "Page view", D-19): a missing page, a path that fails the path rule and a
 * lead-only page read by a member all look exactly the same, so nothing tells them apart. The
 * lead's **Create this page** joins it with the editor (05-08).
 */
export const DocNotFound = ({ path }: NotFoundProps) => {
  const navigate = useNavigate()
  // A real link (open in a new tab works); a plain click navigates in the app.
  const goToDocs = (event: MouseEvent<HTMLElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return
    }
    event.preventDefault()
    navigate(getRouteDocs())
  }
  return (
    <Result
      status="404"
      title="No page here"
      subTitle={
        <>
          There's no doc at <Text code>{`/docs/${path}`}</Text>. It may have moved, or the link has
          a typo.
        </>
      }
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" href={getRouteDocs()} onClick={goToDocs}>
          Go to Docs
        </Button>
      }
    />
  )
}

interface Props {
  /** A valid doc path (`tracker/architecture`); the page checks the path rule before rendering. */
  path: string
}

/**
 * One doc page (D-16, D-17, UI-SPEC Interaction Contract 3): the body through the sanitised
 * Markdown in docs mode, so headings carry the server's section anchors as ids and `#42` stays
 * text, in a 760px reading column. Fresh on focus and on every visit: a teammate's MCP edit shows
 * when the tab regains focus.
 *
 * The title shows once (U10): a body that starts with an h1 has its title already; any other body
 * gets the page title above it in the same 24/600 h1 style, with no Copy link (it is not a
 * section) and no id. Titles render as React text, bodies only through the sanitised Markdown.
 */
export const DocView = ({ path }: Props) => {
  const { token } = theme.useToken()
  // `currentData`, not `data`: following a link to another page shows its skeleton, never the
  // page before it.
  const { currentData: page, error, isError, refetch } = useGetDocPageQuery(
    { path },
    { refetchOnFocus: true, refetchOnMountOrArgChange: true },
  )
  useDocumentTitle(page ? `${page.title} · Docs · ${APP_NAME}` : undefined)

  if (isError && NOT_FOUND_CODES.has(getErrorCode(error) ?? '')) {
    return <DocNotFound path={path} />
  }

  let content
  if (page) {
    const hasOwnTitle = page.body_md.trimStart().startsWith('# ')
    content = (
      <>
        {!hasOwnTitle && (
          <Title
            level={1}
            tabIndex={-1}
            style={{ fontSize: token.fontSizeHeading3, lineHeight: 1.3333, margin: '0 0 16px' }}
          >
            {page.title}
          </Title>
        )}
        <Markdown headingIds ticketHashRefs={false}>
          {page.body_md}
        </Markdown>
      </>
    )
  } else if (isError) {
    content = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load this page."
        description="Check your connection and try again."
        action={<Button onClick={() => void refetch()}>Reload page</Button>}
      />
    )
  } else {
    content = <Skeleton active title paragraph={{ rows: 8 }} />
  }

  return <div style={{ maxWidth: 760, minWidth: 0 }}>{content}</div>
}
