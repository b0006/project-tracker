import { useState } from 'react'
import { App, Button, Space } from 'antd'
import { useAddCommentMutation } from '@/entities/Comment'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  ticketId: number
}

export const CommentForm = ({ ticketId }: Props) => {
  const { message } = App.useApp()
  const [add, { isLoading }] = useAddCommentMutation()
  const [body, setBody] = useState('')

  const submit = async () => {
    if (!body.trim()) return
    try {
      await add({ ticketId, body_md: body }).unwrap()
      setBody('')
      message.success('Comment added')
    } catch (e: unknown) {
      // Mapped copy only; the server's raw `detail` is never shown (UI-SPEC error map, T-01-31).
      const code = getErrorCode(e)
      message.error(code ? errorMessage(code) : 'Failed to add comment')
    }
  }

  return (
    <div>
      <MarkdownEditor
        value={body}
        onChange={setBody}
        ticketId={ticketId}
        rows={4}
        placeholder="Write a comment… (paste a screenshot to upload inline)"
      />
      <Space style={{ marginTop: 8, justifyContent: 'flex-end', display: 'flex' }}>
        <Button type="primary" loading={isLoading} onClick={submit} disabled={!body.trim()}>
          Comment
        </Button>
      </Space>
    </div>
  )
}
