import { rtkApi } from '@/shared/api'
import type { Comment } from '../model/types'

export const commentApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    listComments: b.query<Comment[], number>({
      query: (ticketId) => `/tickets/${ticketId}/comments`,
      providesTags: (res, _e, ticketId) =>
        res
          ? [
              ...res.map((c) => ({ type: 'Comment' as const, id: c.id })),
              { type: 'Comment' as const, id: `TICKET-${ticketId}` },
            ]
          : [{ type: 'Comment' as const, id: `TICKET-${ticketId}` }],
    }),
    addComment: b.mutation<Comment, { ticketId: number; body_md: string }>({
      query: ({ ticketId, body_md }) => ({
        url: `/tickets/${ticketId}/comments`,
        method: 'POST',
        body: { body_md },
      }),
      invalidatesTags: (_r, _e, { ticketId }) => [
        { type: 'Comment', id: `TICKET-${ticketId}` },
        { type: 'Ticket', id: ticketId },
        { type: 'Notification', id: 'LIST' },
        // A comment moves the author's last active day and may mention someone (My work).
        'team',
      ],
    }),
    editComment: b.mutation<Comment, { id: number; ticketId: number; body_md: string }>({
      query: ({ id, body_md }) => ({ url: `/comments/${id}`, method: 'PATCH', body: { body_md } }),
      invalidatesTags: (_r, _e, { id, ticketId }) => [
        { type: 'Comment', id },
        { type: 'Comment', id: `TICKET-${ticketId}` },
        // The ticket's doc_links come from its comments too (D-09), so the Docs card refetches.
        { type: 'Ticket', id: ticketId },
        'team',
      ],
    }),
    deleteComment: b.mutation<void, { id: number; ticketId: number }>({
      query: ({ id }) => ({ url: `/comments/${id}`, method: 'DELETE' }),
      invalidatesTags: (_r, _e, { id, ticketId }) => [
        { type: 'Comment', id },
        { type: 'Comment', id: `TICKET-${ticketId}` },
        // The ticket's doc_links come from its comments too (D-09), so the Docs card refetches.
        { type: 'Ticket', id: ticketId },
        'team',
      ],
    }),
  }),
})

export const {
  useListCommentsQuery,
  useAddCommentMutation,
  useEditCommentMutation,
  useDeleteCommentMutation,
} = commentApi
