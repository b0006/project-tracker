import type { ProgressProps } from 'antd'

/**
 * How full a "done of total" bar is drawn (D-16, D-17, U15). The bar only needs a fill; the
 * numbers next to it are always "X of Y", never a percentage, because a percentage reads like a
 * score. This is the one place the fill is computed, so no panel ever renders it as text. An empty
 * total draws an empty bar.
 */
export const progressFill = (done: number, total: number): Pick<ProgressProps, 'percent'> => ({
  percent: total > 0 ? Math.min(100, Math.max(0, (done / total) * 100)) : 0,
})
