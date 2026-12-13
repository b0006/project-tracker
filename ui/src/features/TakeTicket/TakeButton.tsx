import { useRef, useState } from 'react'
import { App, Button, Grid } from 'antd'
import { UserAddOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useTakeTicketMutation } from '@/entities/Cycle'
import { selectUser } from '@/entities/User'
import { toastWithWipWarnings, wipWarningLines } from '@/entities/Wip'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  ticket: { id: number; key: string; title: string }
  /** `small` in tables; it grows to the default size below the `md` breakpoint (touch). */
  size?: 'small' | 'middle'
  block?: boolean
  /** Runs before the `already_taken` warning, so the list already shows the new owner. */
  onConflict?: () => unknown
  /** Overrides `Take UL-42: {title}`; the ticket page, where the title is the heading, uses `Take UL-42`. */
  ariaLabel?: string
}

/**
 * Take an unassigned ticket in one click (CYC-03, D-20; UI-SPEC "Take"). Anyone may take. The
 * server decides the race: `already_taken` refreshes the list first and then explains, and a
 * closed ticket gets its own copy. The ref guard stops a double click before the loading state
 * has rendered; other rows' buttons stay clickable. A take that puts someone over a WIP limit is
 * still saved: the success line then comes in one warning toast with the WIP lines (D-06, D-07).
 * A take assigns only the actor, so the names come from the server's warnings (no users fetch per
 * row).
 */
export const TakeButton = ({ ticket, size = 'middle', block, onConflict, ariaLabel }: Props) => {
  const { message } = App.useApp()
  const { t, language } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const me = useSelector(selectUser)
  const [takeTicket] = useTakeTicketMutation()
  const inFlight = useRef(false)
  const [loading, setLoading] = useState(false)

  const take = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setLoading(true)
    try {
      const res = await takeTicket({ ticketRef: ticket.key }).unwrap()
      const lines = wipWarningLines(res.wip_warnings ?? [], me?.id, () => undefined, language)
      toastWithWipWarnings(message, t('ticketAction.isYours', { key: ticket.key }), lines)
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'already_taken') {
        await onConflict?.()
        message.warning(errorMessage(code, language))
      } else {
        message.error(errorMessage(code, language))
      }
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }

  return (
    <Button
      icon={<UserAddOutlined />}
      size={size === 'small' && screens.md ? 'small' : 'middle'}
      block={block}
      loading={loading}
      aria-label={ariaLabel ?? t('ticketAction.takeAria', { key: ticket.key, title: ticket.title })}
      onClick={() => void take()}
    >
      {t('ticketAction.take')}
    </Button>
  )
}
