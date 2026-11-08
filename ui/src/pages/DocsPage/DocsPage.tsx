import { useId, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Button, Drawer, Flex, Grid, Input, Typography, theme } from 'antd'
import { FolderOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useListDocTreeQuery } from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { DocsTree } from '@/widgets/DocsTree'
import { DOC_SEARCH_MIN, DocNotFound, DocSearchResults, DocView } from '@/widgets/DocView'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDocs } from '@/shared/const/router'
import { isValidDocPath } from '@/shared/lib/docAnchor'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Title, Paragraph, Text } = Typography

/** Sticky columns sit under the fixed header plus the content padding (UI-SPEC Spacing). */
const TREE_COLUMN_TOP = 88
const TREE_COLUMN_WIDTH = 240

/** The "No product pages" line (UI-SPEC "Docs landing"); the lead's New page joins in 05-08. */
const NoProductPages = () => {
  const isLead = useSelector(selectIsLead)
  return (
    <Text type="secondary">
      {isLead
        ? 'No product architecture pages yet.'
        : 'No product architecture pages yet. Your lead adds them as the product spec takes shape.'}
    </Text>
  )
}

/** `/docs`: the title, the intro and the tree as the body (no tree column, U4). */
const DocsLanding = () => {
  // The same cached query as the tree's own; only read here for the "no product pages" line.
  const { data } = useListDocTreeQuery()
  useDocumentTitle(`Docs · ${APP_NAME}`)
  const pages = data?.pages ?? []
  const hasProduct = pages.some((p) => p.path === 'product' || p.path.startsWith('product/'))
  return (
    <div style={{ maxWidth: 760, minWidth: 0 }}>
      <Title level={3}>Docs</Title>
      <Paragraph type="secondary">
        The team's conventions, the tracker's architecture and ADRs, and the product's
        architecture. Pages marked Maintained in the repo change through pull requests.
      </Paragraph>
      <DocsTree variant="landing" />
      {pages.length > 0 && !hasProduct && (
        <div style={{ marginTop: 16 }}>
          <NoProductPages />
        </div>
      )}
    </div>
  )
}

/** Where a search started (location state), so clearing it returns there (UI-SPEC "Search"). */
interface SearchState {
  docsSearchFrom?: string
}

/**
 * The docs search field (D-10, UI-SPEC U7, Contract 14): a `form role="search"` with a visually
 * hidden label. It shows `?q=` from the URL; Enter (2+ characters) navigates to `/docs?q=…`,
 * remembering the route the search started from; the clear icon or Esc goes back there. No
 * search-as-you-type: nothing is sent until Enter.
 */
const DocsSearchField = () => {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const urlQ = params.get('q') ?? ''
  const from = (location.state as SearchState | null)?.docsSearchFrom
  const [value, setValue] = useState(urlQ)
  const [tooShort, setTooShort] = useState(false)
  // Follow the URL (Back, a new search) without remounting, so focus stays in the field.
  const [shownQ, setShownQ] = useState(urlQ)
  if (shownQ !== urlQ) {
    setShownQ(urlQ)
    setValue(urlQ)
    setTooShort(false)
  }
  const inputId = useId()
  const helperId = useId()

  const submit = (raw: string) => {
    const q = raw.trim()
    if (q.length < DOC_SEARCH_MIN) {
      setTooShort(true)
      return
    }
    setTooShort(false)
    if (q === urlQ) return
    // A refined search keeps the original starting point.
    const origin = urlQ
      ? (from ?? getRouteDocs())
      : `${location.pathname}${location.search}${location.hash}`
    navigate(getRouteDocs(q), { state: { docsSearchFrom: origin } satisfies SearchState })
  }

  const leave = () => {
    setTooShort(false)
    if (!urlQ) {
      setValue('')
      return
    }
    navigate(from ?? getRouteDocs())
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') leave()
  }

  return (
    <form role="search" onSubmit={(event) => event.preventDefault()} style={{ minWidth: 0 }}>
      <label htmlFor={inputId}>
        <VisuallyHidden>Search docs</VisuallyHidden>
      </label>
      <Input.Search
        id={inputId}
        placeholder="Search docs"
        allowClear
        value={value}
        aria-describedby={tooShort ? helperId : undefined}
        onChange={(event) => {
          setValue(event.target.value)
          setTooShort(false)
        }}
        onSearch={(next, _event, info) => (info?.source === 'clear' ? leave() : submit(next))}
        onKeyDown={onKeyDown}
      />
      {tooShort && (
        <Text
          id={helperId}
          type="secondary"
          style={{ fontSize: token.fontSizeSM, display: 'block', marginTop: 4 }}
        >
          Type at least 2 characters.
        </Text>
      )}
    </form>
  )
}

