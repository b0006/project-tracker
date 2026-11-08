import { useMemo, useState, type CSSProperties, type Key } from 'react'
import { Tree, Typography, theme } from 'antd'
import type { TreeDataNode } from 'antd'
import { Link } from 'react-router-dom'
import {
  adrNumber,
  buildTree,
  folderKey,
  useListDocTreeQuery,
  type DocTreeNode,
} from '@/entities/Doc'
import { getRouteDoc } from '@/shared/const/router'
import './DocsTree.css'

const { Text } = Typography

interface Props {
  /** The page being read; its node is selected and its folders expanded. */
  currentPath?: string
  /** `column` (the 240px left column), `drawer` (the Pages drawer), `landing` (the /docs body). */
  variant: 'column' | 'drawer' | 'landing'
  /** Called after a page link is followed (the Pages drawer closes on it). */
  onNavigate?: () => void
}

interface DocsTreeDataNode extends TreeDataNode {
  doc: DocTreeNode
  children?: DocsTreeDataNode[]
}

const ONE_LINE: CSSProperties = {
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
  minWidth: 0,
}

const toTreeData = (nodes: DocTreeNode[]): DocsTreeDataNode[] =>
  nodes.map((doc) => ({
    key: doc.key,
    title: doc.label,
    doc,
    // A folder without its own page is not a page: nothing to select or open.
    selectable: doc.page !== null,
    isLeaf: doc.children.length === 0,
    children: doc.children.length > 0 ? toTreeData(doc.children) : undefined,
  }))

/**
 * The Docs page tree (D-03, D-16, UI-SPEC "Tree group labels and node labels"): groups and labels
 * from `buildTree` only, as an AntD `Tree` whose page titles are router links (Cmd/Ctrl-click opens
 * a new tab). Fresh on focus and on every mount. Titles render as React text (T-05-20).
 */
export const DocsTree = ({ currentPath, variant, onNavigate }: Props) => {
  const { token } = theme.useToken()
  const { data } = useListDocTreeQuery(undefined, {
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  const tree = useMemo(
    () => buildTree(data?.pages ?? [], { currentPath }),
    [data, currentPath],
  )
  const treeData = useMemo(() => toTreeData(tree.groups), [tree])

  // Controlled expansion: the default until the reader toggles a folder; opening another page
  // always adds that page's folders (adjusted during render, not in an effect).
  const [toggled, setToggled] = useState<Key[] | null>(null)
  const [seenPath, setSeenPath] = useState(currentPath)
  if (seenPath !== currentPath) {
    setSeenPath(currentPath)
    if (toggled) setToggled([...new Set([...toggled, ...tree.expandedKeys])])
  }
  const expandedKeys = toggled ?? tree.expandedKeys

  const renderTitle = (node: DocsTreeDataNode) => {
    const { doc } = node
    const number = doc.page?.kind === 'adr' ? adrNumber(doc.path) : null
    const label = (
      <span style={{ display: 'flex', alignItems: 'baseline', gap: 4, minWidth: 0 }}>
        {number && (
          <Text
            type="secondary"
            style={{ fontSize: token.fontSizeSM, fontFamily: token.fontFamilyCode, flexShrink: 0 }}
          >
            {number}
          </Text>
        )}
        <span title={doc.label} style={ONE_LINE}>
          {doc.label}
        </span>
      </span>
    )
    if (!doc.page) return label
    return (
      <Link
        to={getRouteDoc(doc.page.path)}
        onClick={() => onNavigate?.()}
        style={{ display: 'block', minWidth: 0 }}
      >
        {label}
      </Link>
    )
  }

  const selectedKeys = currentPath ? [currentPath, folderKey(currentPath)] : []

  return (
    <nav aria-label="Docs pages" className={`docs-tree docs-tree-${variant}`}>
      <Tree<DocsTreeDataNode>
        blockNode
        treeData={treeData}
        selectedKeys={selectedKeys}
        expandedKeys={expandedKeys}
        onExpand={(keys) => setToggled(keys)}
        titleRender={renderTitle}
      />
    </nav>
  )
}
