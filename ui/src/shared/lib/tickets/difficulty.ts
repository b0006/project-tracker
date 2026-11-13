/**
 * Ticket difficulty. It has no field of its own: it is the `size:*` label the roadmap import
 * writes (`size:S|M|L`) and leads edit like any other label, so REST, MCP and the UI share it.
 */
export const DIFFICULTIES = ['XS', 'S', 'M', 'L', 'XL'] as const
export type Difficulty = (typeof DIFFICULTIES)[number]

export const DIFFICULTY_COLOR: Record<Difficulty, string> = {
  XS: 'default',
  S: 'green',
  M: 'blue',
  L: 'orange',
  XL: 'red',
}

const SIZE_PREFIX = 'size:'

/** The first known `size:*` label, case-insensitive; `null` when the ticket has none. */
export const difficultyOf = (labels: readonly string[] | undefined): Difficulty | null => {
  for (const label of labels ?? []) {
    if (label.slice(0, SIZE_PREFIX.length).toLowerCase() !== SIZE_PREFIX) continue
    const size = label.slice(SIZE_PREFIX.length).trim().toUpperCase()
    if ((DIFFICULTIES as readonly string[]).includes(size)) return size as Difficulty
  }
  return null
}

/** Sort helper: XS < S < M < L < XL, tickets without a size last. */
export const difficultyRank = (labels: readonly string[] | undefined) => {
  const d = difficultyOf(labels)
  return d === null ? DIFFICULTIES.length : DIFFICULTIES.indexOf(d)
}
