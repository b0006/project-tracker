import { useState, type ReactNode } from 'react'
import { App, Button, Input, Space, Typography } from 'antd'
import { EditOutlined } from '@ant-design/icons'
import { usePatchTicketMutation, type Ticket } from '@/entities/Ticket'
import { MarkdownEditor } from '@/features/MarkdownEditor'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'

const { Title } = Typography

interface Props {
  ticket: Ticket
  /** Header actions left of Edit. A slot, because a feature must not import another feature. */
  actions?: ReactNode
  /** A meta row 8px under the title row (the page puts the badges and the cycle link here). */
  meta?: ReactNode
}

export const TitleAndBody = ({ ticket, actions, meta }: Props) => {
  const { message } = App.useApp()
  const { t } = useLanguageContext()
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(ticket.title)
  const [body, setBody] = useState(ticket.body_md)
  const [patch, { isLoading }] = usePatchTicketMutation()

  const start = () => {
    setTitle(ticket.title)
    setBody(ticket.body_md)
    setEditing(true)
  }

  const save = async () => {
    if (!title.trim()) {
      message.warning(t('ticket.titleRequired'))
      return
    }
    try {
      await patch({ id: ticket.id, patch: { title, body_md: body } }).unwrap()
      setEditing(false)
    } catch {
      message.error(t('ticket.saveFailed'))
    }
  }

  if (editing) {
    return (
      <div>
        <Input
          size="large"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          style={{ marginBottom: 12 }}
          placeholder={t('list.col.title')}
        />
        <MarkdownEditor value={body} onChange={setBody} ticketId={ticket.id} rows={12} />
        <Space style={{ marginTop: 12 }}>
          <Button type="primary" loading={isLoading} onClick={save}>{t('settings.save')}</Button>
          <Button onClick={() => setEditing(false)}>{t('apiToken.cancel')}</Button>
        </Space>
      </div>
    )
  }

  return (
    <div>
      {/* The row wraps: on a narrow screen the title keeps the whole width (it may shrink, so it
          never wraps a letter per line) and Copy branch / Edit drop to the line below. */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 8,
          marginBottom: 8,
        }}
      >
        <Title level={3} style={{ margin: 0, flex: '1 1 240px', minWidth: 0, overflowWrap: 'anywhere' }}>
          {ticket.key} — {ticket.title}
        </Title>
        <Space size={8} wrap>
          {actions}
          <Button icon={<EditOutlined />} onClick={start}>{t('ticket.edit')}</Button>
        </Space>
      </div>
      {meta && <div style={{ marginBottom: 8 }}>{meta}</div>}
      <Markdown>{ticket.body_md}</Markdown>
    </div>
  )
}
