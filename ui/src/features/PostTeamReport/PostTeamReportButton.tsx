import { useEffect, useRef, useState } from 'react'
import { App, Button, Tooltip } from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { usePostTeamReportTelegramMutation, type TeamTelegramPost } from '@/entities/Report'
import type { TeamChat } from '@/entities/Telegram'
import { errorMessage, getErrorCode, hasErrorCopy } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { PostTeamReportModal } from './PostTeamReportModal'

/** The parts of `GET /telegram/team-chat` the button reads; the page passes its one read. */
export type PostTeamChatState = Pick<TeamChat, 'enabled' | 'bound' | 'broken' | 'chat_title'>

interface Props {
  /** `team.cycle.key`, never `current` / `previous`: the preview and the confirm name one week. */
  cycleKey: string
  /** `team_text` is empty: nobody submitted, nothing to post. */
  empty: boolean
  /** The page's team chat status; `undefined` while it loads or after it failed. */
  teamChat: PostTeamChatState | undefined
  /** The card's one primary (T11): Telegram on and the team chat bound and not broken. */
  primary: boolean
  /** Full width, for the stacked phone layout. */
  block?: boolean
  onPosted: (chatTitle: string | null, at: string) => void
  onTeamChatChanged: () => void
}

/** Why Post can't go now (T12), or undefined when it can. */
const disabledReason = (
  t: ReturnType<typeof useLanguageContext>['t'],
  teamChat: PostTeamChatState,
  empty: boolean,
): string | undefined => {
  if (!teamChat.bound) return t('report.connectChatFirst')
  if (teamChat.broken) return t('report.reconnectChatFirst')
  if (empty) return t('report.nothingToPost')
  return undefined
}

/**
 * **Post to team chat** on the Team report (UI-SPEC "Post to team chat", Contract 4, D-30):
 * asks the server for the preview (`{cycle}`, nothing is written), then opens the modal with the
 * exact parts. Not rendered while the team chat status is unknown or Telegram is off (D-26):
 * the Team chat line explains that. Disabled, with the reason, when it can't post.
 */
export const PostTeamReportButton = ({
  cycleKey,
  empty,
  teamChat,
  primary,
  block = false,
  onPosted,
  onTeamChatChanged,
}: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [previewReport] = usePostTeamReportTelegramMutation()
  const inFlight = useRef(false)
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)
  // Read inside `start` after the await: a refresh that lands after the lead pressed Cancel must
  // not reopen the modal (review round 3 IN-01).
  const openRef = useRef(false)
  useEffect(() => {
    openRef.current = open
  }, [open])
  // Kept after closing so the modal keeps its content while it animates out. `round` gives each
  // preview a fresh modal, so nothing from the last one carries over.
  const [preview, setPreview] = useState<{ round: number; data: TeamTelegramPost } | null>(null)

  if (!teamChat?.enabled) return null
  const reason = disabledReason(t, teamChat, empty)

  // `cycle` is the page's week for a new preview; a refresh after 409 `report_changed` names the
  // week the open modal shows, so the lead keeps reviewing the same week (WR-02, WR-03).
  const start = async (cycle: string = cycleKey, refresh = false) => {
    if (inFlight.current) return
    inFlight.current = true
    setLoading(true)
    try {
      const data = await previewReport({ teamTelegramPostRequest: { cycle } }).unwrap()
      if (refresh && !openRef.current) return
      setPreview((p) => ({ round: (p?.round ?? 0) + 1, data }))
      setOpen(true)
      // After a reload the server still knows this exact text went out (T15), and to which chat:
      // the earlier post's, never the currently bound one's title (review round 1 HI-02).
      if (data.posted) onPosted(data.posted.chat_title ?? null, data.posted.posted_at)
    } catch (e: unknown) {
      // A refresh that fails leaves no stale preview open to post from.
      setOpen(false)
      const code = getErrorCode(e)
      // A mapped refusal says what is wrong; anything else is a preview that didn't load.
      message.error(
        code === 'network_error' || !hasErrorCopy(code) ? t('report.previewFailed') : errorMessage(code, language),
      )
      if (code === 'team_chat_not_bound' || code === 'team_chat_broken' || code === 'telegram_unavailable') {
        onTeamChatChanged()
      }
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }

  const wrapperStyle = { display: block ? 'block' : 'inline-block' }
  const button = (
    <Button
      type={primary ? 'primary' : 'default'}
      block={block}
      icon={<SendOutlined />}
      loading={loading}
      disabled={reason !== undefined}
      onClick={() => void start()}
    >
      {t('report.postButton')}
    </Button>
  )

  return (
    <>
      {reason ? (
        // A disabled button gets no pointer events and no focus, so the reason hangs on a wrapper
        // that the keyboard can reach too (T23; Post only, Copy keeps its plain wrapper).
        <Tooltip title={reason} trigger={['hover', 'focus']}>
          <span tabIndex={0} style={wrapperStyle}>
            {button}
          </span>
        </Tooltip>
      ) : (
        <span style={wrapperStyle}>{button}</span>
      )}
      {preview && (
        <PostTeamReportModal
          key={preview.round}
          open={open}
          preview={preview.data}
          onClose={() => setOpen(false)}
          onPosted={onPosted}
          onTeamChatChanged={onTeamChatChanged}
          onReportChanged={() => void start(preview.data.cycle_key, true)}
        />
      )}
    </>
  )
}
