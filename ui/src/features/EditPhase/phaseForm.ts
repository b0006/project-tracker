// The phase editor's pure half (D-02, D-03, UI-SPEC U17, U33): the form values, the title rule
// «Theme — scope», the default numbers and the request body. No React, no request: the Drawer
// (PhaseEditor) reads and writes these values, and every rule here is unit-tested.
import { isBacklogNum, numKey } from '@/entities/Phase'
import type { PhaseCreate } from '@/entities/Phase'

/** One space, an em dash (U+2014), one space: the server's `TITLE_SEP`. */
export const TITLE_SEP = ' — '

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
    optional: values.optional,
    notes_md: values.notes_md.trim() ? values.notes_md : null,
  }
}
