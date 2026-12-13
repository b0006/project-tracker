import { Alert, Button, Flex, Typography } from 'antd'
import { errorMessage, getErrorCode, getErrorKeys } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

// Each alert takes its copy from the error map (UI-SPEC "Validation and conflict errors"), never
// from the server's `detail`. AntD's Alert carries role="alert", so screen readers announce it.

/** 422 `unknown_ticket_keys`: the copy, then the keys from the body's `keys` field as code. */
export const UnknownKeysAlert = ({ error }: { error: unknown }) => {
  const { language } = useLanguageContext()
  const keys = getErrorKeys(error)
  return (
    <Alert
      type="error"
      showIcon
      title={errorMessage(getErrorCode(error), language)}
      description={
        keys.length > 0 ? (
          <Flex gap={8} wrap>
            {keys.map((k) => (
              <Text code key={k}>
                {k}
              </Text>
            ))}
          </Flex>
        ) : undefined
      }
    />
  )
}

/** 422 `report_too_long`: the counters past the limit are already red. */
export const ReportTooLongAlert = ({ error }: { error: unknown }) => {
  const { language } = useLanguageContext()
  return <Alert type="error" showIcon title={errorMessage(getErrorCode(error), language)} />
}

interface StaleProps {
  onCopy: () => void
  onReload: () => void
  reloading: boolean
}

/**
 * 409 `stale_draft`: someone else (another tab, an AI client) saved this draft. Autosave is
 * paused; Copy my text comes first so the member's words survive the reload.
 */
export const StaleDraftAlert = ({ onCopy, onReload, reloading }: StaleProps) => {
  const { language, t } = useLanguageContext()
  return (
    <Alert
      type="warning"
      showIcon
      title={errorMessage('stale_draft', language)}
      action={
        <Flex gap={8} wrap>
          <Button size="small" onClick={onCopy}>
            {t('report.copyMyText')}
          </Button>
          <Button size="small" loading={reloading} onClick={onReload}>
            {t('report.reloadDraft')}
          </Button>
        </Flex>
      }
    />
  )
}
