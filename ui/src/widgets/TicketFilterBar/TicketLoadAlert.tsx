import { Alert, Button } from 'antd'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  error: unknown
  /** Drops `?cycle=` from the URL (the invalid-filter action). */
  onShowAll: () => void
  onReload: () => void
}

/**
 * The board's and the lists' load failure (UI-SPEC "Cycle filter"): an invalid `?cycle=` value is a
 * warning with **Show all tickets**; anything else is the error with **Reload tickets**.
 */
export const TicketLoadAlert = ({ error, onShowAll, onReload }: Props) => {
  const code = getErrorCode(error)
  if (code === 'invalid_cycle_key') {
    return (
      <Alert
        type="warning"
        showIcon
        title="That cycle filter isn't valid."
        description={errorMessage(code)}
        action={<Button onClick={onShowAll}>Show all tickets</Button>}
        style={{ marginBottom: 16 }}
      />
    )
  }
  return (
    <Alert
      type="error"
      showIcon
      title="Couldn't load tickets."
      description="Check your connection and try again."
      action={<Button onClick={onReload}>Reload tickets</Button>}
      style={{ marginBottom: 16 }}
    />
  )
}
