import { useEffect, useState } from 'react'
import { Alert, Card, Spin, Typography } from 'antd'
import { api } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

interface HealthResponse {
  status: string
  service: string
}

export const HealthPage = () => {
  const { t } = useLanguageContext()
  const [state, setState] = useState<
    { kind: 'loading' } | { kind: 'ok'; data: HealthResponse } | { kind: 'error'; err: string }
  >({ kind: 'loading' })

  useEffect(() => {
    fetch(api('/health'))
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json() as Promise<HealthResponse>
      })
      .then((data) => setState({ kind: 'ok', data }))
      .catch((err) => setState({ kind: 'error', err: String(err) }))
  }, [])

  return (
    <div style={{ display: 'grid', placeItems: 'center', minHeight: '100vh', padding: 24, background: '#f5f5f5' }}>
      <Card style={{ width: '100%', maxWidth: 420 }}>
        <Title level={4}>{t('common.apiHealth')}</Title>
        {state.kind === 'loading' && <Spin />}
        {state.kind === 'ok' && (
          <Alert
            type="success"
            message={`${state.data.status} — ${state.data.service}`}
          />
        )}
        {state.kind === 'error' && (
          <Alert type="error" message={t('common.apiUnreachable')} description={<Text code>{state.err}</Text>} />
        )}
      </Card>
    </div>
  )
}
