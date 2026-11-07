import { useRef, type ChangeEvent, type ClipboardEvent } from 'react'
import { App, Button, Input, Space } from 'antd'
import { PaperClipOutlined, UploadOutlined } from '@ant-design/icons'
import { useUploadAttachmentMutation } from '@/entities/Attachment'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  value: string
  onChange: (v: string) => void
  ticketId?: number
  commentId?: number
  rows?: number
  placeholder?: string
}

/**
 * Markdown textarea with clipboard-paste + drag-drop + "Attach file" button.
 * On paste of an image/file, it uploads to /attachments and inserts `![name](url)` (or link)
 * at the cursor position. Attachments go to either `ticket_id` or `comment_id`.
 */
export const MarkdownEditor = ({
  value,
  onChange,
  ticketId,
  commentId,
  rows = 6,
  placeholder = 'Write in markdown…',
}: Props) => {
  const { message } = App.useApp()
  const [upload, { isLoading }] = useUploadAttachmentMutation()
  const ref = useRef<{ resizableTextArea?: { textArea: HTMLTextAreaElement } }>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const insertAtCursor = (snippet: string) => {
    const ta = ref.current?.resizableTextArea?.textArea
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
      message.warning('Save the ticket/comment first, then paste attachments.')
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
      message.error(code ? errorMessage(code) : 'Upload failed')
    }
  }

  const handlePaste = async (ev: ClipboardEvent<HTMLTextAreaElement>) => {
    const items = Array.from(ev.clipboardData?.items ?? [])
    const file = items.find((it) => it.kind === 'file')?.getAsFile()
    if (file) {
      ev.preventDefault()
      await uploadFile(file)
    }
  }

  const handleFilePick = async (ev: ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0]
    if (file) await uploadFile(file)
    ev.target.value = ''
  }

  return (
    <div>
      <Input.TextArea
        ref={ref as never}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onPaste={handlePaste}
        rows={rows}
        placeholder={placeholder}
      />
      <Space style={{ marginTop: 6 }}>
        <Button
          size="small"
          icon={<PaperClipOutlined />}
          loading={isLoading}
          onClick={() => fileInputRef.current?.click()}
          disabled={ticketId === undefined && commentId === undefined}
        >
          Attach file
        </Button>
        <span style={{ color: '#999', fontSize: 12 }}>
          <UploadOutlined /> Paste a screenshot to upload inline
        </span>
      </Space>
      <input
        ref={fileInputRef}
        type="file"
        style={{ display: 'none' }}
        onChange={handleFilePick}
      />
    </div>
  )
}
