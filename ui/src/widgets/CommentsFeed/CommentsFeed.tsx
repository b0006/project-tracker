import { useState } from 'react'
import { App, Button, Space, Tooltip, Typography, theme } from 'antd'
import { DeleteOutlined, EditOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import {
  useDeleteCommentMutation,
  useEditCommentMutation,
  useListCommentsQuery,
  type Comment,
} from '@/entities/Comment'
import { selectUser } from '@/entities/User'
import { Markdown } from '@/shared/ui/Markdown'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

interface Props {
  ticketId: number
}

// A fresh row can have tiny drift between created_at and updated_at from two `_utcnow()` calls
// during INSERT. The backend now forces them equal via a SQLAlchemy before_insert event, but
// we keep a 1-second tolerance here so legacy rows or clock jitter don't false-positive.
function wasEdited(c: Comment): boolean {
  const diff = new Date(c.updated_at).getTime() - new Date(c.created_at).getTime()
  return diff > 1000
}

export const CommentsFeed = ({ ticketId }: Props) => {
  const { data: comments = [] } = useListCommentsQuery(ticketId)
  const { nameOf, colorOf } = useUsersById()

  if (comments.length === 0) {
    return <Text type="secondary">No comments yet.</Text>
  }

  return (
    <Space orientation="vertical" size={16} style={{ width: '100%' }}>
      {comments.map((c) => (
        <CommentItem
          key={c.id}
          ticketId={ticketId}
          comment={c}
          authorName={nameOf(c.author_id)}
          authorColor={colorOf(c.author_id)}
        />
      ))}
    </Space>
  )
}

const CommentItem = ({ ticketId, comment, authorName, authorColor }: { ticketId: number; comment: Comment; authorName: string; authorColor?: string }) => {
  const { message, modal } = App.useApp()
  const { token } = theme.useToken()
  const me = useSelector(selectUser)
  const [edit, { isLoading: editing }] = useEditCommentMutation()
  const [del] = useDeleteCommentMutation()
  const [editOpen, setEditOpen] = useState(false)
  const [body, setBody] = useState(comment.body_md)

  const canEdit = me?.id === comment.author_id

  const save = async () => {
    try {
      await edit({ id: comment.id, ticketId, body_md: body }).unwrap()
      setEditOpen(false)
    } catch {
      message.error('Save failed')
    }
  }

  const confirmDelete = () => {
    modal.confirm({
      title: 'Delete this comment?',
      okText: 'Delete',
      okButtonProps: { danger: true },
      onOk: async () => {
        await del({ id: comment.id, ticketId }).unwrap()
      },
    })
  }

  return (
    // Theme tokens, never raw colors, so the card follows dark mode (UI-REVIEW fix 1).
    <div
      style={{
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: token.borderRadius,
        padding: 16,
      }}
    >
      <Space style={{ width: '100%', justifyContent: 'space-between', marginBottom: 8 }}>
        <Space>
          <UserAvatar name={authorName} color={authorColor} size="small" />
          <Text strong>{authorName}</Text>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {new Date(comment.created_at).toLocaleString()}
            {wasEdited(comment) && ' (edited)'}
          </Text>
        </Space>
        <Space>
          {canEdit && !editOpen && (
            <Tooltip title="Edit comment">
              <Button
                type="text"
                size="small"
                icon={<EditOutlined />}
                aria-label={`Edit comment by ${authorName}`}
                onClick={() => setEditOpen(true)}
              />
            </Tooltip>
          )}
          <Tooltip title="Delete comment">
            <Button
              type="text"
              danger
              size="small"
              icon={<DeleteOutlined />}
              aria-label={`Delete comment by ${authorName}`}
              onClick={confirmDelete}
            />
          </Tooltip>
        </Space>
      </Space>
      {editOpen ? (
        <>
          <MarkdownEditor value={body} onChange={setBody} ticketId={ticketId} rows={4} mentions />
          <Space style={{ marginTop: 8 }}>
            <Button type="primary" loading={editing} onClick={save}>Save</Button>
            <Button onClick={() => { setEditOpen(false); setBody(comment.body_md) }}>Cancel</Button>
          </Space>
        </>
      ) : (
        <Markdown>{comment.body_md}</Markdown>
      )}
    </div>
  )
}
