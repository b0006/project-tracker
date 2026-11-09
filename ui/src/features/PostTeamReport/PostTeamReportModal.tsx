import { useRef, useState } from 'react'
import { Alert, App, Flex, Modal, Typography, theme } from 'antd'
import { usePostTeamReportTelegramMutation, type TeamTelegramPost } from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { plural } from '@/shared/lib/plural'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Text } = Typography

/**
 * Who posted this exact text, when, and to which chat (its title then, from the server, never
 * the currently bound chat's: review round 1 HI-02). Any may be missing from a malformed 409 body.
 */
interface PostedBy {
  posted_at: string | null
  posted_by: string | null
  chat_title?: string | null
  /** The 409's parts of unknown outcome: the only ones missing, if any (review round 2 IN-06). */
  unknown_parts?: number[]
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null

/** The `posted_at` / `posted_by` / `chat_title` / `unknown_parts` extras of a 409 `already_posted` body. */
const postedFromError = (error: unknown): PostedBy => {
  const data = isRecord(error) && isRecord(error.data) ? error.data : {}
  const unknown = Array.isArray(data.unknown_parts) ? data.unknown_parts : []
  return {
    posted_at: typeof data.posted_at === 'string' ? data.posted_at : null,
    posted_by: typeof data.posted_by === 'string' ? data.posted_by : null,
    chat_title: typeof data.chat_title === 'string' ? data.chat_title : null,
    unknown_parts: unknown.filter((k): k is number => typeof k === 'number'),
  }
}

const postedDescription = ({ posted_at, posted_by }: PostedBy): string => {
  const at = posted_at ? ` at ${formatTimestamp(posted_at)}` : ''
  const by = posted_by ? ` by ${posted_by}` : ''
  return at || by ? `Posted${at}${by}. Nothing has changed since.` : 'Nothing has changed since.'
}

/** "2", "2 and 3", "1, 2 and 4". */
const listParts = (parts: readonly number[]): string =>
  parts.length < 2 ? parts.join('') : `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`

/**
 * Parts of an earlier posting of this text whose outcome is unknown (the send may have arrived):
 * the server never sends them again (outbox WR-08), so the modal says so.
 */
const unknownPartsNote = (parts: readonly number[]): string | null => {
  if (parts.length === 0) return null
  return parts.length === 1
    ? `Message ${parts[0]} may already be in the chat from an earlier try, so it isn't sent again.`
    : `Messages ${listParts(parts)} may already be in the chat from an earlier try, so they aren't sent again.`
}

/** The codes after which the Team chat line may be out of date, so the page refetches it. */
const TEAM_CHAT_CODES: ReadonlySet<string> = new Set([
  'team_chat_not_bound',
  'team_chat_broken',
  'telegram_unavailable',
])

interface Props {
  open: boolean
  /**
   * The server's preview. The confirm names its `cycle_key`, never the page's live week: the
   * page's team report refetches on focus, so its week may move on while the modal is open
   * (review round 1 WR-02), its `text_sha256`, so only the reviewed text is posted (WR-03), and
   * its `binding_gen`, so it goes only to the chat the modal names (review round 2 WR-01).
   * Its split parts are exactly what the chat gets (D-20, D-21).
   */
  preview: TeamTelegramPost
  onClose: () => void
  /** A post went out (or the server says this exact text already did): the page's Posted line. */
  onPosted: (chatTitle: string | null, at: string) => void
  /** The team chat status may have changed (the chat was unbound or broke, Telegram went away). */
  onTeamChatChanged: () => void
  /**
   * 409 `report_changed` (the text the server would post is not the text previewed: someone
   * submitted meanwhile) or 409 `team_chat_changed` (the team chat was connected again since the
   * preview, maybe to another chat). The opener fetches a new preview into this modal (review
   * round 1 WR-03, round 2 WR-01).
   */
  onReportChanged: () => void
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
  preview,
  onClose,
  onPosted,
  onTeamChatChanged,
  onReportChanged,
}: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [postReport] = usePostTeamReportTelegramMutation()
  // The ref stops a double press before `confirmLoading` renders (the SubmitReportModal pattern).
  const inFlight = useRef(false)
  const [confirming, setConfirming] = useState(false)
  // A confirm answered 409 already_posted: the modal stays open with the Alert (Contract 4).
  const [conflict, setConflict] = useState<PostedBy | null>(null)
  // A confirm answered 409 report_changed or team_chat_changed and the new preview is on its
  // way: this preview's fingerprint is known stale, so OK stays off until the re-keyed modal
  // replaces this one (review round 2 IN-04). A failed refresh closes the modal instead.
  const [refreshing, setRefreshing] = useState(false)

