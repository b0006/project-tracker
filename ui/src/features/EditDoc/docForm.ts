import type { DocPage } from '@/entities/Doc'
import { isReservedDocPath, isValidDocPath, pathSlug } from '@/shared/lib/docAnchor'

/**
 * The doc editor's form model and its pure rules (D-05, D-14, D-19, UI-SPEC "Editor",
 * Interaction Contract 8). Validation mirrors `docs_service.validate_fields` and
 * `check_team_path` so most mistakes never reach the server; the server stays the real gate.
 */

export type DocKind = 'page' | 'adr'
/** An ADR's status; `''` for a plain page. */
export type DocStatusValue = 'proposed' | 'accepted' | 'superseded' | ''
export type DocVisibility = 'team' | 'lead'

export interface DocFormValues {
  title: string
  path: string
  kind: DocKind
  status: DocStatusValue
  /** The path of the ADR that replaces this one; `''` for none. */
  supersededBy: string
  specLabels: string[]
  visibility: DocVisibility
  body: string
  changeNote: string
}

export type DocFormErrors = Partial<Record<keyof DocFormValues, string>>

export const TITLE_MAX = 200
export const CHANGE_NOTE_MAX = 200
export const DOC_BODY_MAX = 200_000
export const MAX_SPEC_LABELS = 10
export const SPEC_LABEL_RE = /^spec:[a-z0-9-]+$/
export const ADR_STATUSES = ['proposed', 'accepted', 'superseded'] as const
/** The prefix a new page's path follows when the link gives none (UI-SPEC "Path field"). */
export const DEFAULT_PREFIX = 'product/'
/** Choosing ADR while the path still follows the title moves it here. */
export const ADR_PREFIX = 'product/adr/'

export const DOC_COPY = {
  titleRequired: 'Give the page a title.',
  titleTooLong: 'Keep the title under 200 characters.',
  pathRule: 'Use lowercase letters, numbers and dashes, up to 4 parts separated by /.',
  pathReserved:
    'conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs. Pick another path, like product/…',
  pathTaken: 'A page already has this path. Open it, or pick another path.',
  statusRequired: 'Pick a status for the ADR.',
  supersededByRequired: 'Pick the ADR that replaces this one.',
  specLabelRule:
    'Spec labels use lowercase letters, numbers and dashes after spec:, like spec:login.',
  specLabelMax: 'A page can have up to 10 spec labels.',
  bodyTooLong: 'This page is too long. Split it into smaller pages.',
  changeNoteTooLong: 'Keep the change note under 200 characters.',
} as const

export const emptyDocForm = (): DocFormValues => ({
  title: '',
  path: DEFAULT_PREFIX,
  kind: 'page',
  status: '',
  supersededBy: '',
  specLabels: [],
  visibility: 'team',
  body: '',
  changeNote: '',
})

/** The path that follows a title under `prefix`: the prefix alone when the title has no Latin
 * slug (a Cyrillic title, U13), so the lead types the last part by hand. */
export const followPath = (prefix: string, title: string): string => prefix + pathSlug(title)

/** A typed spec label as stored: `login` → `spec:login`; an already-prefixed one is kept. */
export const toSpecLabel = (input: string): string => {
  const label = input.trim()
  return label.startsWith('spec:') ? label : `spec:${label}`
}

/** The path error copy for a path (create), or undefined when it is a valid team path. */
export const pathError = (path: string): string | undefined => {
  if (!isValidDocPath(path)) return DOC_COPY.pathRule
  if (isReservedDocPath(path)) return DOC_COPY.pathReserved
  return undefined
}

