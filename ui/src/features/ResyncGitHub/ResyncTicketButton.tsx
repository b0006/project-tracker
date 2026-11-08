import { useRef, useState } from 'react'
import { App, Button, Grid } from 'antd'
import { CloudSyncOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useResyncGithubMutation, type ResyncResponse } from '@/entities/GitHub'
import { selectIsLead } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  ticketKey: string
}

const HELD = "GitHub doesn't move BLOCKED, WONTFIX, IDEA or DONE tickets."

/** The toast for one ticket's resync (UI-SPEC "Resync one ticket"), and whether it is info. */
const outcome = (ticketKey: string, r: ResyncResponse): { text: string; info: boolean } => {
  const move = r.moved.find((m) => m.key === ticketKey) ?? r.moved[0]
  let text: string
  let info = false
  if (move) {
    text = `${ticketKey} resynced with GitHub and moved to ${move.to_status}.`
  } else if (r.mode === 'recompute_only') {
    text = `${ticketKey} recomputed from the GitHub data the tracker already has. Add a GitHub token on the server to fetch fresh data.`
    info = true
  } else {
    text = `${ticketKey} resynced with GitHub. It was already up to date.`
  }
  if (r.held.length > 0) text = `${text} ${HELD}`
  return { text, info }
}

/**
 * Resync one ticket with GitHub (D-22, UI-SPEC U6, U7). Lead only: members never see it, and the
 * server enforces `require_lead` regardless (T-04-33). No confirm (one ticket, forward-only). The
 * ref guard stops a double click before the loading state has rendered; after a success the
 * Development card, the ticket (its status may have moved), the lists and the team views refetch.
 */
export const ResyncTicketButton = ({ ticketKey }: Props) => {
  const isLead = useSelector(selectIsLead)
  const { message } = App.useApp()
  const screens = Grid.useBreakpoint()
  const [resync] = useResyncGithubMutation()
  const inFlight = useRef(false)
  const [loading, setLoading] = useState(false)

  if (!isLead) return null

  const run = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setLoading(true)
    try {
      const r = await resync({ resyncRequest: { ticket: ticketKey } }).unwrap()
      const { text, info } = outcome(ticketKey, r)
      if (info) message.info(text)
      else message.success(text)
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }

  return (
    <Button
      // 24px in the card header, 32px touch height below md (Phase 2 touch rule).
      size={screens.md === false ? 'middle' : 'small'}
      icon={<CloudSyncOutlined />}
      loading={loading}
      disabled={loading}
      aria-label={`Resync ${ticketKey} with GitHub`}
      onClick={() => void run()}
    >
      Resync
    </Button>
  )
}
