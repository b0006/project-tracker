import { useState } from 'react'
import { App, Select } from 'antd'
import {
  TZ_STATUSES,
  tzStatusWord,
  useUpdateTzItemMutation,
  type TzItemRow,
  type TzStatus,
} from '@/entities/TzItem'
import { useLanguageContext } from '@/shared/lib/language'
import { statusChangeError, statusChangedMessage } from './statusChange'

interface Props {
  item: TzItemRow
  /** Accept suggestion is sending a change on the same row. */
  disabled?: boolean
  /** Tells the row the PATCH started or ended, so its Accept suggestion disables meanwhile. */
  onPendingChange?: (pending: boolean) => void
}

/**
 * The lead's status control on an item row (D-05, UI-SPEC Contract 4, U13): a change PATCHes
 * `{status}` at once, with no confirm and no revision (last write wins). While the request runs
 * the Select shows the status being sent, loading and disabled. Then it shows the server's
 * status: the PATCH answer is written into the cached row at once (entities/TzItem), and the
 * refetch after it brings whatever the server holds by then, even when someone set the old status
 * back meanwhile (ui-features IN-01). On a failure the toast says why and the row is unchanged.
 * It disables too while the row's Accept suggestion runs.
 */
export const TzStatusSelect = ({ item, disabled = false, onPendingChange }: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [updateTzItem, { isLoading }] = useUpdateTzItemMutation()
  const [sending, setSending] = useState<TzStatus | null>(null)
  const { code } = item
  const options = TZ_STATUSES.map((value) => ({
    value,
    label: tzStatusWord(value, language),
  }))

  const onChange = async (status: TzStatus) => {
    setSending(status)
    onPendingChange?.(true)
    try {
      await updateTzItem({ code, tzItemPatch: { status } }).unwrap()
      message.success(statusChangedMessage(code, status, language))
    } catch (error) {
      message.error(statusChangeError(error, language))
    } finally {
      setSending(null)
      onPendingChange?.(false)
    }
  }

  return (
    <Select<TzStatus>
      aria-label={t('tz.statusAria', { code })}
      value={(sending ?? item.status) as TzStatus}
      options={options}
      onChange={(status) => void onChange(status)}
      loading={isLoading}
      disabled={isLoading || disabled}
      style={{ width: 160 }}
    />
  )
}
