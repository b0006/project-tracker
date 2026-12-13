import type { ImportReport } from '@/entities/Phase'
import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

// Pure helpers for the import report, kept out of the component files (Fast Refresh needs files
// that export only components).

/** True when applying the report would write nothing (D-17's second run). */
export const isNothingNew = (r: ImportReport) =>
  r.phases.create + r.backlog.create + r.links_add + r.tickets.create === 0

/**
 * True when the import leaves something in the file out: a phase, backlog item, ticket or
 * dependency it skips. Those are not in the tracker, so "already in the tracker" isn't true for them.
 */
export const skipsAnything = (r: ImportReport) =>
  (r.phases.deleted_skipped ?? 0) +
    (r.phases.num_taken ?? 0) +
    (r.backlog.deleted_skipped ?? 0) +
    (r.backlog.num_taken ?? 0) +
    r.tickets.deleted_skipped +
    (r.tickets.phase_skipped ?? 0) +
    (r.links_skipped?.length ?? 0) >
  0

// The file's field names → the words the lead reads (UI-SPEC "Details"); an unknown one as sent.
const FIELD_KEYS: Record<string, TranslationKey> = {
  num: 'roadmap.import.field.num',
  title: 'roadmap.import.field.title',
  area: 'roadmap.import.field.area',
  status: 'roadmap.import.field.status',
  goal: 'roadmap.import.field.goal',
  success_criteria: 'roadmap.import.field.success_criteria',
  schedule: 'roadmap.import.field.schedule',
  optional: 'roadmap.import.field.optional',
  spec_labels: 'roadmap.import.field.spec_labels',
  notes_md: 'roadmap.import.field.notes_md',
}

export const fieldWord = (field: string, language: Language = 'en'): string =>
  Object.hasOwn(FIELD_KEYS, field) ? translate(language, FIELD_KEYS[field]) : field

/** One problem the server found in the file (`invalid_roadmap_file`, `extra.errors`). */
export interface ImportProblem {
  path: string
  message: string
}

// The server sends at most this many problems (05.2-04, `MAX_IMPORT_ERRORS`).
export const MAX_PROBLEMS = 50

/**
 * The problems of an `invalid_roadmap_file` body. The value is untrusted (ADR 0015's additive
 * field): only entries whose path and message are both strings are kept, the rest are dropped.
 */
export const problemList = (errors: unknown): ImportProblem[] =>
  Array.isArray(errors)
    ? errors.filter(
        (e): e is ImportProblem =>
          typeof e === 'object' &&
          e !== null &&
          typeof (e as Record<string, unknown>).path === 'string' &&
          typeof (e as Record<string, unknown>).message === 'string',
      )
    : []

/**
 * True when the server may have cut the list: it sends at most `MAX_PROBLEMS`. Counted on the raw
 * list, before `problemList` drops malformed entries.
 */
export const problemsTruncated = (errors: unknown): boolean =>
  Array.isArray(errors) && errors.length >= MAX_PROBLEMS

/** A parsed file is a roadmap candidate only when its top level is a JSON object. */
export const isJsonObject = (v: unknown): v is object =>
  typeof v === 'object' && v !== null && !Array.isArray(v)
