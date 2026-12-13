import { App, Button, Card, Empty, List, Space, Typography } from 'antd'
import { DeleteOutlined, FileOutlined } from '@ant-design/icons'
import { useDeleteAttachmentMutation, type Attachment } from '@/entities/Attachment'
import { API_BASE_URL, errorMessage, getAccessToken, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { useEffect, useState } from 'react'

const { Text } = Typography

// Only these server-sanitised types get an inline preview (D-22). The server sniffs the bytes, so
// an SVG or HTML file never arrives with an image/* type in this set and is never rendered.
const INLINE_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp'])

interface Props {
  attachments: Attachment[]
  onChanged?: () => void
}

/**
 * Attachments are served auth-gated (Bearer token required). Since <img src="…"> can't
 * attach headers, we fetch each allowlisted image as a blob and render it from an object URL.
 * Non-image files get a simple link that opens in a new tab (browser will still need the token;
 * for the internal tool we accept that non-image attachments are download-via-blob as well).
 */
export const AttachmentsPanel = ({ attachments, onChanged }: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [deleteAttachment] = useDeleteAttachmentMutation()

  const remove = async (id: number) => {
    try {
      await deleteAttachment(id).unwrap()
      onChanged?.()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  if (attachments.length === 0) {
    return (
      <Card size="small" title={t('attachment.title')}>
        <Empty description={t('attachment.empty')} />
      </Card>
    )
  }

  return (
    <Card size="small" title={t('attachment.titleCount', { count: attachments.length })}>
      <List
        size="small"
        dataSource={attachments}
        renderItem={(a) => (
          <List.Item
            actions={[
              <Button
                key="del"
                danger
                size="small"
                icon={<DeleteOutlined />}
                aria-label={t('attachment.deleteAria', { name: a.filename })}
                onClick={() => void remove(a.id)}
              />,
            ]}
          >
            {INLINE_IMAGE_TYPES.has(a.mime_type)
              ? <AuthedImage attachment={a} />
              : (
                <Space>
                  <FileOutlined />
                  <AuthedDownload attachment={a} />
                </Space>
              )}
            <Text type="secondary" style={{ marginLeft: 12, fontSize: 12 }}>
              {formatBytes(a.size_bytes)}
            </Text>
          </List.Item>
        )}
      />
    </Card>
  )
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

const AuthedImage = ({ attachment }: { attachment: Attachment }) => {
  const { t } = useLanguageContext()
  // Keyed by the attachment URL so a changed attachment shows "Loading…" again without a
  // synchronous reset in the effect. `src: null` means the fetch failed.
  const [loaded, setLoaded] = useState<{ key: string; src: string | null } | null>(null)
  const key = `${attachment.url}|${attachment.mime_type}`

  useEffect(() => {
    const controller = new AbortController()
    let objectUrl: string | null = null
    fetch(`${API_BASE_URL}${attachment.url}`, {
      headers: { Authorization: `Bearer ${getAccessToken() ?? ''}` },
      signal: controller.signal,
    })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.arrayBuffer()
      })
      .then((buf) => {
        if (controller.signal.aborted) return
        // Type the blob from the server-sanitised mime, never from anything the uploader sent.
        objectUrl = URL.createObjectURL(new Blob([buf], { type: attachment.mime_type }))
        setLoaded({ key, src: objectUrl })
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoaded({ key, src: null })
      })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [key, attachment.url, attachment.mime_type])

  if (loaded?.key !== key) return <Text type="secondary">{t('attachment.loading')}</Text>
  if (!loaded.src) return <Text type="secondary">{attachment.filename}</Text>
  return <img src={loaded.src} alt={attachment.filename} style={{ maxWidth: 200, borderRadius: 4 }} />
}

const AuthedDownload = ({ attachment }: { attachment: Attachment }) => {
  const { message } = App.useApp()
  const { language } = useLanguageContext()
  const download = async () => {
    try {
      const r = await fetch(`${API_BASE_URL}${attachment.url}`, {
        headers: { Authorization: `Bearer ${getAccessToken() ?? ''}` },
      })
      // Never save an error body under the attachment's name. Map it like an RTK error.
      if (!r.ok) {
        const data: unknown = await r.json().catch(() => undefined)
        throw { status: r.status, data }
      }
      const href = URL.createObjectURL(await r.blob())
      const link = Object.assign(document.createElement('a'), { href, download: attachment.filename })
      document.body.appendChild(link)
      link.click()
      link.remove()
      // Revoke on the next tick: revoking synchronously can cancel the download (Safari, Firefox).
      setTimeout(() => URL.revokeObjectURL(href), 0)
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e) ?? (e instanceof TypeError ? 'network_error' : undefined), language))
    }
  }
  return <a onClick={() => void download()} style={{ cursor: 'pointer' }}>{attachment.filename}</a>
}
