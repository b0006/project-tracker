// The phase editor's pure half (D-02, D-03, UI-SPEC U17, U33): the form values, the title rule
// «Theme — scope», the default numbers and the request body. No React, no request: the Drawer
// (PhaseEditor) reads and writes these values, and every rule here is unit-tested. The validation
// copy comes from the i18n dictionaries; English stays exactly the old literals.
import { comparePhaseNum, isBacklogNum, isValidPhaseNum, numKey } from '@/entities/Phase'
import type { PhaseCreate, PhaseDetail, PhasePatch } from '@/entities/Phase'
import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

/** One space, an em dash (U+2014), one space: the server's `TITLE_SEP`. */
export const TITLE_SEP = ' — '

/** The server's limits (`api/src/core/phase_nums.py`); the server checks them again. */
export const LIMITS = {
  title: 200,
  goal: 4000,
  criteria: 20,
  criterion: 500,
  schedule: 100,
  notes: 4000,
  specLabels: 10,
} as const

/** Phase 5's spec label rule, which `phase_nums.SPEC_LABEL_RE` copies. */
export const SPEC_LABEL_RE = /^spec:[a-z0-9-]+$/

/** Length in code points, like Python's `len`: an emoji counts once, as the server counts it. */
const size = (s: string) => [...s].length

/**
 * Everything the Drawer edits. Numbered phases fill `theme` and `scope`; a 999.x number fills
 * `title`. Both stay in the form while the number switches, so typed text is never lost.
 */
export interface PhaseFormValues {
  num: string
  theme: string
  scope: string
  title: string
  area: string | undefined
  status: string
  schedule: string
  /** `YYYY-MM-DD` from the native date input, `''` for none (ADR 0031). */
  start_date: string
  due_date: string
  optional: boolean
  goal: string
  success_criteria: string[]
  depends_on: string[]
  spec_labels: string[]
  notes_md: string
}

/** `Theme — scope`, both parts trimmed; the scope is kept as typed (the server splits on ", "). */
export const composeTitle = (theme: string, scope: string): string =>
  `${theme.trim()}${TITLE_SEP}${scope.trim()}`

/** The first ` — ` splits a title into theme and scope; a title without one is all theme. */
export const splitTitle = (title: string): { theme: string; scope: string } => {
  const at = title.indexOf(TITLE_SEP)
  if (at < 0) return { theme: title.trim(), scope: '' }
  return { theme: title.slice(0, at).trim(), scope: title.slice(at + TITLE_SEP.length).trim() }
}

/** The title the form sends: the free title for 999.x, else `Theme — scope`. */
export const titleOf = (values: Pick<PhaseFormValues, 'num' | 'theme' | 'scope' | 'title'>) =>
  isBacklogNum(values.num.trim()) ? values.title.trim() : composeTitle(values.theme, values.scope)

/** Criteria as the server stores them: trimmed, blank rows dropped, order kept. */
export const cleanCriteria = (rows: readonly (string | undefined)[]): string[] =>
  rows.map((row) => (row ?? '').trim()).filter((row) => row !== '')

/**
 * The next whole number after the highest numbered phase (UI-SPEC U33): `16` after 1-15, `1` on
 * an empty roadmap. 999 is the backlog root, never a phase, so 998 is followed by 1000.
 */
export const nextWholeNum = (phases: readonly { num: string }[]): string => {
  const firsts = phases
    .filter((p) => !isBacklogNum(p.num))
    .map((p) => numKey(p.num)[0])
    .filter((n) => Number.isFinite(n))
  const next = firsts.length > 0 ? Math.max(...firsts) + 1 : 1
  return String(next === 999 ? 1000 : next)
}

/** The next free 999.x: one after the highest second segment in the backlog, else 999.1. */
export const nextBacklogNum = (phases: readonly { num: string }[]): string => {
  const seconds = phases
    .filter((p) => isBacklogNum(p.num))
    .map((p) => numKey(p.num)[1])
    .filter((n): n is number => n !== undefined && Number.isFinite(n))
  return `999.${seconds.length > 0 ? Math.max(...seconds) + 1 : 1}`
}

