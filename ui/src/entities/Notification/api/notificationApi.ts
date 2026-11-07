import { rtkApi } from '@/shared/api'
import type { Notification } from '../model/types'

export const notificationApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    listNotifications: b.query<Notification[], { unread?: boolean; limit?: number } | void>({
      query: (params) => {
        const q: Record<string, string | number> = {}
        if (params?.unread !== undefined) q.unread = String(params.unread)
        if (params?.limit) q.limit = params.limit
        return { url: '/notifications', params: q }
      },
      providesTags: (res) =>
        res
          ? [
              ...res.map((n) => ({ type: 'Notification' as const, id: n.id })),
              { type: 'Notification' as const, id: 'LIST' },
            ]
          : [{ type: 'Notification' as const, id: 'LIST' }],
    }),
    unreadCount: b.query<{ count: number }, void>({
      query: () => '/notifications/unread-count',
      providesTags: [{ type: 'Notification', id: 'UNREAD_COUNT' }],
    }),
    markRead: b.mutation<void, number[]>({
      query: (ids) => ({ url: '/notifications/read', method: 'POST', body: { ids } }),
      // 'team' too: My work's "Waiting on you" lists unread mentions (D-18).
      invalidatesTags: [
        { type: 'Notification', id: 'LIST' },
        { type: 'Notification', id: 'UNREAD_COUNT' },
        'team',
      ],
    }),
    markAllRead: b.mutation<void, void>({
      query: () => ({ url: '/notifications/read-all', method: 'POST' }),
      // 'team' too: My work's "Waiting on you" lists unread mentions (D-18).
      invalidatesTags: [
        { type: 'Notification', id: 'LIST' },
        { type: 'Notification', id: 'UNREAD_COUNT' },
        'team',
      ],
    }),
  }),
})

export const {
  useListNotificationsQuery,
  useUnreadCountQuery,
  useMarkReadMutation,
  useMarkAllReadMutation,
} = notificationApi
