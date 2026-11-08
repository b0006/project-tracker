import { useState } from 'react'
import { Button, Drawer, Flex, Grid, Typography } from 'antd'
import { FolderOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useParams } from 'react-router-dom'
import { useListDocTreeQuery } from '@/entities/Doc'
import { selectIsLead } from '@/entities/User'
import { DocsTree } from '@/widgets/DocsTree'
import { DocNotFound, DocView } from '@/widgets/DocView'
import { APP_NAME } from '@/shared/const/app'
import { isValidDocPath } from '@/shared/lib/docAnchor'
import { useDocumentTitle } from '@/shared/lib/hooks'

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

/**
 * A page with the tree beside it (UI-SPEC Interaction Contract 2): from `md` a 240px sticky tree
 * column with its own scroll; below `md` a **Pages** button opens the tree in a left drawer, which
 * closes when a page is opened (and on Esc).
 */
const DocsPageLayout = ({ path }: { path: string }) => {
  const screens = Grid.useBreakpoint()
  // `=== false`, like the AppShell: before the first measurement the desktop layout shows.
  const isPhone = screens.md === false
  const [pagesOpen, setPagesOpen] = useState(false)

  return (
    <>
      {isPhone && (
        <Flex gap={8} style={{ marginBottom: 16 }}>
          <Button icon={<FolderOutlined aria-hidden />} onClick={() => setPagesOpen(true)}>
            Pages
          </Button>
        </Flex>
      )}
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
      {isPhone && (
        <Drawer
          placement="left"
          size={320}
          title="Docs"
          open={pagesOpen}
          onClose={() => setPagesOpen(false)}
        >
          <DocsTree variant="drawer" currentPath={path} onNavigate={() => setPagesOpen(false)} />
        </Drawer>
      )}
    </>
  )
}

/**
 * The Docs space (D-16, UI-SPEC Interaction Contract 1), the app's first lazy page: `/docs` is
 * the landing, `/docs/<path>` a page. The splat is the doc path, without a trailing slash. A path
 * that fails the path rule (the server's PATH_RE) gets the 404 with no request (T-05-17).
 */
export const DocsPage = () => {
  const splat = (useParams()['*'] ?? '').replace(/\/+$/, '')
  if (!splat) return <DocsLanding />
  if (!isValidDocPath(splat)) return <DocNotFound path={splat} />
  return <DocsPageLayout path={splat} />
}
