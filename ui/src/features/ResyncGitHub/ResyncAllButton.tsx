import { useRef, useState } from 'react'
import { App, Button } from 'antd'
import { CloudSyncOutlined } from '@ant-design/icons'
import { useResyncGithubMutation, type ResyncResponse } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  /** Called with the server's answer after a successful run; the caller shows the result. */
  onResult: (r: ResyncResponse) => void
  /** Called when a confirmed run starts, so the caller can drop an older run's result. */
  onStart?: () => void
}

/**
 * Resync every open ticket that has GitHub links (D-22 team run, UI-SPEC U6, U30, U31). The only
 * primary on /github. A team run can move many tickets at once, so it asks first with a
 * non-destructive confirm (T-04-37). The confirm's `onOk` returns the request's promise, so OK
 * stays loading until the server answers and the confirm closes afterwards; an error is a toast
 * and the promise still resolves, so the confirm closes then too. A success refetches the GitHub
 * status, the jobs, the ticket lists and the team views (`entities/GitHub` cache tags).
 *
 * One confirm and one run at a time (ui1 IN-05): a synchronous ref ignores clicks while a confirm
 * is open or a run is in flight, and the button stays disabled meanwhile, so a fast double click
 * can never queue two team reconciles. `onStart` lets the card clear the previous result, so a
 * failed run never leaves an older success on screen.
 */
export const ResyncAllButton = ({ onResult, onStart }: Props) => {
  const { modal, message } = App.useApp()
  const [resync] = useResyncGithubMutation()
  const busyRef = useRef(false)
  const [busy, setBusy] = useState(false)

  const release = () => {
    busyRef.current = false
    setBusy(false)
  }

  const run = () => {
    onStart?.()
    return resync({ resyncRequest: {} })
      .unwrap()
      .then(onResult)
      .catch((e: unknown) => {
        message.error(errorMessage(getErrorCode(e)))
      })
      .finally(release)
  }

  const confirm = () => {
    if (busyRef.current) return
    busyRef.current = true
    setBusy(true)
    modal.confirm({
      title: 'Resync every ticket with GitHub links?',
      content:
        "This can take up to a minute and may move several tickets. Each move shows in the ticket's history, credited to the PR author.",
      okText: 'Resync all',
      cancelText: 'Not now',
      onOk: run,
      onCancel: release,
    })
  }

  return (
    <Button type="primary" icon={<CloudSyncOutlined />} onClick={confirm} disabled={busy}>
      Resync all tickets
    </Button>
  )
}