interface ToolbarProps {
  isPhone: boolean
  /** The Pages and On this page buttons, when the route has them. */
  actions?: ReactNode
}

/**
 * The toolbar above the columns (UI-SPEC Contract 2): from `md` one row, the search field (max
 * 400px) and the buttons right-aligned; below `md` the field on its own row, the buttons under it.
 * It stays mounted across every Docs route, so focus survives a search.
 */
const DocsToolbar = ({ isPhone, actions }: ToolbarProps) =>
  isPhone ? (
    <Flex vertical gap={8} style={{ marginBottom: 16 }}>
      <DocsSearchField />
      {actions && <Flex gap={8}>{actions}</Flex>}
    </Flex>
  ) : (
    <Flex gap={8} align="flex-start" justify="space-between" style={{ marginBottom: 16 }}>
      <div style={{ flex: 1, minWidth: 0, maxWidth: 400 }}>
        <DocsSearchField />
      </div>
      {actions && <Flex gap={8}>{actions}</Flex>}
    </Flex>
  )

interface LayoutProps {
  path: string
  isPhone: boolean
}

/**
 * A page with the tree beside it (UI-SPEC Interaction Contract 2): from `md` a 240px sticky tree
 * column with its own scroll; below `md` the tree is in the Pages drawer (in `DocsPage`).
 */
const DocsPageLayout = ({ path, isPhone }: LayoutProps) => (
  <Flex gap={24} align="flex-start">
    {!isPhone && (
      <aside
        data-testid="docs-tree-column"
        style={{
          width: TREE_COLUMN_WIDTH,
          flexShrink: 0,
          position: 'sticky',
          top: TREE_COLUMN_TOP,
          maxHeight: `calc(100vh - ${TREE_COLUMN_TOP + 24}px)`,
          overflowY: 'auto',
        }}
      >
        <DocsTree variant="column" currentPath={path} />
      </aside>
    )}
    <div style={{ flex: 1, minWidth: 0 }}>
      <DocView path={path} />
    </div>
  </Flex>
)

/** `/docs?q=…`: the results in the content column, with the landing's tree-less layout. */
const DocsSearch = ({ q }: { q: string }) => {
  useDocumentTitle(`Docs · ${APP_NAME}`)
  return <DocSearchResults q={q} />
}

/**
 * The Docs space (D-16, UI-SPEC Interaction Contract 1), the app's first lazy page: `/docs` is
 * the landing, `/docs?q=…` the search results, `/docs/<path>` a page. The splat is the doc path,
 * without a trailing slash. A path that fails the path rule (the server's PATH_RE) gets the 404
 * with no request (T-05-17). The toolbar (search) sits above every route; below `md` a **Pages**
 * button opens the tree in a left drawer, which closes when a page is opened (and on Esc).
 */
export const DocsPage = () => {
  const splat = (useParams()['*'] ?? '').replace(/\/+$/, '')
  const [params] = useSearchParams()
  const q = params.get('q') ?? ''
  const screens = Grid.useBreakpoint()
  // `=== false`, like the AppShell: before the first measurement the desktop layout shows.
  const isPhone = screens.md === false
  const [pagesOpen, setPagesOpen] = useState(false)

  const isPage = Boolean(splat) && isValidDocPath(splat)
  let body
  if (!splat) body = q ? <DocsSearch q={q} /> : <DocsLanding />
  else if (!isPage) body = <DocNotFound path={splat} />
  else body = <DocsPageLayout path={splat} isPhone={isPhone} />

  const showPages = isPage && isPhone
  return (
    <>
      <DocsToolbar
        isPhone={isPhone}
        actions={
          showPages ? (
            <Button icon={<FolderOutlined aria-hidden />} onClick={() => setPagesOpen(true)}>
              Pages
            </Button>
          ) : undefined
        }
      />
      {body}
      {showPages && (
        <Drawer
          placement="left"
          size={320}
          title="Docs"
          open={pagesOpen}
          onClose={() => setPagesOpen(false)}
        >
          <DocsTree variant="drawer" currentPath={splat} onNavigate={() => setPagesOpen(false)} />
        </Drawer>
      )}
    </>
  )
}
