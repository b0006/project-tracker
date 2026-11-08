import { useRef, useState } from 'react'
import { App, Button, Grid } from 'antd'
import { UserSwitchOutlined } from '@ant-design/icons'
import { useMapUnmappedAccountMutation, type UnmappedAccountRow } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'

/** The most suggestion buttons a row shows (UI-SPEC "Unmapped GitHub accounts"). */
const MAX_SUGGESTIONS = 3

interface MapTarget {
  user_id: number
  name: string
}

interface RowProps {
  account: UnmappedAccountRow
  /** Another request of the same row is running: every control of that row waits (Contract 6). */
  disabled?: boolean
  /** Reports this control's request to the row, which disables its other controls meanwhile. */
  onBusyChange?: (busy: boolean) => void
}

/**
 * Sends the map request for one account and shows its toast. The ref stops a double click before
 * the disabled state has rendered. Success and failure both refetch the unmapped list, the users
 * table and the GitHub status (`entities/GitHub` cache tags), so the mapped row leaves.
 */
const useMapAccount = (account: UnmappedAccountRow, onBusyChange?: (busy: boolean) => void) => {
  const { message } = App.useApp()
  const [mapAccount] = useMapUnmappedAccountMutation()
  const inFlight = useRef(false)
  const [pendingId, setPendingId] = useState<number | null>(null)

  const map = async (target: MapTarget) => {
    if (inFlight.current) return
    inFlight.current = true
    setPendingId(target.user_id)
    onBusyChange?.(true)
    try {
      await mapAccount({
        accountId: account.id,
        mapUnmappedRequest: { user_id: target.user_id },
      }).unwrap()
      message.success(
        `@${account.login} is now mapped to ${target.name}. Their next GitHub activity is credited to them.`,
      )
    } catch (e) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
      setPendingId(null)
      onBusyChange?.(false)
    }
  }

  return { map, pendingId }
}

/** Small buttons on a desktop row, the 32px touch height below `md` (Phase 2 touch rule). */
const useRowControlSize = () => (Grid.useBreakpoint().md === false ? 'middle' : 'small')

/**
 * Up to three **Map to {Name}** buttons for an unmapped account, in the server's order (D-21,
 * UI-SPEC U21). A click maps at once. The caller renders "No likely match." when there are none.
 */
export const MapToButtons = ({ account, disabled = false, onBusyChange }: RowProps) => {
  const size = useRowControlSize()
  const { map, pendingId } = useMapAccount(account, onBusyChange)

  return (
    <>
      {account.suggestions.slice(0, MAX_SUGGESTIONS).map((s) => (
        <Button
          key={s.user_id}
          size={size}
          icon={<UserSwitchOutlined />}
          aria-label={`Map @${account.login} to ${s.name}`}
          loading={pendingId === s.user_id}
          disabled={disabled && pendingId !== s.user_id}
          onClick={() => void map(s)}
        >
          {`Map to ${s.name}`}
        </Button>
      ))}
    </>
  )
}
