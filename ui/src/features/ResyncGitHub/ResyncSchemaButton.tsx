import { useRef, useState } from 'react'
import { App, Button } from 'antd'
import { SyncOutlined } from '@ant-design/icons'
import { useResyncDbSchemaMutation } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  /** The card disables it while the page is off or a check is already pending. */
  disabled?: boolean
}

/**
 * The lead's Resync schema button on /github (Phase 11, D-16). It only asks the worker to check
 * the database schema page on its next tick (the server never calls GitHub for it), so there is
 * no confirm. A success says so and refetches the GitHub status and the jobs (`entities/GitHub`
 * cache tags), which then show the check as pending; 409 `db_schema_off` and 429 `rate_limited`
 * (the 30-second floor) show their copy. One request at a time: a synchronous ref ignores clicks
 * while one is in flight, and the button stays disabled until it answers.
 */
export const ResyncSchemaButton = ({ disabled = false }: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [resync] = useResyncDbSchemaMutation()
  const busyRef = useRef(false)
  const [busy, setBusy] = useState(false)

  const ask = () => {
    if (busyRef.current) return
    busyRef.current = true
    setBusy(true)
    void resync()
      .unwrap()
      .then(() => {
        message.success(t('github.schemaQueued'))
      })
      .catch((e: unknown) => {
        message.error(errorMessage(getErrorCode(e), language))
      })
      .finally(() => {
        busyRef.current = false
        setBusy(false)
      })
  }

  return (
    <Button
      size="small"
      icon={<SyncOutlined aria-hidden />}
      onClick={ask}
      disabled={disabled || busy}
    >
      {t('github.resyncSchema')}
    </Button>
  )
}
