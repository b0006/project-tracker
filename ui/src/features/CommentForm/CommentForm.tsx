import { useId, useState } from 'react'
import { App, Button, Space, Typography, theme } from 'antd'
import { useAddCommentMutation } from '@/entities/Comment'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Text } = Typography

interface Props {
  ticketId: number
}

export const CommentForm = ({ ticketId }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const helperId = useId()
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
        mentions
        describedBy={helperId}
        placeholder="Write a comment… Type @ to mention someone, or paste a screenshot to upload it."
      />
      <Text id={helperId} type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
        @name notifies that person, even if they don't watch this ticket.
      </Text>
      <Space style={{ marginTop: 8, justifyContent: 'flex-end', display: 'flex' }}>
        <Button type="primary" loading={isLoading} onClick={submit} disabled={!body.trim()}>
          Comment
        </Button>
      </Space>
    </div>
  )
}
