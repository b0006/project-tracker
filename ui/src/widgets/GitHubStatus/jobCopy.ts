import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'

export interface JobCopy {
  job: string
  name: string
  schedule: string
}

/**
 * The jobs the page shows, in this order, with names and fixed schedule text from the i18n
 * dictionaries (UI-SPEC U25). The registry lives in the worker's code (D-04, D-05), so this is
 * copy only, never a setting. A job the server lists but this map lacks (`prune`) is not rendered.
 * `docs_sync` (Phase 5, D-02) runs once per docs bundle, so its period is the bundle key, not a
 * date. The job ids are the worker's codes and never translate.
 */
const COPY: ReadonlyArray<{ job: string; nameKey: TranslationKey; scheduleKey: TranslationKey }> = [
  {
    job: 'friday_drafts',
    nameKey: 'github.jobFridayDrafts',
    scheduleKey: 'github.jobFridayDraftsSchedule',
  },
  // Phase 5.4 (D-16): the bell nudge for members with no daily yet; DAILY_DUE_TIME, default 13:00.
  {
    job: 'daily_reminder',
    nameKey: 'github.jobDailyReminder',
    scheduleKey: 'github.jobDailyReminderSchedule',
  },
  // Phase 7 (D-20): meeting change notices, 24 h / 15 min reminders and can't alerts, once a
  // minute (period = the UTC minute); MEETING_NOTIFY_ENABLED=false turns it off.
  {
    job: 'meeting_notify',
    nameKey: 'github.jobMeetingNotices',
    scheduleKey: 'github.jobMeetingNoticesSchedule',
  },
  // Phase 12 (D-03, D-07): the leads' PR digest, once per TEAM_TZ hour (period = the hour),
  // held through the Telegram quiet hours; PR_DIGEST_ENABLED=false turns it off.
  {
    job: 'pr_digest',
    nameKey: 'github.jobPrDigest',
    scheduleKey: 'github.jobPrDigestSchedule',
  },
  { job: 'docs_sync', nameKey: 'github.jobDocsSync', scheduleKey: 'github.jobDocsSyncSchedule' },
  {
    job: 'github_reconcile',
    nameKey: 'github.jobGitHubReconcile',
    scheduleKey: 'github.jobGitHubReconcileSchedule',
  },
  {
    job: 'github_delivery_sweep',
    nameKey: 'github.jobDeliverySweep',
    scheduleKey: 'github.jobDeliverySweepSchedule',
  },
  // Phase 11 (D-14): the generated Docs page from the product repo's schema.prisma; off with an
  // empty DB_SCHEMA_REPO (needs no token).
  {
    job: 'db_schema_refresh',
    nameKey: 'github.jobDbSchema',
    scheduleKey: 'github.jobDbSchemaSchedule',
  },
]

/** The job rows in display order, with the name and schedule in the reader's language. */
export const jobCopy = (language: Language = 'en'): JobCopy[] =>
  COPY.map(({ job, nameKey, scheduleKey }) => ({
    job,
    name: translate(language, nameKey),
    schedule: translate(language, scheduleKey),
  }))
