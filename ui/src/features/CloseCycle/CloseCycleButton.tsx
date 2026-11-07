import { useRef, useState } from 'react'
import { App, Button } from 'antd'
import { StopOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useCloseCycleMutation, type CloseCycleResult, type Cycle } from '@/entities/Cycle'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteCycles } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'

interface Props {
  cycle: Pick<Cycle, 'key'>
}

const confirmContent = (r: CloseCycleResult) => {
  const successor = r.successor_key ?? 'next week'
  const carry =
    r.to_carry > 0
      ? `Closing now moves ${plural(r.to_carry, 'unfinished ticket')} to ${successor}, and ${successor} becomes this week right away.`
      : 'Nothing is unfinished, so nothing carries over.'
  const finished = `${plural(r.finished, 'finished ticket')} ${r.finished === 1 ? 'stays' : 'stay'} in this cycle's history.`
  return `The week isn't over yet. ${carry} ${finished} A closed cycle can't be reopened.`
}

// A race with another close returns the stored summary (`already_closed`): it reads as the same
// success, with the count the first close carried.
const carriedOf = (r: CloseCycleResult) => {
  if (!r.already_closed) return r.to_carry
  const carried = r.summary?.carried
  return typeof carried === 'number' ? carried : 0
}

const successText = (key: string, r: CloseCycleResult) => {
  const n = carriedOf(r)
  return n > 0 && r.successor_key
    ? `${key} is closed. ${plural(n, 'ticket')} carried over to ${r.successor_key}.`
    : `${key} is closed.`
}

/**
 * Close the active week early (D-14, UI-SPEC "Close cycle", U12): a preview (`confirm: false`)
 * gives the counts, a danger confirm says what will happen, and only its OK sends
 * `confirm: true`. The lazy close runs on every read, so the active week always ends in the
 * future: a manual close is always early, and the copy says so. Lead-only; the page decides
 * visibility and the server's `forbidden` stays the boundary.
 */
export const CloseCycleButton = ({ cycle }: Props) => {
  const { message, modal } = App.useApp()
  const navigate = useNavigate()
  const [closeCycle] = useCloseCycleMutation()
  const inFlight = useRef(false)
  const [previewing, setPreviewing] = useState(false)

  const confirmClose = async () => {
    try {
      const result = await closeCycle({
        cycle: cycle.key,
        closeCycleRequest: { confirm: true },
      }).unwrap()
      message.success(successText(cycle.key, result))
      navigate(getRouteCycles(), { replace: true })
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  const start = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setPreviewing(true)
    let preview: CloseCycleResult
    try {
      preview = await closeCycle({
        cycle: cycle.key,
        closeCycleRequest: { confirm: false },
      }).unwrap()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
      return
    } finally {
      inFlight.current = false
      setPreviewing(false)
    }
    modal.confirm({
      title: `Close ${cycle.key} now?`,
      content: confirmContent(preview),
      okText: 'Close cycle',
      okButtonProps: { danger: true },
      cancelText: 'Keep it open',
      // Returning the promise keeps the OK button loading until the close lands.
      onOk: confirmClose,
    })
  }

  return (
    <Button danger icon={<StopOutlined />} loading={previewing} onClick={() => void start()}>
      Close cycle
    </Button>
  )
}
