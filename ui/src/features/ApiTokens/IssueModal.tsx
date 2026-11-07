import { useState } from 'react'
import { Alert, Button, Input, Modal, Space, Typography } from 'antd'
import { CopyOutlined } from '@ant-design/icons'
import { useIssueApiTokenMutation } from '@/entities/ApiToken'
import { App } from 'antd'

const { Text, Paragraph } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

export const IssueApiTokenModal = ({ open, onClose }: Props) => {
  const { message } = App.useApp()
  const [issue, { isLoading }] = useIssueApiTokenMutation()
  const [name, setName] = useState('')
  const [token, setToken] = useState<string | null>(null)

  const reset = () => {
    setName('')
    setToken(null)
    onClose()
  }

  const onSubmit = async () => {
    if (!name.trim()) return
    const req = issue({ name: name.trim() })
    // The raw token is shown once from component state; never keep it in the mutation cache.
    const res = await req.unwrap().finally(() => req.reset())
    setToken(res.token)
  }

  const copy = async () => {
    if (!token) return
    await navigator.clipboard.writeText(token)
    message.success('Copied to clipboard')
  }

  return (
    <Modal
      open={open}
      onCancel={reset}
      title="Issue API token"
      footer={
        token
          ? <Button type="primary" onClick={reset}>I've saved the token</Button>
          : <Space>
              <Button onClick={reset}>Cancel</Button>
              <Button type="primary" onClick={onSubmit} loading={isLoading} disabled={!name.trim()}>
                Issue
              </Button>
            </Space>
      }
      closable={!token}
      maskClosable={!token}
    >
      {!token ? (
        <>
          <Paragraph type="secondary">
            Name this token so you recognize it in the list later (e.g. "claude-code", "my-laptop").
            The token's raw value is shown ONCE — copy it immediately.
          </Paragraph>
          <Input
            autoFocus
            placeholder="Token name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            onPressEnter={onSubmit}
          />
        </>
      ) : (
        <>
          <Alert
            type="warning"
            showIcon
            message="Copy this now — it won't be shown again."
            style={{ marginBottom: 12 }}
          />
          <Input.TextArea value={token} readOnly rows={3} style={{ fontFamily: 'monospace' }} />
          <Button style={{ marginTop: 8 }} icon={<CopyOutlined />} onClick={copy}>Copy</Button>
          <Paragraph type="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
            Use with: <Text code>{'Authorization: Bearer <token>'}</Text>
          </Paragraph>
        </>
      )}
    </Modal>
  )
}
