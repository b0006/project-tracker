import {
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type ClipboardEvent,
  type DragEvent,
} from 'react'
import { useSelector } from 'react-redux'
import { App, Button, ConfigProvider, Flex, Input, Mentions, Space, Typography, theme } from 'antd'
import type { MentionsRef } from 'antd/es/mentions'
import { PaperClipOutlined, UploadOutlined } from '@ant-design/icons'
import { useUploadAttachmentMutation } from '@/entities/Attachment'
import { selectUser, useListUsersQuery } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

// The popup shows at most this many rows before it scrolls (UI-SPEC "Comment @ autocomplete").
const MENTION_ROWS = 8

interface Props {
  value: string
  onChange: (v: string) => void
  ticketId?: number
  commentId?: number
  rows?: number
  placeholder?: string
  /** Offer `@` autocomplete over active teammates (comment editors only, D-22 / U24). */
  mentions?: boolean
  /**
   * Offer uploads (the Attach file row, pasted and dropped files). `false` hides the row and
   * ignores files, with no warning: doc pages take images by URL only (Phase 5, no uploads).
   */
  attachments?: boolean
  /** id of a helper line that describes the textarea (`aria-describedby`). */
  describedBy?: string
  /** The textarea's own id, so a `<label htmlFor>` (Form.Item) names it. */
  id?: string
}

/**
 * Markdown textarea with clipboard-paste + drag-drop + "Attach file" button.
 * On paste of an image/file, it uploads to /attachments and inserts `![name](url)` (or link)
 * at the cursor position. Attachments go to either `ticket_id` or `comment_id`.
 *
 * With `mentions` it renders AntD `Mentions` instead of the plain textarea: typing `@` lists the
 * active users except me (matched on username or name, case-insensitively) and picking one
 * inserts `@username `. Enter while the popup is open picks the option and never submits. The
 * server alone decides who is notified (D-20); the UI does not validate typed mentions.
 */
export const MarkdownEditor = ({
  value,
  onChange,
  ticketId,
  commentId,
  rows = 6,
  placeholder,
  mentions = false,
  attachments = true,
  describedBy,
  id,
}: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const placeholderText = placeholder ?? t('docs.mdPlaceholder')
  const [upload, { isLoading }] = useUploadAttachmentMutation()
  const ref = useRef<{ resizableTextArea?: { textArea: HTMLTextAreaElement } }>(null)
  const mentionsRef = useRef<MentionsRef>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const me = useSelector(selectUser)
  const { data: users, isLoading: usersLoading } = useListUsersQuery(undefined, {
    skip: !mentions,
  })
  const [query, setQuery] = useState('')

  const teammates = useMemo(
    () => (users ?? []).filter((u) => u.is_active && u.id !== me?.id),
    [users, me?.id],
  )
  const nameByUsername = useMemo(
    () => new Map(teammates.map((u) => [u.username, u.name])),
    [teammates],
  )
  const options = useMemo(
    () =>
      teammates.map((u) => ({
        value: u.username,
        key: String(u.id),
        label: (
          <Flex gap={8} align="center">
            <UserAvatar name={u.name} size={20} color={u.avatar_color} />
            <Text strong>{u.name}</Text>
            <Text type="secondary">@{u.username}</Text>
          </Flex>
        ),
      })),
    [teammates],
  )

  const textarea = (): HTMLTextAreaElement | null | undefined =>
    mentions
      ? mentionsRef.current?.nativeElement?.querySelector('textarea')
      : ref.current?.resizableTextArea?.textArea

  const insertAtCursor = (snippet: string) => {
    const ta = textarea()
    if (!ta) {
      onChange(value + snippet)
      return
    }
    const start = ta.selectionStart ?? value.length
    const end = ta.selectionEnd ?? value.length
    const next = value.slice(0, start) + snippet + value.slice(end)
    onChange(next)
    // Restore cursor after the insertion
    queueMicrotask(() => {
      const pos = start + snippet.length
      ta.focus()
      ta.setSelectionRange(pos, pos)
    })
  }

  const uploadFile = async (file: File): Promise<void> => {
    if (ticketId === undefined && commentId === undefined) {
      message.warning(t('docs.attachFirst'))
      return
    }
    try {
      const res = await upload({ file, ticket_id: ticketId, comment_id: commentId }).unwrap()
      const isImage = (res.mime_type ?? '').startsWith('image/')
      const snippet = isImage
        ? `\n\n![${res.filename}](${res.url})\n`
        : `\n\n[${res.filename}](${res.url})\n`
      insertAtCursor(snippet)
    } catch (e: unknown) {
      // Mapped copy only; the server's raw `detail` is never shown (UI-SPEC error map, T-01-31).
      const code = getErrorCode(e)
      message.error(code ? errorMessage(code, language) : t('docs.uploadFailed'))
    }
  }

  const handlePaste = async (ev: ClipboardEvent<HTMLTextAreaElement>) => {
    // Without attachments a pasted file is left to the browser (a textarea drops it), so text
    // that came along with it still pastes.
    if (!attachments) return
    const items = Array.from(ev.clipboardData?.items ?? [])
    const file = items.find((it) => it.kind === 'file')?.getAsFile()
    if (file) {
      ev.preventDefault()
      await uploadFile(file)
    }
  }

  const handleDrop = (ev: DragEvent<HTMLTextAreaElement>) => {
    // Without attachments a file dropped on the textarea is ignored (the browser would otherwise
    // open it in the tab, away from the unsaved text). With attachments the behavior is unchanged.
    if (!attachments && ev.dataTransfer?.files?.length) ev.preventDefault()
  }

  const handleFilePick = async (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0]
    if (file) await uploadFile(file)
    ev.target.value = ''
  }

  return (
    <div>
      {mentions ? (
        <ConfigProvider
          theme={{
            components: {
              Mentions: { dropdownHeight: MENTION_ROWS * token.controlHeight + token.paddingXXS * 2 },
            },
          }}
        >
          <Mentions
            ref={mentionsRef}
            value={value}
            onChange={onChange}
            onPaste={handlePaste}
            onDrop={handleDrop}
            onSearch={(text) => setQuery(text)}
            rows={rows}
            placeholder={placeholderText}
            id={id}
            aria-describedby={describedBy}
            prefix="@"
            split=" "
            loading={usersLoading}
            options={options}
            filterOption={(input, option) => {
              const q = input.toLowerCase()
              const username = option.value ?? ''
              const name = nameByUsername.get(username) ?? ''
              return username.toLowerCase().includes(q) || name.toLowerCase().includes(q)
            }}
            notFoundContent={t('docs.noTeammateMatch', { query })}
          />
        </ConfigProvider>
      ) : (
        <Input.TextArea
          ref={ref as never}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onPaste={handlePaste}
          onDrop={handleDrop}
          rows={rows}
          placeholder={placeholderText}
          id={id}
          aria-describedby={describedBy}
        />
      )}
      {attachments && (
        <>
          <Space style={{ marginTop: 8 }}>
            <Button
              size="small"
              icon={<PaperClipOutlined />}
              loading={isLoading}
              onClick={() => fileInputRef.current?.click()}
              disabled={ticketId === undefined && commentId === undefined}
            >
              {t('docs.attachFile')}
            </Button>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              <UploadOutlined /> {t('docs.pasteHint')}
            </Text>
          </Space>
          <input
            ref={fileInputRef}
            type="file"
            style={{ display: 'none' }}
            onChange={handleFilePick}
          />
        </>
      )}
    </div>
  )
}
