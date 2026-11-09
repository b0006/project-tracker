import { useState } from 'react'
import { App, Select } from 'antd'
import {
  TZ_STATUSES,
  TZ_STATUS_WORD,
  useUpdateTzItemMutation,
  type TzItemRow,
  type TzStatus,
} from '@/entities/TzItem'
import { errorMessage, getErrorCode } from '@/shared/api'
import { statusChangedMessage } from './statusChange'

const OPTIONS = TZ_STATUSES.map((value) => ({ value, label: TZ_STATUS_WORD[value] }))

interface Props {
  item: TzItemRow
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
 * back to the server's status on a failure.
 */
export const TzStatusSelect = ({ item }: Props) => {
  const { message } = App.useApp()
  const [updateTzItem, { isLoading }] = useUpdateTzItemMutation()
  const [sent, setSent] = useState<Sent | null>(null)
  // The server's row moved on (the refetch landed, or someone else changed it): show it.
  if (sent !== null && item.status !== sent.over) setSent(null)
  const value = sent !== null && item.status === sent.over ? sent.status : item.status
  const { code } = item

  const onChange = async (status: TzStatus) => {
    setSent({ status, over: item.status })
    try {
      await updateTzItem({ code, tzItemPatch: { status } }).unwrap()
      message.success(statusChangedMessage(code, status))
    } catch (error) {
      setSent(null)
      message.error(errorMessage(getErrorCode(error)))
    }
  }

  return (
    <Select<TzStatus>
      aria-label={`Status of ${code}`}
      value={value as TzStatus}
      options={OPTIONS}
      onChange={(status) => void onChange(status)}
      loading={isLoading}
      disabled={isLoading}
      style={{ width: 160 }}
    />
  )
}
