import type { ImportReport } from '@/entities/Phase'

// Pure helpers for the import report, kept out of the component files (Fast Refresh needs files
// that export only components).

/** True when applying the report would write nothing (D-17's second run). */
export const isNothingNew = (r: ImportReport) =>
  r.phases.create + r.backlog.create + r.links_add + r.tickets.create === 0

// The file's field names → the words the lead reads (UI-SPEC "Details"); an unknown one as sent.
const FIELD_WORD: Record<string, string> = {
  num: 'number',
  title: 'title',
  area: 'area',
  status: 'status',
  goal: 'goal',
  success_criteria: 'success criteria',
  schedule: 'schedule',
  optional: 'optional',
  spec_labels: 'spec labels',
  notes_md: 'notes',
}

export const fieldWord = (field: string) =>
  Object.hasOwn(FIELD_WORD, field) ? FIELD_WORD[field] : field
