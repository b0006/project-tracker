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
  // Phase 7 (D-20): meeting change notices, 24 h / 15 min reminders and can't alerts, once a
  // minute (period = the UTC minute); MEETING_NOTIFY_ENABLED=false turns it off.
  {
    job: 'meeting_notify',
    name: 'Meeting notices',
    schedule: 'every minute: changes, reminders and can’t alerts',
  },
  // Phase 12 (D-03, D-07): the leads' PR digest, once per TEAM_TZ hour (period = the hour),
  // held through the Telegram quiet hours; PR_DIGEST_ENABLED=false turns it off.
  {
    job: 'pr_digest',
    name: 'PR digest',
    schedule: 'hourly outside the quiet hours: new PRs and PRs waiting for review, to leads on Telegram',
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
  // Phase 11 (D-14): the generated Docs page from the product repo's schema.prisma; off with an
  // empty DB_SCHEMA_REPO (needs no token).
  {
    job: 'db_schema_refresh',
    name: 'DB schema page',
    schedule: 'nightly, after a push that changes the schema, and on Resync',
  },
] as const
