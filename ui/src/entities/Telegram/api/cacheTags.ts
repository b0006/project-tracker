import { trackerApi } from '@/shared/api'

// The generated Telegram endpoints all use their OpenAPI tag ('telegram'). Kept here, not in the
// generated file, which codegen overwrites (UI-SPEC Contract 1):
// - `GET /telegram/me` caches as `TelegramMe`; only the Settings Telegram card (and later the team
//   chat modal) reads it.
// - `POST /telegram/link` invalidates nothing: its result is a one-time deep link that the card
//   reads once into component state and then drops from the mutation cache (`req.reset()`). The
//   card polls `me` itself while it waits for /start.
// - `DELETE /telegram/link` and `PUT /telegram/notify` change `me`, so they refetch it. The notify
//   answer is the new `me` view: it is also written into the cached copy at once, so the switch
//   never shows the old value between the save and the refetch.
// - Lead only: `GET /telegram/team-chat` caches as `TeamChat`, read once by the Team report page
//   (and polled by the Connect the team chat modal while it waits). `DELETE /telegram/team-chat`
//   refetches it. `POST /telegram/team-chat/token` invalidates nothing: like the deep link, its
//   startgroup URL and /bindchat command go into the modal's state and leave the mutation cache.
const enhanced = trackerApi.enhanceEndpoints({ addTagTypes: ['TelegramMe', 'TeamChat'] })

enhanced.enhanceEndpoints({
  endpoints: {
    getTelegramMe: {
      providesTags: ['TelegramMe'],
    },
    createTelegramLink: {
      invalidatesTags: [],
    },
    deleteTelegramLink: {
      invalidatesTags: ['TelegramMe'],
    },
    getTeamChat: {
      providesTags: ['TeamChat'],
    },
    createTeamChatToken: {
      invalidatesTags: [],
    },
    deleteTeamChat: {
      invalidatesTags: ['TeamChat'],
    },
    setTelegramNotify: {
      invalidatesTags: ['TelegramMe'],
      async onQueryStarted(_arg, { dispatch, queryFulfilled }) {
        let me
        try {
          me = (await queryFulfilled).data
        } catch {
          return
        }
        dispatch(trackerApi.util.updateQueryData('getTelegramMe', undefined, () => me))
      },
    },
  },
})
