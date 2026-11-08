/**
 * The jobs the page shows, in this order, with plain-English names and fixed schedule text
 * (UI-SPEC U25). The registry lives in the worker's code (D-04, D-05), so this is copy only, never
 * a setting. A job the server lists but this map lacks (`prune`) is not rendered.
 */
export const JOB_COPY = [
  { job: 'friday_drafts', name: 'Friday drafts', schedule: 'Fridays at 15:00 Moscow time' },
  {
    job: 'github_reconcile',
    name: 'Nightly GitHub resync',
    schedule: 'every night, needs a GitHub token',
  },
  {
    job: 'github_delivery_sweep',
    name: 'Missed delivery sweep',
    schedule: 'every 30 minutes, needs a GitHub token and the hook id',
  },
] as const
