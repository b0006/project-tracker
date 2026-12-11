/**
 * Whole percents of `total` for each count that add up to exactly 100 (largest remainder), so
 * the three labels never read 99% or 101% between them. A zero total gives zeros.
 */
export const shares = (counts: number[], total: number): number[] => {
  if (total <= 0) return counts.map(() => 0)
  const exact = counts.map((n) => (n / total) * 100)
  const floors = exact.map(Math.floor)
  let left = 100 - floors.reduce((a, b) => a + b, 0)
  const byRemainder = exact
    .map((x, i) => ({ i, rest: x - Math.floor(x) }))
    .sort((a, b) => b.rest - a.rest || a.i - b.i)
  for (const { i } of byRemainder) {
    if (left <= 0) break
    floors[i] += 1
    left -= 1
  }
  return floors
}
