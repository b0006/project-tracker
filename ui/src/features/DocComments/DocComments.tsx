import { useState } from 'react'
import { App, Button, Flex, Typography, theme } from 'antd'
import { useAddDocCommentMutation, type DocComment } from '@/entities/Doc'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, GENERIC_ERROR, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { Markdown } from '@/shared/ui/Markdown'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

const SAVE_FAILED = "Couldn't save the comment. Try again."

/** A comment write error as copy (UI-SPEC "Comments"): the mapped line for a known code, else the
 * comment's own fallback. The server's raw `detail` is never shown. */
const writeError = (e: unknown): string => {
  const copy = errorMessage(getErrorCode(e))
  return copy === GENERIC_ERROR ? SAVE_FAILED : copy
}

interface FormProps {
  pageId: number
}

/**
 * The page's comment form (UI-SPEC U27, D-06): Markdown with no `@` mentions and no uploads, since
 * doc comments notify nobody; the placeholder says so. **Add comment** waits for real text.
 */
export const DocCommentForm = ({ pageId }: FormProps) => {
  const { message } = App.useApp()
  const [add, { isLoading }] = useAddDocCommentMutation()
  const [body, setBody] = useState('')
  const empty = body.trim() === ''

  const submit = async () => {
    if (empty) return
    try {
      await add({ pageId, docCommentCreate: { body_md: body } }).unwrap()
      setBody('')
      message.success('Comment added')
    } catch (e: unknown) {
      message.error(writeError(e))
    }
  }

  return (
    <Flex vertical gap={8}>
      <MarkdownEditor
        value={body}
        onChange={setBody}
        rows={3}
        mentions={false}
        attachments={false}
        placeholder="Write a comment… Markdown works. Comments on docs don't notify anyone."
      />
      <Flex justify="flex-end">
        <Button type="primary" loading={isLoading} disabled={empty} onClick={() => void submit()}>
          Add comment
        </Button>
      </Flex>
    </Flex>
  )
}

interface ItemProps {
  comment: DocComment
}

/**
 * One comment (UI-SPEC "Comments"): avatar, **name**, the time (+ " · edited"), then the body
 * through the sanitised Markdown. The name is React text; the body never renders raw HTML.
 */
export const DocCommentItem = ({ comment }: ItemProps) => {
  const { token } = theme.useToken()
  const name = comment.author.name
  return (
    <Flex vertical gap={8} data-testid={`doc-comment-${comment.id}`} style={{ minWidth: 0 }}>
      <Flex gap={8} align="center" wrap style={{ minWidth: 0 }}>
        <UserAvatar name={name} size={24} />
        <Text strong>{name}</Text>
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          {formatTimestamp(comment.created_at)}
          {comment.edited && ' · edited'}
        </Text>
      </Flex>
      <Markdown>{comment.body_md}</Markdown>
    </Flex>
  )
}
