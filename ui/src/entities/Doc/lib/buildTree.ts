import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'
import type { DocTreeRow } from '../model/types'

/**
 * The Docs tree (D-03, UI-SPEC "Tree group labels and node labels"), built from the flat
 * `GET /docs/tree` rows. Pure: the tree, the Pages drawer, the landing and the page breadcrumb all
 * read their labels from here, so they can never disagree.
 *
 * - Groups: Project (`project/`), Product architecture (`product/`), Generated (`generated/`, the
 *   pages the tracker generates, such as the DB schema), Guides (`guides/`), then every
 *   other first segment A→Z by label, then Deprecated last. Deprecated holds the tracker's own
 *   docs (`conventions/`, `tracker/`): they describe this tracker, not the team's product, so they
 *   sit apart. Their page paths do not change.
 * - A folder's label is the title of the page at exactly that path when there is one, else the
 *   segment capitalised with dashes as spaces (`onboarding-notes` → `Onboarding notes`). The fixed
 *   groups and the `tracker/adr`, `product/adr` folders ("ADRs") keep their fixed labels.
 * - A folder that has a page at its own path is that page too (a link, selectable); a folder with
 *   no page is not selectable.
 * - Within a level: plain leaf pages by server `position` then title, then folders (ADR folders
 *   last), then ADR pages by path (that is, by number).
 */

export interface DocTreeNode {
  /** `dir:<prefix>` for a folder or group, the page path for a leaf page. */
  key: string
  /** The page path, or the folder's prefix (`tracker/adr`). */
  path: string
  label: string
  /** The page at exactly this path, if any. */
  page: DocTreeRow | null
  /** An ADR folder (`tracker/adr`, `product/adr`): starts collapsed (planner assumption). */
  adrFolder: boolean
  children: DocTreeNode[]
}

/** A top-level node (one first segment). */
export type DocTreeGroup = DocTreeNode

export interface DocTree {
  groups: DocTreeGroup[]
  /** Every group and non-ADR folder, plus the current page's ancestors (and itself, if a folder). */
  expandedKeys: string[]
}

// The fixed group labels are UI copy (`docs.group*`); folder labels fall back to a page title or
// the capitalised path segment, which are data and never translate.
const GROUP_KEYS: Readonly<Record<string, TranslationKey>> = {
  project: 'docs.groupProject',
  product: 'docs.groupProduct',
  // The generated schema page (Phase 11, D-12): its own group, never inside Deprecated.
  generated: 'docs.groupGenerated',
  guides: 'docs.groupGuides',
  conventions: 'docs.groupConventions',
  tracker: 'docs.groupTracker',
}
/** First segments shown inside the Deprecated group, in this order. */
export const DEPRECATED_ROOTS = ['conventions', 'tracker'] as const
const GROUP_ORDER = Object.keys(GROUP_KEYS).filter(
  (k) => !(DEPRECATED_ROOTS as readonly string[]).includes(k),
)
/** The synthetic Deprecated group: not a page path (`~` is never valid in one), so no clash. */
export const DEPRECATED_KEY = 'dir:~deprecated'

/** A page under `conventions/` or `tracker/`: the tracker's own legacy docs. */
export const isDeprecatedPath = (path: string) =>
  (DEPRECATED_ROOTS as readonly string[]).includes(path.split('/')[0] ?? '')
const ADR_FOLDERS = new Set(['tracker/adr', 'product/adr'])

export const folderKey = (prefix: string) => `dir:${prefix}`

