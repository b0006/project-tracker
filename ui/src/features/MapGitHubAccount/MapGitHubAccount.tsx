import { useMemo, useRef, useState } from 'react'
import { App, Button, Grid, Select } from 'antd'
import { StopOutlined, UserSwitchOutlined } from '@ant-design/icons'
import {
  useDismissUnmappedAccountMutation,
  useMapUnmappedAccountMutation,
  type UnmappedAccountRow,
} from '@/entities/GitHub'
import { useListUsersQuery } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

/** The most suggestion buttons a row shows (UI-SPEC "Unmapped GitHub accounts"). */
const MAX_SUGGESTIONS = 3

interface MapTarget {
  user_id: number
  name: string
  /** The teammate's current handle; a different one asks before it is replaced. */
  github_login?: string | null
}

interface RowProps {
  account: UnmappedAccountRow
  /** Another request of the same row is running: every control of that row waits (Contract 6). */
  disabled?: boolean
  /** Reports this control's request to the row, which disables its other controls meanwhile. */
  onBusyChange?: (busy: boolean) => void
}

const sameLogin = (a: string, b: string) => a.toLowerCase() === b.toLowerCase()

/**
 * Maps one account to a teammate (D-21, UI-SPEC Contract 6). When the teammate already has a
 * different handle, `modal.confirm` asks first (the only surprising effect, U21): **Keep** sends
 * nothing, **Replace handle** stays loading until the server answers. Otherwise it maps at once.
 * The ref stops a double click before the disabled state has rendered. Success and failure both
 * refetch the unmapped list, the users table and the GitHub status (`entities/GitHub` cache tags),
 * so the mapped row leaves and a stale one (`unmapped_account_not_found`) goes too.
 */
const useMapAccount = (account: UnmappedAccountRow, onBusyChange?: (busy: boolean) => void) => {
  const { message, modal } = App.useApp()
  const { language, t } = useLanguageContext()
  const [mapAccount] = useMapUnmappedAccountMutation()
  const inFlight = useRef(false)
  const [pendingId, setPendingId] = useState<number | null>(null)

  const send = async (target: MapTarget) => {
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
        t('github.mappedToast', { login: account.login, name: target.name }),
      )
    } catch (e) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      inFlight.current = false
      setPendingId(null)
      onBusyChange?.(false)
    }
  }

  const map = (target: MapTarget) => {
    const old = target.github_login
    if (!old || sameLogin(old, account.login)) {
      void send(target)
      return
    }
    modal.confirm({
      title: t('github.replaceHandleTitle', { name: target.name }),
      content: t('github.replaceHandleBody', { name: target.name, old, login: account.login }),
      okText: t('github.replaceHandle'),
      cancelText: t('github.keepHandle', { login: old }),
      onOk: () => send(target),
    })
  }

  return { map, pendingId }
}

/** Small controls on a desktop row, the 32px touch height below `md` (Phase 2 touch rule). */
const useRowControlSize = () => (Grid.useBreakpoint().md === false ? 'middle' : 'small')

/**
 * Up to three **Map to {Name}** buttons for an unmapped account, in the server's order (D-21,
 * UI-SPEC U21). One click maps, after the replace confirm when needed. The caller renders
 * "No likely match." when there are none.
 */
export const MapToButtons = ({ account, disabled = false, onBusyChange }: RowProps) => {
  const size = useRowControlSize()
  const { t } = useLanguageContext()
  const { map, pendingId } = useMapAccount(account, onBusyChange)

  return (
    <>
      {account.suggestions.slice(0, MAX_SUGGESTIONS).map((s) => (
        <Button
          key={s.user_id}
          size={size}
          icon={<UserSwitchOutlined />}
          aria-label={t('github.mapAria', { login: account.login, name: s.name })}
          loading={pendingId === s.user_id}
          disabled={disabled && pendingId !== s.user_id}
          onClick={() => map(s)}
        >
          {t('github.mapTo', { name: s.name })}
        </Button>
      ))}
    </>
  )
}

interface SelectProps extends RowProps {
  /** Full row width on a phone (UI-SPEC Responsive, Users). */
  block?: boolean
}

/**
 * **Someone else…**: every active teammate (the users list never holds the built-in GitHub
 * account), searchable by name, for a wrong or missing suggestion (U21). Choosing maps at once,
 * with the same replace confirm. A teammate whose handle is this login already is left out. The
 * Select remounts after each choice, so it shows its placeholder again.
 */
export const MapToSelect = ({ account, disabled = false, onBusyChange, block }: SelectProps) => {
  const size = useRowControlSize()
  const { t } = useLanguageContext()
  const { data: users } = useListUsersQuery()
  const { map, pendingId } = useMapAccount(account, onBusyChange)
  const [resetKey, setResetKey] = useState(0)

  const teammates = useMemo(
    () =>
      (users ?? [])
        .filter((u) => u.is_active && !(u.github_login && sameLogin(u.github_login, account.login)))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [users, account.login],
  )

  return (
    <Select<number>
      key={resetKey}
      aria-label={t('github.mapSomeoneElseAria', { login: account.login })}
      placeholder={t('github.someoneElse')}
      size={size}
      showSearch
      optionFilterProp="label"
      options={teammates.map((u) => ({ value: u.id, label: u.name }))}
      loading={pendingId !== null}
      disabled={disabled || pendingId !== null}
      style={block ? { width: '100%' } : { minWidth: 180 }}
      onChange={(id) => {
        const user = teammates.find((u) => u.id === id)
        setResetKey((k) => k + 1)
        if (user) map({ user_id: user.id, name: user.name, github_login: user.github_login })
      }}
    />
  )
}

/**
 * **Dismiss account** (text, `StopOutlined`, U22): no confirm, the row leaves and is not shown
 * again in this phase. Its activity keeps moving tickets, credited to GitHub. A success or a
 * failure refetches the unmapped list and the GitHub status; no user changes.
 */
export const DismissAccountButton = ({ account, disabled = false, onBusyChange }: RowProps) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const size = useRowControlSize()
  const [dismissAccount, { isLoading }] = useDismissUnmappedAccountMutation()
  const inFlight = useRef(false)

  const dismiss = async () => {
    if (inFlight.current) return
    inFlight.current = true
    onBusyChange?.(true)
    try {
      await dismissAccount({ accountId: account.id }).unwrap()
      message.success(
        t('github.dismissedToast', { login: account.login }),
      )
    } catch (e) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      inFlight.current = false
      onBusyChange?.(false)
    }
  }

  return (
    <Button
      type="text"
      size={size}
      icon={<StopOutlined />}
      aria-label={t('github.dismissAria', { login: account.login })}
      loading={isLoading}
      disabled={disabled && !isLoading}
      onClick={() => void dismiss()}
    >
      {t('github.dismissAccount')}
    </Button>
  )
}
