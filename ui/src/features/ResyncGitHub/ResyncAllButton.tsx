import { App, Button } from 'antd'
import { CloudSyncOutlined } from '@ant-design/icons'
import { useResyncGithubMutation, type ResyncResponse } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  /** Called with the server's answer after a successful run; the caller shows the result. */
  onResult: (r: ResyncResponse) => void
}

/**
 * Resync every open ticket that has GitHub links (D-22 team run, UI-SPEC U6, U30, U31). The only
 * primary on /github. A team run can move many tickets at once, so it asks first with a
 * non-destructive confirm (T-04-37). The confirm's `onOk` returns the request's promise, so OK
 * stays loading until the server answers and the confirm closes afterwards; an error is a toast
 * and the promise still resolves, so the confirm closes then too. A success refetches the GitHub
 * status, the jobs, the ticket lists and the team views (`entities/GitHub` cache tags).
 */
export const ResyncAllButton = ({ onResult }: Props) => {
  const { modal, message } = App.useApp()
  const [resync] = useResyncGithubMutation()

  const run = () =>
    resync({ resyncRequest: {} })
      .unwrap()
      .then(onResult)
      .catch((e: unknown) => {
        message.error(errorMessage(getErrorCode(e)))
      })

  const confirm = () => {
    modal.confirm({
      title: 'Resync every ticket with GitHub links?',
      content:
        "This can take up to a minute and may move several tickets. Each move shows in the ticket's history, credited to the PR author.",
      okText: 'Resync all',
      cancelText: 'Not now',
      onOk: run,
    })
  }

  return (
    <Button type="primary" icon={<CloudSyncOutlined />} onClick={confirm}>
      Resync all tickets
    </Button>
  )
}
