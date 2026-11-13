import type { TreeDataNode } from 'antd'
import type { DependencyTree as TreeAnswer, DependencyTreeNode } from '../../model/types'

export interface NodeData extends TreeDataNode {
  key: string
  node: DependencyTreeNode
  children?: NodeData[]
}

/**
 * A node's key is its ancestors' keys and its own joined by "/" (`UL-12/UL-9/UL-4`): AntD needs
 * keys unique across the whole tree, and a DAG shows a ticket under more than one parent. A
 * repeated node is a leaf: it is never expanded again (D-18).
 */
export const toTreeData = (nodes: readonly DependencyTreeNode[], parent?: string): NodeData[] =>
  nodes.map((node) => {
    const key = parent ? `${parent}/${node.key}` : node.key
    const children = node.repeat ? [] : toTreeData(node.children ?? [], key)
    return { key, node, children, isLeaf: node.repeat === true || children.length === 0 }
  })

/**
 * The keys the card's controls need: `level1` (the root's direct needs or blocks, expanded on
 * load and on a direction change) and `all` (every node that is not a repeat, for Expand all).
 */
export const treeKeys = (tree: TreeAnswer): { level1: string[]; all: string[] } => {
  const all: string[] = []
  const walk = (nodes: NodeData[]) => {
    for (const n of nodes) {
      if (n.node.repeat) continue
      all.push(n.key)
      walk(n.children ?? [])
    }
  }
  const data = toTreeData(tree.nodes)
  walk(data)
  return { level1: data.filter((n) => !n.node.repeat).map((n) => n.key), all }
}
