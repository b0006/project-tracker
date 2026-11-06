import { Button, Card, Empty, List, Space, Typography } from 'antd'
import { DeleteOutlined, FileOutlined } from '@ant-design/icons'
import { useDeleteAttachmentMutation, type Attachment } from '@/entities/Attachment'
import { API_BASE_URL, getAccessToken } from '@/shared/api'
import { useState } from 'react'

const { Text } = Typography

interface Props {
  attachments: Attachment[]
  onChanged?: () => void
}

/**
 * Attachments are served auth-gated (Bearer token required). Since <img src="…"> can't
 * attach headers, we fetch each image as a blob and render it from an object URL.
 * Non-image files get a simple link that opens in a new tab (browser will still need the token;
 * for the internal tool we accept that non-image attachments are download-via-blob as well).
 */
export const AttachmentsPanel = ({ attachments, onChanged }: Props) => {
  const [deleteAttachment] = useDeleteAttachmentMutation()

  if (attachments.length === 0) {
    return (
      <Card size="small" title="Attachments">
        <Empty description="No attachments." />
      </Card>
    )
  }

  return (
    <Card size="small" title={`Attachments (${attachments.length})`}>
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
                onClick={async () => {
                  await deleteAttachment(a.id).unwrap()
                  onChanged?.()
                }}
              />,
            ]}
          >
            {a.mime_type.startsWith('image/')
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
  const [url, setUrl] = useState<string | null>(null)

  if (url === null) {
    fetch(`${API_BASE_URL}${attachment.url}`, {
      headers: { Authorization: `Bearer ${getAccessToken() ?? ''}` },
    })
      .then((r) => r.blob())
      .then((b) => setUrl(URL.createObjectURL(b)))
      .catch(() => setUrl(''))
  }

  if (!url) return <Text type="secondary">Loading…</Text>
  return <img src={url} alt={attachment.filename} style={{ maxWidth: 200, borderRadius: 4 }} />
}

const AuthedDownload = ({ attachment }: { attachment: Attachment }) => {
  const download = async () => {
    const r = await fetch(`${API_BASE_URL}${attachment.url}`, {
      headers: { Authorization: `Bearer ${getAccessToken() ?? ''}` },
    })
    const b = await r.blob()
    const href = URL.createObjectURL(b)
    const link = document.createElement('a')
    link.href = href
    link.download = attachment.filename
    link.click()
    URL.revokeObjectURL(href)
  }
  return <a onClick={download} style={{ cursor: 'pointer' }}>{attachment.filename}</a>
}
