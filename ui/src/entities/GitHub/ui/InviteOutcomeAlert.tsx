import type { CSSProperties } from 'react'
import { Alert } from 'antd'
import type { AlertProps } from 'antd'
import type { InviteResult } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  invite: InviteResult
  /** The handle the invite went to, without the `@`. */
  login: string
  org: string
  style?: CSSProperties
}

// Static copy per server `reason` (UI-SPEC "Invite failure reasons"); the server's detail never
// reaches the UI. Anything unknown (`other`, `no_token`) gets the generic line. The `@login` and
// the org name are the typed handle and the configured org: they stay verbatim inside the words.
const failureReason = (reason: string | null | undefined, login: string, language: Language): string => {
  switch (reason) {
    case 'user_not_found':
      return translate(language, 'github.inviteNoUser', { login })
    case 'forbidden':
      return translate(language, 'github.inviteTokenForbidden')
    case 'rate_limited':
      return translate(language, 'github.inviteRateLimited')
    default:
      return translate(language, 'github.inviteRejected')
  }
}

const outcome = (
  { status, reason }: InviteResult,
  login: string,
  org: string,
  language: Language,
) => {
  const result: { type: AlertProps['type']; title: string } =
    status === 'invited'
      ? {
          type: 'success',
          title: translate(language, 'github.inviteSent', { org, login }),
        }
      : status === 'already_member'
        ? {
            type: 'info',
            title: translate(language, 'github.inviteAlreadyMember', { org, login }),
          }
        : {
            type: 'warning',
            title: translate(language, 'github.inviteFailed', {
              reason: failureReason(reason, login, language),
            }),
          }
  return result
}

/**
 * The org invite outcome (UI-SPEC U17, D-20): the handle is saved in all three cases, so this is
 * shown inline (the edit modal, or the top of the create reveal step), never as a blocking error.
 */
export const InviteOutcomeAlert = ({ invite, login, org, style }: Props) => {
  const { language } = useLanguageContext()
  const { type, title } = outcome(invite, login, org, language)
  return <Alert type={type} showIcon title={title} style={style} />
}
