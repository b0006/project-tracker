/**
 * The jobs the page shows, in this order, with plain-English names and fixed schedule text
 * (UI-SPEC U25). The registry lives in the worker's code (D-04, D-05), so this is copy only, never
 * a setting. A job the server lists but this map lacks (`prune`) is not rendered. `docs_sync`
 * (Phase 5, D-02) runs once per docs bundle, so its period is the bundle key, not a date.
 */
export const JOB_COPY = [
  { job: 'friday_drafts', name: 'Friday drafts', schedule: 'Fridays at 15:00 Moscow time' },
  // Phase 5.4 (D-16): the bell nudge for members with no daily yet; DAILY_DUE_TIME, default 13:00.
  {
    job: 'daily_reminder',
    name: 'Daily reminder',
    schedule: 'weekdays at the daily due time (13:00 Moscow time)',
  },
  { job: 'docs_sync', name: 'Docs sync', schedule: 'once per release, when the docs change' },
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