/** A new phase's form: the next whole number, To do, everything else empty. */
export const createDefaults = (phases: readonly { num: string }[]): PhaseFormValues => ({
  num: nextWholeNum(phases),
  theme: '',
  scope: '',
  title: '',
  area: undefined,
  status: 'TODO',
  schedule: '',
  start_date: '',
  due_date: '',
  optional: false,
  goal: '',
  success_criteria: [],
  depends_on: [],
  spec_labels: [],
  notes_md: '',
})

/**
 * The POST /phases body (UI-SPEC Contract 4): a 999.x phase is always To do (D-03), blank
 * criteria are dropped, a blank schedule or notes are null. The server checks every rule again.
 */
export const toCreateBody = (values: PhaseFormValues): PhaseCreate => {
  const num = values.num.trim()
  return {
    num,
    title: titleOf(values),
    area: values.area ?? '',
    status: isBacklogNum(num) ? 'TODO' : values.status,
    goal: values.goal.trim(),
    success_criteria: cleanCriteria(values.success_criteria),
    depends_on: [...values.depends_on],
    spec_labels: [...values.spec_labels],
    schedule: values.schedule.trim() || null,
    start_date: values.start_date || null,
    due_date: values.due_date || null,
    optional: values.optional,
    notes_md: values.notes_md.trim() ? values.notes_md : null,
  }
}

/** The fields a message can land on; `success_criteria` covers both the count and one row. */
export type PhaseFieldErrors = Partial<
  Record<
    | 'num'
    | 'theme'
    | 'scope'
    | 'title'
    | 'area'
    | 'goal'
    | 'notes_md'
    | 'schedule'
    | 'start_date'
    | 'due_date'
    | 'success_criteria'
    | 'depends_on'
    | 'spec_labels',
    string
  >
>

/** The validation message of each check, as an i18n key (`en` is the source of truth). */
export const COPY_KEYS = {
  numRequired: 'phase.numRequired',
  numRule: 'phase.numRule',
  themeRequired: 'phase.themeRequired',
  themeDash: 'phase.themeDash',
  scopeRequired: 'phase.scopeRequired',
  titleTooLong: 'phase.titleTooLong',
  backlogTitleRequired: 'phase.backlogTitleRequired',
  backlogTitleTooLong: 'phase.backlogTitleTooLong',
  areaRequired: 'phase.areaRequired',
  criteriaMax: 'phase.criteriaMax',
  criterionTooLong: 'phase.criterionTooLong',
  goalTooLong: 'phase.goalTooLong',
  notesTooLong: 'phase.notesTooLong',
  scheduleTooLong: 'phase.scheduleTooLong',
  datesBoth: 'phase.datesBoth',
  datesOrder: 'phase.datesOrder',
  datesRule: 'phase.datesRule',
  specLabelRule: 'phase.specLabelRule',
  specLabelsMax: 'phase.specLabelsMax',
} as const satisfies Record<string, TranslationKey>

export type PhaseCopy = Record<keyof typeof COPY_KEYS, string>

/** The rule copy in one language, read once per validate call. */
const copyOf = (language: Language): PhaseCopy =>
  Object.fromEntries(
    Object.entries(COPY_KEYS).map(([field, key]) => [field, translate(language, key)]),
  ) as PhaseCopy

/** `That makes a loop: 5 → 6 → 5. …` from the numbers of a loop (server `phase_cycle` path). */
export const loopMessage = (path: readonly string[], language: Language = 'en'): string =>
  translate(language, 'phase.loopMessage', { path: path.join(' → ') })

/** One criterion's message, or undefined. A blank row is fine: it is dropped on save. */
export const criterionError = (
  text: string | undefined,
  language: Language = 'en',
): string | undefined =>
  size((text ?? '').trim()) > LIMITS.criterion ? copyOf(language).criterionTooLong : undefined

