import { rtkApi } from '@/shared/api'
import type { Attachment } from '../model/types'

export const attachmentApi = rtkApi.injectEndpoints({
  endpoints: (b) => ({
    uploadAttachment: b.mutation<Attachment, { file: File; ticket_id?: number; comment_id?: number }>({
      query: ({ file, ticket_id, comment_id }) => {
        const form = new FormData()
        form.append('file', file)
        if (ticket_id !== undefined) form.append('ticket_id', String(ticket_id))
        if (comment_id !== undefined) form.append('comment_id', String(comment_id))
        return { url: '/attachments', method: 'POST', body: form }
      },
    }),
    deleteAttachment: b.mutation<void, number>({
      query: (id) => ({ url: `/attachments/${id}`, method: 'DELETE' }),
      invalidatesTags: (_r, _e, id) => [{ type: 'Attachment', id }],
    }),
  }),
})

export const { useUploadAttachmentMutation, useDeleteAttachmentMutation } = attachmentApi
