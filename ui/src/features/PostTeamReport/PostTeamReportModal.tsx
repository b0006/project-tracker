import { useRef, useState } from 'react'
import { Alert, App, Flex, Modal, Typography, theme } from 'antd'
import {
  usePostTeamReportTelegramMutation,
  type TeamTelegramPost,
  type TeamTelegramPostedInfo,
} from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { plural } from '@/shared/lib/plural'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Text } = Typography

/** The codes after which the Team chat line may be out of date, so the page refetches it. */
const TEAM_CHAT_CODES: ReadonlySet<string> = new Set(['team_chat_not_bound', 'telegram_unavailable'])

interface Props {
  open: boolean
  /** The week the preview named (`team.cycle.key`); the confirm names the same one. */
  cycleKey: string
  /** The server's preview: its split parts, exactly as the chat gets them (D-20, D-21). */
  preview: TeamTelegramPost
  onClose: () => void
  /** A post went out (or the server says this exact text already did): the page's Posted line. */
  onPosted: (chatTitle: string | null, at: string) => void
  /** The team chat status may have changed (the chat was unbound, Telegram went away). */
  onTeamChatChanged: () => void
}

/** The chat title as people wrote it, or a plain noun when the server has none. */
const chatName = (title: string | null | undefined): string => title || 'the team chat'

/**
 * Post the team report to the team chat (UI-SPEC "Post to team chat", Contract 4): the exact
 * messages the chat gets, one `ChannelText` per server part in one 60vh scroll container, then
 * one confirm. The UI never splits or builds report text. Chat titles and parts are React text.
 */
export const PostTeamReportModal = ({
  open,
  cycleKey,
  preview,
  onClose,
  onPosted,
  onTeamChatChanged,
}: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [postReport] = usePostTeamReportTelegramMutation()
  // The ref stops a double press before `confirmLoading` renders (the SubmitReportModal pattern).
  const inFlight = useRef(false)
  const [confirming, setConfirming] = useState(false)

  const parts = preview.parts ?? []
  const n = parts.length
  const posted: TeamTelegramPostedInfo | null = preview.posted ?? null
  const title = chatName(preview.chat_title)

  // Returned to onOk, so the OK button stays loading until the confirm lands.
  const confirm = async () => {
    if (inFlight.current || posted || n === 0) return
    inFlight.current = true
    setConfirming(true)
    try {
      const result = await postReport({
        teamTelegramPostRequest: { cycle: cycleKey, confirm: true },
      }).unwrap()
      const chatTitle = result.chat_title ?? preview.chat_title
      onClose()
      message.success(
        <span style={{ overflowWrap: 'anywhere' }}>
          Report sent to {chatName(chatTitle)}. It arrives in a few seconds.
        </span>,
      )
      onPosted(chatTitle, result.posted?.posted_at ?? new Date().toISOString())
    } catch (e: unknown) {
      const code = getErrorCode(e)
      onClose()
      message.error(errorMessage(code))
      if (code !== undefined && TEAM_CHAT_CODES.has(code)) onTeamChatChanged()
    } finally {
      inFlight.current = false
      setConfirming(false)
    }
  }

  return (
    <Modal
      open={open}
      width={720}
      title={
        <span style={{ overflowWrap: 'anywhere' }}>
          Post the {preview.cycle_key} report to {title}?
        </span>
      }
      okText={n === 1 ? 'Post report' : `Post ${n} messages`}
      cancelText="Cancel"
      okButtonProps={{ disabled: posted !== null || n === 0 }}
      confirmLoading={confirming}
      onOk={confirm}
      // Esc or the mask while the confirm is on the wire only close it; the confirm's end applies.
      onCancel={onClose}
    >
      <Flex vertical gap={16}>
        <Text type="secondary">
          This is exactly what the chat gets, in {plural(n, 'message')}.
        </Text>
        {preview.submitted < preview.expected && (
          <Text>
            {preview.submitted} of {preview.expected} submitted. Posting now leaves the others out.
          </Text>
        )}
        {posted && (
          <Alert
            type="info"
            showIcon
            title={
              <span style={{ overflowWrap: 'anywhere' }}>
                This exact report is already in {title}.
              </span>
            }
            description={
              posted.posted_by
                ? `Posted at ${formatTimestamp(posted.posted_at)} by ${posted.posted_by}. Nothing has changed since.`
                : `Posted at ${formatTimestamp(posted.posted_at)}. Nothing has changed since.`
            }
          />
        )}
        {/* One scroll for every part (T13): no nested scrolls, the footer stays in view. */}
        <div data-testid="post-preview-parts" style={{ maxHeight: '60vh', overflow: 'auto' }}>
          <Flex vertical gap={16}>
            {parts.map((part, i) => (
              <Flex key={i} vertical gap={4}>
                {n > 1 && (
                  <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                    Message {i + 1} of {n} · {part.chars.toLocaleString('en-US')} characters
                  </Text>
                )}
                <ChannelText text={part.text} />
              </Flex>
            ))}
          </Flex>
        </div>
      </Flex>
    </Modal>
  )
}
