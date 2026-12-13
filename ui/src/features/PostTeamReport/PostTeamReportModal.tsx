import { useRef, useState } from 'react'
import { Alert, App, Flex, Modal, Typography, theme } from 'antd'
import { usePostTeamReportTelegramMutation, type TeamTelegramPost } from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import type { Language } from '@/shared/const/languages'
import { counted, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Text } = Typography

type Translate = (key: TranslationKey, params?: Record<string, string | number>) => string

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

const postedDescription = (
  { posted_at, posted_by }: PostedBy,
  t: Translate,
  language: Language,
): string => {
  const at = posted_at ? t('report.postedAt', { timestamp: formatTimestamp(posted_at, undefined, undefined, language) }) : ''
  const by = posted_by ? t('report.postedBy', { name: posted_by }) : ''
  return at || by ? t('report.postedLine', { at, by }) : t('report.nothingChanged')
}

/** "2", "2 and 3", "1, 2 and 4". */
const listParts = (parts: readonly number[], t: Translate): string =>
  parts.length < 2
    ? parts.join('')
    : `${parts.slice(0, -1).join(', ')}${t('report.andWord')}${parts[parts.length - 1]}`

/**
 * Parts of an earlier posting of this text whose outcome is unknown (the send may have arrived):
 * the server never sends them again (outbox WR-08), so the modal says so.
 */
const unknownPartsNote = (parts: readonly number[], t: Translate): string | null => {
  if (parts.length === 0) return null
  return parts.length === 1
    ? t('report.unknownPartOne', { parts: parts[0] })
    : t('report.unknownPartMany', { parts: listParts(parts, t) })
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
const chatName = (title: string | null | undefined, t: Translate): string =>
  title || t('report.theTeamChat')

// Counted nouns in the posting copy. English stays exactly `plural`'s wording.
const MESSAGES = {
  one: 'message',
  ruOne: 'сообщение',
  ruFew: 'сообщения',
  ruMany: 'сообщений',
}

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
  const { language, t } = useLanguageContext()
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
  const title = chatName(preview.chat_title, t)
  // A 409 already_posted names the parts of unknown outcome as of the confirm; else the preview's.
  const unknown = conflict?.unknown_parts ?? preview.unknown_parts ?? []
  const unknownNote = unknownPartsNote(unknown, t)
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
          {t('report.sentToast', { chat: chatName(chatTitle, t) })}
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
        message.warning(errorMessage(code, language))
        setRefreshing(true)
        onReportChanged()
        if (code === 'team_chat_changed') onTeamChatChanged()
        return
      }
      onClose()
      message.error(errorMessage(code, language))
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
          {t('report.postTitle', { cycleKey: preview.cycle_key, title })}
        </span>
      }
      okText={n > 1 ? t('report.postMessages', { messages: counted(n, language, MESSAGES) }) : t('report.postReport')}
      cancelText={t('report.cancel')}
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
            ? errorMessage('nothing_to_post', language)
            : t('report.previewNote', { messages: counted(n, language, MESSAGES) })}
        </Text>
        {unknownNote && <Text type="secondary">{unknownNote}</Text>}
        {preview.submitted < preview.expected && (
          <Text>
            {t('report.partiallySubmitted', {
              submitted: preview.submitted,
              expected: preview.expected,
            })}
          </Text>
        )}
        {posted && (
          <Alert
            type="info"
            showIcon
            title={
              <span style={{ overflowWrap: 'anywhere' }}>
                {t(unsure ? 'report.maybeAlreadyIn' : 'report.alreadyIn', {
                  chat: chatName(posted.chat_title, t),
                })}
              </span>
            }
            description={
              unsure
                ? t('report.postFullAgain', { desc: postedDescription(posted, t, language) })
                : postedDescription(posted, t, language)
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
                    {t('report.partLabel', {
                      index: i + 1,
                      total: n,
                      chars: part.chars.toLocaleString('en-US'),
                    })}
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
