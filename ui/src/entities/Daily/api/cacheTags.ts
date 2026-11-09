import { trackerApi } from '@/shared/api'

// The generated daily endpoints all use their OpenAPI tag ('daily'). Every daily query's tags are
// overridden here, so nothing provides 'daily'; a new daily query must get its own entry below.
// Kept here, not in the generated file, which codegen overwrites:
// - today's form (`getMyDaily`), a day's posts (`getDailyDay`) and a person's history
//   (`getDailyHistory`) all provide `Daily`: a post changes each of them;
// - posting or saving a daily invalidates `Daily`, and `team` and `reports` too: the Team page's
//   daily line, the stuck feed (a blocker names tickets) and the report's daily hints read the
//   posts. Those reads arrive in 05.4-13, 05.4-14 and 05.4-16 on the existing `team` and `reports`
//   tags. Only a successful save does: a refused one (`daily_empty`, `unknown_ticket_keys`,
//   `daily_too_long`, `stale_daily`) changed nothing, and the form reloads by itself where it
//   needs to (Reload daily, a new day).
trackerApi.enhanceEndpoints({
  endpoints: {
    getMyDaily: {
      providesTags: ['Daily'],
    },
    getDailyDay: {
      providesTags: ['Daily'],
    },
    getDailyHistory: {
      providesTags: ['Daily'],
    },
    putMyDaily: {
      invalidatesTags: (result) => (result ? ['Daily', 'team', 'reports'] : []),
    },
  },
})
