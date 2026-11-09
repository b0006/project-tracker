import type { TzImportReport } from '@/entities/TzItem'

// Pure helpers for the ТЗ import report, kept out of the component files (Fast Refresh needs
// files that export only components).

/** One summary part: a bold number and its words, e.g. **191** to create. */
export interface SummaryPart {
  n: number
  words: string
}

/** The parts above zero, in order; an empty list reads "nothing new". */
const above = (parts: (SummaryPart | null)[]) =>
  parts.filter((p): p is SummaryPart => p !== null && p.n > 0)

const partOf = (n: number, words: string): SummaryPart => ({ n, words })

/** `Items: {n} to create · {n} unchanged · {n} differ (kept as they are)` (UI-SPEC). */
export const itemParts = (r: TzImportReport): SummaryPart[] =>
  above([
    partOf(r.items.create, 'to create'),
    partOf(r.items.unchanged, 'unchanged'),
    partOf(
      r.items.differs,
      r.items.differs === 1 ? 'differs (kept as it is)' : 'differ (kept as they are)',
    ),
  ])

/** `Links: {n} to add · {n} already there · {n} removed in the tracker, skipped` (UI-SPEC). */
export const linkParts = (r: TzImportReport): SummaryPart[] =>
  above([
    partOf(r.links.add, 'to add'),
    partOf(r.links.already, 'already there'),
    partOf(r.links.skipped_removed, 'removed in the tracker, skipped'),
  ])

/** `Tickets: {n} get links` (UI-SPEC). */
export const ticketParts = (r: TzImportReport): SummaryPart[] =>
  above([partOf(r.tickets_touched, r.tickets_touched === 1 ? 'gets links' : 'get links')])

/** True when applying the report would write nothing: no item to create and no link to add. */
export const isNothingNew = (r: TzImportReport) => r.items.create + r.links.add === 0

/**
 * True when the file has links the import leaves out because someone removed them in the
 * tracker: those are not in the tracker, so "already in the tracker" isn't true for them.
 */
export const skipsRemovedLinks = (r: TzImportReport) =>
  r.links.skipped_removed > 0 || r.link_skips.length > 0

// The file's field names → the words the lead reads (UI-SPEC "Details"); an unknown one as sent.
// The server compares only these three (a section is part of the code, so it never differs).
const FIELD_WORD: Record<string, string> = {
  text: 'text',
  optional: 'optional',
  spec_line: 'spec line',
}

export const fieldWord = (field: string) =>
  Object.hasOwn(FIELD_WORD, field) ? FIELD_WORD[field] : field

/** One problem the server found in the file (`invalid_tz_file`, `extra.errors`). */
export interface ImportProblem {
  path: string
  message: string
}

// The server sends at most this many problems (05.3-05, the 50-error cap).
export const MAX_PROBLEMS = 50

/**
 * The problems of an `invalid_tz_file` body. The value is untrusted (ADR 0015's additive field):
 * only entries whose path and message are both strings are kept, the rest are dropped.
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

/** A parsed file is a ТЗ candidate only when its top level is a JSON object. */
export const isJsonObject = (v: unknown): v is object =>
  typeof v === 'object' && v !== null && !Array.isArray(v)
