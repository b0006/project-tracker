import { useRef, useState } from 'react'
import { App, Button } from 'antd'
import { CloudSyncOutlined } from '@ant-design/icons'
import { useResyncGithubMutation, type ResyncResponse } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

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
 * can never queue two team reconciles. Closing the confirm with "Not now" or Esc while the run is
 * in flight keeps the button disabled until that run answers. `onStart` lets the card clear the
 * previous result, so a failed run never leaves an older success on screen.
 */
export const ResyncAllButton = ({ onResult, onStart }: Props) => {
  const { modal, message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [resync] = useResyncGithubMutation()
  const busyRef = useRef(false)
  // True from OK until the server answers. AntD keeps "Not now" and Esc live while `onOk`'s
  // promise is pending, so a cancel during the run must not release the guard (R2 ui WR-03).
  const runningRef = useRef(false)
  const [busy, setBusy] = useState(false)

  const release = () => {
    busyRef.current = false
    setBusy(false)
  }

  const run = () => {
    runningRef.current = true
    onStart?.()
    return resync({ resyncRequest: {} })
      .unwrap()
      .then(onResult)
      .catch((e: unknown) => {
        message.error(errorMessage(getErrorCode(e), language))
      })
      .finally(() => {
        runningRef.current = false
        release()
      })
  }

  const confirm = () => {
    if (busyRef.current) return
    busyRef.current = true
    setBusy(true)
    modal.confirm({
      title: t('github.resyncAllConfirmTitle'),
      content: t('github.resyncAllConfirmBody'),
      okText: t('github.resyncAllOk'),
      cancelText: t('github.notNow'),
      onOk: run,
      // Only a cancel before OK frees the button; once the run started, its own end does.
      onCancel: () => {
        if (!runningRef.current) release()
      },
    })
  }

  return (
    <Button type="primary" icon={<CloudSyncOutlined />} onClick={confirm} disabled={busy}>
      {t('github.resyncAllTickets')}
    </Button>
  )
}