/** The number rule's message, or undefined. */
export const numError = (num: string | undefined, language: Language = 'en'): string | undefined => {
  const v = (num ?? '').trim()
  const copy = copyOf(language)
  if (!v) return copy.numRequired
  return isValidPhaseNum(v) ? undefined : copy.numRule
}

/**
 * The client mirror of the server's rules (D-01, D-02; UI-SPEC "Editor validation"): field →
 * the UI-SPEC message, `{}` when the form can be sent. Numbered phases check theme and scope, a
 * 999.x number checks the free title; blank criteria rows are dropped before counting. A
 * dependency on the phase itself (its loaded number in edit mode, or the typed one) is the
 * server's one-step loop. Longer loops stay a server check (U20).
 */
export const validatePhaseForm = (
  values: PhaseFormValues,
  { selfNum }: { mode: 'create' | 'edit'; selfNum?: string },
  language: Language = 'en',
): PhaseFieldErrors => {
  const copy = copyOf(language)
  const errors: PhaseFieldErrors = {}
  const num = values.num.trim()
  const numMessage = numError(num, language)
  if (numMessage) errors.num = numMessage

  if (isBacklogNum(num)) {
    const title = values.title.trim()
    if (!title) errors.title = copy.backlogTitleRequired
    else if (size(title) > LIMITS.title) errors.title = copy.backlogTitleTooLong
  } else {
    const theme = values.theme.trim()
    const scope = values.scope.trim()
    if (!theme) errors.theme = copy.themeRequired
    else if (theme.includes(TITLE_SEP)) errors.theme = copy.themeDash
    if (!scope || scope.split(',').every((item) => !item.trim())) {
      errors.scope = copy.scopeRequired
    } else if (theme && size(composeTitle(theme, scope)) > LIMITS.title) {
      errors.scope = copy.titleTooLong
    }
  }

  if (!values.area) errors.area = copy.areaRequired

  const criteria = cleanCriteria(values.success_criteria)
  if (criteria.length > LIMITS.criteria) errors.success_criteria = copy.criteriaMax
  else if (criteria.some((c) => criterionError(c, language))) {
    errors.success_criteria = copy.criterionTooLong
  }

  if (size(values.goal.trim()) > LIMITS.goal) errors.goal = copy.goalTooLong
  if (size(values.notes_md) > LIMITS.notes) errors.notes_md = copy.notesTooLong
  if (size(values.schedule.trim()) > LIMITS.schedule) errors.schedule = copy.scheduleTooLong

  // Both dates or neither, the start first (`core/phase_track.check_window`). `YYYY-MM-DD`
  // strings compare as dates. The message lands on the empty field, or on the due date.
  const start = values.start_date
  const due = values.due_date
  if (start && !due) errors.due_date = copy.datesBoth
  else if (!start && due) errors.start_date = copy.datesBoth
  else if (start && due && start > due) errors.due_date = copy.datesOrder

  if (values.spec_labels.some((label) => !SPEC_LABEL_RE.test(label))) {
    errors.spec_labels = copy.specLabelRule
  } else if (values.spec_labels.length > LIMITS.specLabels) {
    errors.spec_labels = copy.specLabelsMax
  }

  const self = [selfNum, num].find((n) => n && values.depends_on.includes(n))
  if (self) errors.depends_on = loopMessage([self, self], language)

  return errors
}

/**
 * `messaging` → `spec:messaging`; a label that already starts with `spec:` is kept (trimmed).
 * Lowercased first: the server stores labels as sent and accepts only `spec:[a-z0-9-]+`, so
 * `Messaging` or `SPEC:login` becomes the label the server would accept. Anything else (a space,
 * an underscore, a Cyrillic letter) still fails `SPEC_LABEL_RE` and shows the server's rule.
 */
