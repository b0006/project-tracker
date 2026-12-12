import { useState } from 'react'
import { Alert, Button, Input, Modal, Space, Typography } from 'antd'
import { CopyOutlined } from '@ant-design/icons'
import { useIssueApiTokenMutation } from '@/entities/ApiToken'
import { useLanguageContext } from '@/shared/lib/language'
import { App } from 'antd'

const { Text, Paragraph } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

export const IssueApiTokenModal = ({ open, onClose }: Props) => {
  const { message } = App.useApp()
  const { t } = useLanguageContext()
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
    message.success(t('apiToken.copied'))
  }

  return (
    <Modal
      open={open}
      onCancel={reset}
      title={t('apiToken.title')}
      footer={
        token
          ? <Button type="primary" onClick={reset}>{t('apiToken.saved')}</Button>
          : <Space>
              <Button onClick={reset}>{t('apiToken.cancel')}</Button>
              <Button type="primary" onClick={onSubmit} loading={isLoading} disabled={!name.trim()}>
                {t('apiToken.issue')}
              </Button>
            </Space>
      }
      closable={!token}
      maskClosable={!token}
    >
      {!token ? (
        <>
          <Paragraph type="secondary">{t('apiToken.intro')}</Paragraph>
          <Input
            autoFocus
            placeholder={t('apiToken.namePlaceholder')}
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
            message={t('apiToken.copyNow')}
            style={{ marginBottom: 12 }}
          />
          <Input.TextArea value={token} readOnly rows={3} style={{ fontFamily: 'monospace' }} />
          <Button style={{ marginTop: 8 }} icon={<CopyOutlined />} onClick={copy}>{t('apiToken.copy')}</Button>
          <Paragraph type="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
            {t('apiToken.useWith')} <Text code>{'Authorization: Bearer <token>'}</Text>
          </Paragraph>
        </>
      )}
    </Modal>
  )
}
