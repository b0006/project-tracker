import { useState } from 'react'
import { App, Button, Flex, Grid, Tooltip, Typography, theme } from 'antd'
import { DeleteOutlined, EditOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import {
  useAddDocCommentMutation,
  useDeleteDocCommentMutation,
  useEditDocCommentMutation,
  type DocComment,
} from '@/entities/Doc'
import { selectIsLead, selectUser } from '@/entities/User'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { errorMessage, getErrorCode, hasErrorCopy } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

/**
 * A comment write error as copy (UI-SPEC "Comments"): the mapped line for a known code, else the
 * comment's own fallback. The server's raw `detail` is never shown.
 */
const writeError = (e: unknown, language: Language = 'en'): string => {
  const code = getErrorCode(e)
  return hasErrorCopy(code) ? errorMessage(code, language) : translate(language, 'docs.commentSaved')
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
  const { language, t } = useLanguageContext()
  const [add, { isLoading }] = useAddDocCommentMutation()
  const [body, setBody] = useState('')
  const empty = body.trim() === ''

  const submit = async () => {
    if (empty) return
    try {
      await add({ pageId, docCommentCreate: { body_md: body } }).unwrap()
      setBody('')
      message.success(t('docs.commentAdded'))
    } catch (e: unknown) {
      message.error(writeError(e, language))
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
        placeholder={t('docs.commentPlaceholder')}
      />
      <Flex justify="flex-end">
        <Button type="primary" loading={isLoading} disabled={empty} onClick={() => void submit()}>
          {t('docs.addComment')}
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
 *
 * The author gets Edit (inline, no mentions or uploads) and Delete; a lead gets Delete on every
 * comment, never Edit on someone else's (D-06). The server checks the same rules.
 */
export const DocCommentItem = ({ comment }: ItemProps) => {
  const { token } = theme.useToken()
  const { message, modal } = App.useApp()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const me = useSelector(selectUser)
  const isLead = useSelector(selectIsLead)
  const [edit, { isLoading: saving }] = useEditDocCommentMutation()
  const [remove] = useDeleteDocCommentMutation()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(comment.body_md)

  const name = comment.author.name
  const own = me?.id === comment.author.id
  const canDelete = own || isLead
  // 24px icon buttons that grow to 32px below md (Phase 2 touch rule).
  const iconSize = screens.md === false ? 'middle' : 'small'

  const startEdit = () => {
    setDraft(comment.body_md)
    setEditing(true)
  }

  const save = async () => {
    try {
      await edit({ commentId: comment.id, docCommentPatch: { body_md: draft } }).unwrap()
      setEditing(false)
    } catch (e: unknown) {
      message.error(writeError(e, language))
    }
  }

  const confirmDelete = () => {
    modal.confirm({
      title: own ? t('docs.deleteOwnComment') : t('docs.deleteOtherComment', { name }),
      content: t('docs.deleteCommentBody'),
      okText: t('docs.deleteComment'),
      okButtonProps: { danger: true },
      cancelText: t('docs.keepComment'),
      onOk: async () => {
        try {
          await remove({ commentId: comment.id }).unwrap()
          message.success(t('docs.commentDeleted'))
        } catch (e: unknown) {
          message.error(writeError(e, language))
        }
      },
    })
  }

  return (
    <Flex vertical gap={8} data-testid={`doc-comment-${comment.id}`} style={{ minWidth: 0 }}>
      <Flex gap={8} align="center" justify="space-between" wrap style={{ minWidth: 0 }}>
        <Flex gap={8} align="center" wrap style={{ minWidth: 0 }}>
          <UserAvatar name={name} size={24} />
          <Text strong>{name}</Text>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {formatTimestamp(comment.created_at, undefined, undefined, language)}
            {comment.edited && t('docs.editedMark')}
          </Text>
        </Flex>
        {!editing && (own || canDelete) && (
          <Flex gap={4}>
            {own && (
              <Tooltip title={t('docs.editComment')}>
                <Button
                  type="text"
                  size={iconSize}
                  icon={<EditOutlined aria-hidden />}
                  aria-label={t('docs.editCommentAria', { name })}
                  onClick={startEdit}
                />
              </Tooltip>
            )}
            {canDelete && (
              <Tooltip title={t('docs.deleteComment')}>
                <Button
                  type="text"
                  danger
                  size={iconSize}
                  icon={<DeleteOutlined aria-hidden />}
                  aria-label={t('docs.deleteCommentAria', { name })}
                  onClick={confirmDelete}
                />
              </Tooltip>
            )}
          </Flex>
        )}
      </Flex>
      {editing ? (
        <Flex vertical gap={8}>
          <MarkdownEditor
            value={draft}
            onChange={setDraft}
            rows={3}
            mentions={false}
            attachments={false}
            placeholder={t('docs.commentPlaceholder')}
          />
          <Flex gap={8} justify="flex-end">
            <Button size="small" disabled={saving} onClick={() => setEditing(false)}>
              {t('docs.keepOriginal')}
            </Button>
            <Button
              type="primary"
              size="small"
              loading={saving}
              disabled={draft.trim() === ''}
              onClick={() => void save()}
            >
              {t('docs.saveComment')}
            </Button>
          </Flex>
        </Flex>
      ) : (
        <Markdown>{comment.body_md}</Markdown>
      )}
    </Flex>
  )
}
