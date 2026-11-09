import { useState } from 'react'
import { App, Select } from 'antd'
import {
  TZ_STATUSES,
  TZ_STATUS_WORD,
  useUpdateTzItemMutation,
  type TzItemRow,
  type TzStatus,
} from '@/entities/TzItem'
import { statusChangeError, statusChangedMessage } from './statusChange'

const OPTIONS = TZ_STATUSES.map((value) => ({ value, label: TZ_STATUS_WORD[value] }))

interface Props {
  item: TzItemRow
  /** Accept suggestion is sending a change on the same row. */
  disabled?: boolean
  /** Tells the row the PATCH started or ended, so its Accept suggestion disables meanwhile. */
  onPendingChange?: (pending: boolean) => void
}

/** The status on its way to the server, and the server's status it replaces. */
interface Sent {
  status: TzStatus
  over: string
}

/**
 * The lead's status control on an item row (D-05, UI-SPEC Contract 4, U13): a change PATCHes
 * `{status}` at once, with no confirm and no revision (last write wins). While the request runs
 * the Select shows the status being sent, loading and disabled; it keeps showing it until the
 * server's row moves (the PATCH invalidates the item lists, so the refetch brings it), and goes
 * back to the server's status on a failure, with the code's line as a toast. It disables too while
 * the row's Accept suggestion runs.
 */
export const TzStatusSelect = ({ item, disabled = false, onPendingChange }: Props) => {
  const { message } = App.useApp()
  const [updateTzItem, { isLoading }] = useUpdateTzItemMutation()
  const [sent, setSent] = useState<Sent | null>(null)
  // The server's row moved on (the refetch landed, or someone else changed it): show it.
  if (sent !== null && item.status !== sent.over) setSent(null)
  const value = sent !== null && item.status === sent.over ? sent.status : item.status
  const { code } = item

  const onChange = async (status: TzStatus) => {
    setSent({ status, over: item.status })
    onPendingChange?.(true)
    try {
      await updateTzItem({ code, tzItemPatch: { status } }).unwrap()
      message.success(statusChangedMessage(code, status))
    } catch (error) {
      setSent(null)
      message.error(statusChangeError(error))
    } finally {
      onPendingChange?.(false)
    }
  }

  return (
    <Select<TzStatus>
      aria-label={`Status of ${code}`}
      value={value as TzStatus}
      options={OPTIONS}
      onChange={(status) => void onChange(status)}
      loading={isLoading}
      disabled={isLoading || disabled}
      style={{ width: 160 }}
    />
  )
}
