import type { CSSProperties } from 'react'
import { Alert } from 'antd'
import type { AlertProps } from 'antd'
import type { InviteResult } from '@/shared/api'

interface Props {
  invite: InviteResult
  /** The handle the invite went to, without the `@`. */
  login: string
  org: string
  style?: CSSProperties
}

// Static copy per server `reason` (UI-SPEC "Invite failure reasons"); the server's detail never
// reaches the UI. Anything unknown (`other`, `no_token`) gets the generic line.
const failureReason = (reason: string | null | undefined, login: string): string => {
  switch (reason) {
    case 'user_not_found':
      return `GitHub has no user @${login}`
    case 'forbidden':
      return "the server's GitHub token isn't allowed to send org invites"
    case 'rate_limited':
      return 'GitHub is rate-limiting the tracker, try again later'
    default:
      return "GitHub didn't accept the invite"
  }
}

const outcome = ({ status, reason }: InviteResult, login: string, org: string) => {
  const result: { type: AlertProps['type']; title: string } =
    status === 'invited'
      ? { type: 'success', title: `Handle saved. An invite to ${org} is on its way to @${login}.` }
      : status === 'already_member'
        ? { type: 'info', title: `Handle saved. @${login} is already in ${org}.` }
        : {
            type: 'warning',
            title: `Handle saved, but the invite didn't go through: ${failureReason(reason, login)}. You can invite them on GitHub instead.`,
          }
  return result
}

/**
 * The org invite outcome (UI-SPEC U17, D-20): the handle is saved in all three cases, so this is
 * shown inline (the edit modal, or the top of the create reveal step), never as a blocking error.
 */
export const InviteOutcomeAlert = ({ invite, login, org, style }: Props) => {
  const { type, title } = outcome(invite, login, org)
  return <Alert type={type} showIcon title={title} style={style} />
}
