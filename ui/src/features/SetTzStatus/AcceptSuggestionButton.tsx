import { App, Button, Grid } from 'antd'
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
  /** Tells the row the PATCH started or ended, so its status Select disables meanwhile. */
  onPendingChange?: (pending: boolean) => void
  /** The row's Select is sending a change. */
  disabled?: boolean
}

const isTzStatus = (v: string): v is TzStatus => (TZ_STATUSES as readonly string[]).includes(v)

/**
 * Accept suggestion (D-06, UI-SPEC Contract 4, U13): lead only, and only when the server says the
 * linked tickets suggest another status (`suggestion_differs`, never recomputed here). One click
 * PATCHes `{status: suggested_status}` at once, through the same mutation as the Select. Its answer
 * goes into the cached row at once, so the Select shows the accepted status and the button goes
 * as soon as the PATCH ends, not when the refetch lands (ui-features IN-02). Small from md, 32px
 * below (the touch rule).
 */
export const AcceptSuggestionButton = ({ item, onPendingChange, disabled = false }: Props) => {
  const { message } = App.useApp()
  const screens = Grid.useBreakpoint()
  const { language, t } = useLanguageContext()
  const [updateTzItem, { isLoading }] = useUpdateTzItemMutation()
  const { code, suggested_status: suggested } = item
  if (!item.suggestion_differs || !isTzStatus(suggested)) return null

  const accept = async () => {
    onPendingChange?.(true)
    try {
      await updateTzItem({ code, tzItemPatch: { status: suggested } }).unwrap()
      message.success(statusChangedMessage(code, suggested, language))
    } catch (error) {
      message.error(statusChangeError(error, language))
    } finally {
      onPendingChange?.(false)
    }
  }

  return (
    <Button
      size={screens.md ? 'small' : 'middle'}
      aria-label={t('tz.acceptAria', { code, word: tzStatusWord(suggested, language) })}
      loading={isLoading}
      disabled={disabled && !isLoading}
      onClick={() => void accept()}
    >
      {t('tz.accept')}
    </Button>
  )
}