export const normaliseSpecLabel = (input: string): string => {
  const v = input.trim().toLowerCase()
  return v.startsWith('spec:') ? v : `spec:${v}`
}

/**
 * The Depends on choices (D-04, UI-SPEC U20): every phase but this one, numbered phases first,
 * then the backlog, each group in number order (`5.10` after `5.9`).
 */
export const dependencyChoices = <T extends { num: string }>(
  phases: readonly T[],
  selfNum?: string,
): T[] => {
  const others = phases.filter((p) => p.num !== selfNum)
  const byNum = (a: T, b: T) => comparePhaseNum(a.num, b.num)
  return [
    ...others.filter((p) => !isBacklogNum(p.num)).sort(byNum),
    ...others.filter((p) => isBacklogNum(p.num)).sort(byNum),
  ]
}

/**
 * A loaded phase as form values (UI-SPEC U17): a numbered phase splits its title into theme and
 * scope, a 999.x phase keeps the free title. Blank optional fields are empty strings.
 */
export const formValuesOf = (phase: PhaseDetail): PhaseFormValues => {
  const backlog = isBacklogNum(phase.num)
  const { theme, scope } = backlog ? { theme: '', scope: '' } : splitTitle(phase.title)
  return {
    num: phase.num,
    theme,
    scope,
    title: backlog ? phase.title : '',
    area: phase.area,
    status: phase.status,
    schedule: phase.schedule ?? '',
    start_date: phase.start_date ?? '',
    due_date: phase.due_date ?? '',
    optional: phase.optional,
    goal: phase.goal,
    success_criteria: [...phase.success_criteria],
    depends_on: phase.depends_on.map((d) => d.num),
    spec_labels: [...phase.spec_labels],
    notes_md: phase.notes_md ?? '',
  }
}

const sameList = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((item, i) => item === b[i])
const sameSet = (a: readonly string[], b: readonly string[]) =>
  sameList([...new Set(a)].sort(), [...new Set(b)].sort())

/**
 * The fields of `next` that differ from `base`, both normalised request bodies: criteria compare
 * in order, dependencies and spec labels as sets (their order means nothing).
 */
export const bodyDiff = (base: PhaseCreate, next: PhaseCreate): PhasePatch => {
  const patch: PhasePatch = {}
  const scalar = ['num', 'title', 'area', 'status', 'goal', 'schedule', 'optional', 'notes_md'] as const
  for (const key of scalar) {
    if (base[key] !== next[key]) Object.assign(patch, { [key]: next[key] })
  }
  // The dates travel as a pair: the server checks the window on the result, and a first window
  // or a clear needs both in one request.
  if (
    (base.start_date ?? null) !== (next.start_date ?? null) ||
    (base.due_date ?? null) !== (next.due_date ?? null)
  ) {
    patch.start_date = next.start_date ?? null
    patch.due_date = next.due_date ?? null
  }
  if (!sameList(base.success_criteria ?? [], next.success_criteria ?? [])) {
    patch.success_criteria = next.success_criteria
  }
  if (!sameSet(base.depends_on ?? [], next.depends_on ?? [])) patch.depends_on = next.depends_on
  if (!sameSet(base.spec_labels ?? [], next.spec_labels ?? [])) patch.spec_labels = next.spec_labels
  return patch
}

/**
 * What an edit changes (UI-SPEC "Save with no change", Contract 4): the loaded phase goes through
 * the same normalising as the form, so an untouched form is `{}`, a typed-and-reverted field
 * is no change, and the composed title only counts when theme, scope or title really changed.
 */
export const changedFields = (loaded: PhaseDetail, values: PhaseFormValues): PhasePatch =>
  bodyDiff(toCreateBody(formValuesOf(loaded)), toCreateBody(values))

/** The PATCH body: only the changed fields, plus the revision the form was loaded at (D-08). */
export const toPatchBody = (changed: PhasePatch, revision: number): PhasePatch => ({
  ...changed,
  revision,
})