/** `onboarding-notes` → `Onboarding notes`. */
export const segmentLabel = (segment: string) => {
  const words = segment.replace(/-/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** An ADR's number: the leading digits of the path's last segment (`0016`), else null. */
export const adrNumber = (path: string): string | null => {
  const last = path.slice(path.lastIndexOf('/') + 1)
  return /^\d+/.exec(last)?.[0] ?? null
}

/** The folder keys above a page (`tracker/adr/0016-x` → `dir:tracker`, `dir:tracker/adr`). */
export const ancestorKeys = (currentPath?: string): string[] => {
  if (!currentPath) return []
  const segments = currentPath.split('/')
  const keys = segments.slice(0, -1).map((_, i) => folderKey(segments.slice(0, i + 1).join('/')))
  return isDeprecatedPath(currentPath) ? [DEPRECATED_KEY, ...keys] : keys
}

/** The label of the folder at `prefix`, given the pages by path. */
const labelFor = (prefix: string, byPath: Map<string, DocTreeRow>, language: Language) => {
  // Own keys only: `constructor` is a valid path segment and a prototype key (WR-06).
  if (!prefix.includes('/') && Object.hasOwn(GROUP_KEYS, prefix)) {
    return translate(language, GROUP_KEYS[prefix])
  }
  if (ADR_FOLDERS.has(prefix)) return translate(language, 'docs.groupAdrs')
  return byPath.get(prefix)?.title ?? segmentLabel(prefix.slice(prefix.lastIndexOf('/') + 1))
}

const byTitle = (a: string, b: string) => a.localeCompare(b)

const bucket = (node: DocTreeNode) => {
  if (node.children.length > 0) return node.adrFolder ? 2 : 1
  return node.page?.kind === 'adr' ? 3 : 0
}

const compareNodes = (a: DocTreeNode, b: DocTreeNode) => {
  const ba = bucket(a)
  const bb = bucket(b)
  if (ba !== bb) return ba - bb
  if (ba === 3) return a.path < b.path ? -1 : a.path > b.path ? 1 : 0
  if (ba === 0) {
    const pa = a.page?.position ?? 0
    const pb = b.page?.position ?? 0
    if (pa !== pb) return pa - pb
    return byTitle(a.label, b.label)
  }
  if (ba === 2) return a.path < b.path ? -1 : 1
  // Folders: the folder's own page position first (a folder without a page sorts after), then label.
  const pa = a.page?.position ?? Number.MAX_SAFE_INTEGER
  const pb = b.page?.position ?? Number.MAX_SAFE_INTEGER
  if (pa !== pb) return pa - pb
  return byTitle(a.label, b.label)
}

const compareGroups = (a: DocTreeGroup, b: DocTreeGroup) => {
  const ia = GROUP_ORDER.indexOf(a.path)
  const ib = GROUP_ORDER.indexOf(b.path)
  if (ia !== -1 || ib !== -1) {
    if (ia === -1) return 1
    if (ib === -1) return -1
    return ia - ib
  }
  return byTitle(a.label, b.label) || (a.path < b.path ? -1 : 1)
}

/** The breadcrumb above a page: its group and folder labels; the page itself is not repeated. */
export const breadcrumbLabels = (
  path: string,
  rows: readonly DocTreeRow[] = [],
  language: Language = 'en',
): string[] => {
  const byPath = new Map(rows.map((r) => [r.path, r]))
  const segments = path.split('/')
  const crumbs = segments
    .slice(0, -1)
    .map((_, i) => labelFor(segments.slice(0, i + 1).join('/'), byPath, language))
  return isDeprecatedPath(path)
    ? [translate(language, 'docs.groupDeprecated'), ...crumbs]
    : crumbs
}

export const buildTree = (
  rows: readonly DocTreeRow[],
  {
    currentPath,
    language = 'en',
  }: { currentPath?: string; language?: Language } = {},
): DocTree => {
  const byPath = new Map(rows.map((r) => [r.path, r]))
  // Every prefix that has something under it is a folder.
  const folders = new Set<string>()
  for (const row of rows) {
    const segments = row.path.split('/')
    for (let i = 1; i < segments.length; i += 1) folders.add(segments.slice(0, i).join('/'))
  }

  const parentOf = (path: string) =>
    path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : null
  const nodes = new Map<string, DocTreeNode>()
  for (const path of new Set([...folders, ...byPath.keys()])) {
    const isFolder = folders.has(path)
    nodes.set(path, {
      key: isFolder ? folderKey(path) : path,
      path,
      label: isFolder
        ? labelFor(path, byPath, language)
        : (byPath.get(path)?.title ?? segmentLabel(path)),
      page: byPath.get(path) ?? null,
      adrFolder: ADR_FOLDERS.has(path),
      children: [],
    })
  }
  const groups: DocTreeGroup[] = []
  for (const node of nodes.values()) {
    const parent = parentOf(node.path)
    // Every parent prefix is in `folders`, so it has a node.
    if (parent === null) groups.push(node)
    else nodes.get(parent)?.children.push(node)
  }

  const sortDeep = (list: DocTreeNode[]) => {
    list.sort(compareNodes)
    for (const n of list) sortDeep(n.children)
  }
  for (const g of groups) sortDeep(g.children)
  groups.sort(compareGroups)

  // The tracker's own docs move under one Deprecated group at the end.
  const legacy = DEPRECATED_ROOTS.map((root) => groups.find((g) => g.path === root)).filter(
    (g): g is DocTreeGroup => g !== undefined,
  )
  const current = groups.filter((g) => !legacy.includes(g))
  if (legacy.length > 0) {
    current.push({
      key: DEPRECATED_KEY,
      path: '~deprecated',
      label: translate(language, 'docs.groupDeprecated'),
      page: null,
      adrFolder: false,
      children: legacy,
    })
  }

  const expanded = new Set<string>()
  if (legacy.length > 0) expanded.add(DEPRECATED_KEY)
  for (const node of nodes.values()) {
    if (node.children.length > 0 && !node.adrFolder) expanded.add(node.key)
  }
  for (const key of ancestorKeys(currentPath)) expanded.add(key)
  if (currentPath && folders.has(currentPath)) expanded.add(folderKey(currentPath))

  return { groups: current, expandedKeys: [...expanded] }
}
