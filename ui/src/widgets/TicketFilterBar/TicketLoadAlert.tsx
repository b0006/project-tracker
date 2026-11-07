import { Alert, Button } from 'antd'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  error: unknown
  /** Drops `?cycle=` from the URL (the invalid cycle filter's action). */
  onShowAll: () => void
  /** Drops every filter, page and sort param (any other invalid value). */
  onClearAll: () => void
  onReload: () => void
  /**
   * The rows for these exact args are still on screen (a refetch of the same query failed, for
   * example after an edit or a Reload that failed again, WR-R2-04): the alert sits above them
   * and says they may be out of date, instead of claiming nothing loaded.
   */
  stale?: boolean
}

// A 400 or 422 means the request itself was refused: reloading sends it again and fails again.
const isInvalidRequest = (error: unknown) => {
  const status = (error as { status?: unknown } | undefined)?.status
  return status === 400 || status === 422
}

/**
 * The board's and the lists' load failure (UI-SPEC "Cycle filter"):
 * - an invalid `?cycle=` value is a warning with **Show all tickets**, which drops the cycle;
 * - any other value the server refuses (a 400 or a 422: `invalid_input`, a bad `assignee_id`,
 *   `page` or `pageSize` in a pasted link, …) is a warning whose **Show all tickets** clears every
 *   filter (WR-GAP-02);
 * - only a network error or a server error gets **Reload tickets**.
 */
export const TicketLoadAlert = ({ error, onShowAll, onClearAll, onReload, stale = false }: Props) => {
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
  if (isInvalidRequest(error)) {
    return (
      <Alert
        type="warning"
        showIcon
        title="This filter isn't valid."
        description="Part of the page address isn't a value the filters accept."
        action={<Button onClick={onClearAll}>Show all tickets</Button>}
        style={{ marginBottom: 16 }}
      />
    )
  }
  return (
    <Alert
      type={stale ? 'warning' : 'error'}
      showIcon
      title={stale ? "Couldn't refresh the tickets." : "Couldn't load tickets."}
      description={
        stale
          ? 'What you see may be out of date. Check your connection and try again.'
          : 'Check your connection and try again.'
      }
      action={<Button onClick={onReload}>Reload tickets</Button>}
      style={{ marginBottom: 16 }}
    />
  )
}
