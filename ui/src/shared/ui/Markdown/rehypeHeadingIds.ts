import { createSlugger } from '@/shared/lib/docAnchor'

/**
 * A rehype plugin that gives every h1-h6 the anchor the server stores for it (D-08).
 *
 * It must run after rehype-sanitize: the sanitizer prefixes ids it finds, so ids set before it
 * would not match the server. It is a pure tree transform with a fresh slugger per run, never
 * slugger state inside React render, so StrictMode's double render cannot shift the duplicate
 * counters (RESEARCH Pitfall 9).
 *
 * The heading text is the `value` of its descendant text nodes in order (inline code included,
 * an image's alt excluded because it is a property), the same input `doc_outline._plain` feeds
 * the server's slugger.
 */

interface HastNode {
  type: string
  tagName?: string
  value?: string
  properties?: Record<string, unknown>
  children?: HastNode[]
}

const HEADING = /^h[1-6]$/

/** The plain text of a hast node: its descendant text nodes, in document order. */
export const hastText = (node: HastNode): string => {
  if (node.type === 'text') return node.value ?? ''
  return (node.children ?? []).map(hastText).join('')
}

export const rehypeHeadingIds = () => (tree: HastNode) => {
  const slug = createSlugger()
  const walk = (node: HastNode) => {
    if (node.type === 'element' && node.tagName && HEADING.test(node.tagName)) {
      node.properties = { ...node.properties, id: slug(hastText(node)) }
      return
    }
    node.children?.forEach(walk)
  }
  walk(tree)
}
