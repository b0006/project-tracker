import { trackerApi } from '@/shared/api'

// The generated daily endpoints all use their OpenAPI tag ('daily'). Every daily query's tags are
// overridden here, so nothing provides 'daily'; a new daily query must get its own entry below.
// Kept here, not in the generated file, which codegen overwrites:
// - today's form (`getMyDaily`), a day's posts (`getDailyDay`) and a person's history
//   (`getDailyHistory`) all provide `Daily`: a post changes each of them. The two feed reads also
//   provide `{ type: 'Daily', id: 'FEED' }`, so the form can refresh them without asking for its
//   own `GET /daily/me` twice (an id'd invalidation leaves the form's bare `Daily` alone);
// - posting or saving a daily invalidates `Daily`, and `team` and `reports` too: the Team page's
//   daily line, the stuck feed (a blocker names tickets) and the report's daily hints read the
//   posts. Those reads arrive in 05.4-13, 05.4-14 and 05.4-16 on the existing `team` and `reports`
//   tags. Only a successful save does: a refused one (`daily_empty`, `unknown_ticket_keys`,
//   `daily_too_long`, `stale_daily`) changed nothing, and the form reloads by itself where it
//   needs to (Reload daily, a new team day): its own `refetch()` plus `invalidateDailyFeed`.
const FEED = { type: 'Daily', id: 'FEED' } as const

trackerApi.enhanceEndpoints({
  endpoints: {
    getMyDaily: {
      providesTags: ['Daily'],
    },
    getDailyDay: {
      providesTags: ['Daily', FEED],
    },
    getDailyHistory: {
      providesTags: ['Daily', FEED],
    },
    putMyDaily: {
      invalidatesTags: (result) => (result ? ['Daily', 'team', 'reports'] : []),
    },
  },
})

/**
 * The action that refetches the daily feed reads on screen (a day view, a history), not today's
 * form: the daily form dispatches it next to its own `refetch()` on Reload daily and on a new team
 * day, where no save invalidated anything (a refused save changes nothing, so it invalidates
 * nothing). So a reload sends exactly one `GET /daily/me`.
 */
export const invalidateDailyFeed = () => trackerApi.util.invalidateTags([FEED])