/** Field errors with the UI-SPEC copy; `{}` when the form can be sent. */
export const validateDocForm = (values: DocFormValues, mode: 'create' | 'edit'): DocFormErrors => {
  const errors: DocFormErrors = {}
  const title = values.title.trim()
  if (!title) errors.title = DOC_COPY.titleRequired
  else if (title.length > TITLE_MAX) errors.title = DOC_COPY.titleTooLong
  if (mode === 'create') {
    const path = pathError(values.path)
    if (path) errors.path = path
  }
  if (values.kind === 'adr') {
    if (!(ADR_STATUSES as readonly string[]).includes(values.status)) {
      errors.status = DOC_COPY.statusRequired
    } else if (values.status === 'superseded' && !values.supersededBy) {
      errors.supersededBy = DOC_COPY.supersededByRequired
    }
  }
  if (values.specLabels.some((label) => !SPEC_LABEL_RE.test(label))) {
    errors.specLabels = DOC_COPY.specLabelRule
  } else if (new Set(values.specLabels).size > MAX_SPEC_LABELS) {
    errors.specLabels = DOC_COPY.specLabelMax
  }
  if (values.body.length > DOC_BODY_MAX) errors.body = DOC_COPY.bodyTooLong
  if (mode === 'edit' && values.changeNote.trim().length > CHANGE_NOTE_MAX) {
    errors.changeNote = DOC_COPY.changeNoteTooLong
  }
  return errors
}

const sameList = (a: string[], b: string[]) =>
  a.length === b.length && a.every((item, i) => item === b[i])

/** The status the form sends: an ADR's status, nothing for a plain page. */
const statusOf = (values: DocFormValues) => (values.kind === 'adr' ? values.status : '')
/** Superseded-by only counts while the status is superseded (the server drops it otherwise). */
const supersededOf = (values: DocFormValues) =>
  statusOf(values) === 'superseded' ? values.supersededBy : ''

/** The form values of a loaded page (edit mode). */
export const valuesFromPage = (page: DocPage): DocFormValues => ({
  title: page.title,
  path: page.path,
  kind: page.kind === 'adr' ? 'adr' : 'page',
  status: (page.status ?? '') as DocStatusValue,
  supersededBy: page.superseded_by?.path ?? '',
  specLabels: [...page.spec_labels],
  visibility: page.visibility === 'lead' ? 'lead' : 'team',
  body: page.body_md,
  changeNote: '',
})

/**
 * True when saving would change nothing the server versions (title, body, status, superseded-by,
 * spec labels, visibility). The change note alone is never a change (D-05).
 */
export const isUnchanged = (values: DocFormValues, loaded: DocFormValues): boolean =>
  values.title.trim() === loaded.title.trim() &&
  values.body === loaded.body &&
  statusOf(values) === statusOf(loaded) &&
  supersededOf(values) === supersededOf(loaded) &&
  sameList([...new Set(values.specLabels)], [...new Set(loaded.specLabels)]) &&
  values.visibility === loaded.visibility

/** What a `/docs/_new` link may prefill. `path` ends with `/` when it is a prefix to follow. */
export type NewDocPrefill = Partial<Pick<DocFormValues, 'path' | 'kind' | 'status' | 'specLabels'>>

/**
 * The prefill of `/docs/_new?path=…&spec=…` (UI-SPEC Contract 8, T-05-37): `path` as a prefix
 * (`product/`, at most 3 parts so a title can add the 4th) or a full path, kept only when it is
 * a valid team path; `spec` only when it matches `spec:[a-z0-9-]+`. A path under `product/adr/`
 * makes the page an ADR (Proposed). Anything else is ignored.
 */
export const parseNewDocQuery = (search: string): NewDocPrefill => {
  const params = new URLSearchParams(search)
  const prefill: NewDocPrefill = {}
  const rawPath = params.get('path')
  if (rawPath) {
    const isPrefix = rawPath.endsWith('/')
    const bare = isPrefix ? rawPath.slice(0, -1) : rawPath
    const fits = !isPrefix || bare.split('/').length <= 3
    if (fits && pathError(bare) === undefined) prefill.path = rawPath
  }
  const spec = params.get('spec')
  if (spec && SPEC_LABEL_RE.test(spec)) prefill.specLabels = [spec]
  if (prefill.path?.startsWith(ADR_PREFIX)) {
    prefill.kind = 'adr'
    prefill.status = 'proposed'
  }
  return prefill
}