  const parts = preview.parts ?? []
  const n = parts.length
  const posted: PostedBy | null = conflict ?? preview.posted ?? null
  const title = chatName(preview.chat_title)
  // A 409 already_posted names the parts of unknown outcome as of the confirm; else the preview's.
  const unknown = conflict?.unknown_parts ?? preview.unknown_parts ?? []
  const unknownNote = unknownPartsNote(unknown)
  // Posted, but parts of unknown outcome are what is missing: the report may not be complete in
  // the chat, so the Alert does not state it as fact (review round 2 IN-06, as the server's 409).
  const unsure = posted !== null && unknown.length > 0

  // `confirmLoading` keeps OK loading until the confirm lands (a plain Modal ignores what onOk
  // returns); the ref above stops a second press before that renders.
  const confirm = async () => {
    if (inFlight.current || refreshing || posted || n === 0) return
    inFlight.current = true
    setConfirming(true)
    try {
      const result = await postReport({
        // The preview's fingerprints: the server posts only the text the lead reviewed, to the
        // binding the modal names, and answers 409 report_changed when the report moved on
        // (review round 1 WR-03) or team_chat_changed when the chat was bound again (round 2 WR-01).
        teamTelegramPostRequest: {
          cycle: preview.cycle_key,
          text_sha256: preview.text_sha256,
          binding_gen: preview.binding_gen,
          confirm: true,
        },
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
      if (code === 'already_posted') {
        const info = postedFromError(e)
        setConflict(info)
        if (info.posted_at) onPosted(info.chat_title ?? null, info.posted_at)
        return
      }
      if (code === 'report_changed' || code === 'team_chat_changed') {
        // The modal stays open: the new preview (its text, its chat title) replaces this one, and
        // the lead reviews again. A new chat also means the page's Team chat line is out of date.
        message.warning(errorMessage(code))
        setRefreshing(true)
        onReportChanged()
        if (code === 'team_chat_changed') onTeamChatChanged()
        return
      }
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
      okText={n > 1 ? `Post ${n} messages` : 'Post report'}
      cancelText="Cancel"
      okButtonProps={{ disabled: refreshing || posted !== null || n === 0 }}
      confirmLoading={confirming}
      onOk={confirm}
      // AntD 6 ignores Esc, the mask and Cancel while confirmLoading is set: the confirm's own end
      // closes the modal (or keeps it open on already_posted).
      onCancel={onClose}
    >
      <Flex vertical gap={16}>
        {/* A preview with no parts has nothing to show or post (review round 1 IN-07). */}
        <Text type="secondary">
          {n === 0
            ? errorMessage('nothing_to_post')
            : `This is exactly what the chat gets, in ${plural(n, 'message')}.`}
        </Text>
        {unknownNote && <Text type="secondary">{unknownNote}</Text>}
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
                {unsure ? 'This exact report may already be in' : 'This exact report is already in'}{' '}
                {chatName(posted.chat_title)}.
              </span>
            }
            description={
              unsure
                ? `${postedDescription(posted)} To post it in full again, connect the team chat again first.`
                : postedDescription(posted)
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
