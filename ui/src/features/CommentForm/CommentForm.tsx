import { useId, useState } from 'react'
import { App, Button, Space, Typography, theme } from 'antd'
import { useAddCommentMutation } from '@/entities/Comment'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

interface Props {
  ticketId: number
}

export const CommentForm = ({ ticketId }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const helperId = useId()
  const [add, { isLoading }] = useAddCommentMutation()
  const [body, setBody] = useState('')

  const submit = async () => {
    if (!body.trim()) return
    try {
      await add({ ticketId, body_md: body }).unwrap()
      setBody('')
      message.success(t('comment.added'))
    } catch (e: unknown) {
      // Mapped copy only; the server's raw `detail` is never shown (UI-SPEC error map, T-01-31).
      const code = getErrorCode(e)
      message.error(code ? errorMessage(code, language) : t('comment.addFailed'))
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
        placeholder={t('comment.placeholder')}
      />
      <Text id={helperId} type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
        {t('comment.helper')}
      </Text>
      <Space style={{ marginTop: 8, justifyContent: 'flex-end', display: 'flex' }}>
        <Button type="primary" loading={isLoading} onClick={submit} disabled={!body.trim()}>
          {t('comment.submit')}
        </Button>
      </Space>
    </div>
  )
}
