/**
 * The cycle filter's URL values and copy (UI-SPEC "Cycle filter (CYC-07)"). `?cycle=` is passed
 * straight to `GET /tickets` (D-23): `current` / `next` are the two Segmented options, and any
 * other value (`none`, a past key such as `2026-W45`) is shown as a closable tag instead.
 */

export type CycleOption = 'all' | 'current' | 'next'

/** The Segmented value for a URL value; `''` (outside the options) means "no selection". */
export const cycleSegmentValue = (cycle: string | undefined): CycleOption | '' => {
  if (!cycle) return 'all'
  if (cycle === 'current' || cycle === 'next') return cycle
  return ''
}

/** The tag text for a value the Segmented can't show, or null when the Segmented shows it. */
export const cycleTagLabel = (cycle: string | undefined): string | null => {
  if (cycleSegmentValue(cycle) !== '') return null
  return cycle === 'none' ? 'Not in a cycle' : `Cycle: ${cycle}`
}

/** Table `emptyText` for the list pages; undefined keeps the table's default. */
export const cycleListEmptyText = (cycle: string | undefined): string | undefined => {
  if (cycle === 'current') return "No tickets in this week's cycle match these filters."
  if (cycle === 'next') return "No tickets in next week's cycle match these filters."
  return undefined
}
