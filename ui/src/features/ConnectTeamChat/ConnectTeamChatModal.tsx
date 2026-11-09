import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { Alert, App, Button, Flex, Modal, Skeleton, Space, Spin, Typography, theme } from 'antd'
import { CopyOutlined, SendOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  useCreateTeamChatTokenMutation,
  useGetTeamChatQuery,
  useGetTelegramMeQuery,
  type TeamChat,
} from '@/entities/Telegram'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteSettings } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { linkDeadline } from '@/shared/lib/linkExpiry'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Text } = Typography

/** While the modal waits for the bind, `GET /telegram/team-chat` polls this often (D-30). */
export const TEAM_WAIT_POLL_MS = 3000
/** How long one waiting window polls before the modal says "Still waiting for the chat." */
export const TEAM_WAIT_WINDOW_MS = 120_000

/** The one-time startgroup link and command, held in component state only (T-06-28). */
interface BindToken {
  url: string
  command: string
  /** Shown in the footer note, on the server's clock. */
  expiresAt: string
  /** When the token stops working, on the browser clock (`linkDeadline`, review round 1 WR-04). */
  deadline: number
}

// The modal's local state machine (UI-SPEC Contract 3): idle → issuing → waiting → (timedOut),
// or error. `GET /telegram/me` decides first whether a token is asked for at all (T17). The token
// exists only while waiting or timed out, so dropping the state drops it; once its 30 minutes are
// over the modal drops it and offers a new one (`expired`, review round 1 WR-04). `bound` carries
// the toast and the close, once; the idle after it remembers it for the live region beside the
// modal.
type Flow =
  | { phase: 'idle'; connected?: boolean }
  | { phase: 'issuing' }
  | { phase: 'error'; code: string | undefined }
  | { phase: 'waiting'; bind: BindToken; round: number }
  | { phase: 'timedOut'; bind: BindToken }
  | { phase: 'expired' }
  | { phase: 'bound'; title: string | null }

// The polite live region's words change only on state changes, never per poll (Contract 8).
const ANNOUNCE: Partial<Record<Flow['phase'], string>> = {
  waiting: 'Waiting for the chat',
  timedOut: 'Still waiting for the chat',
  expired: 'The link expired',
  bound: 'Team chat connected',
}

export type ConnectTeamChatMode = 'connect' | 'change'

interface Props {
  open: boolean
  /** `change` comes from **Change** on a connected chat; the title says so. */
  mode: ConnectTeamChatMode
  /**
   * The team chat's `bound_at` when the modal opened (null when nothing was bound). A binding
   * counts as new only when the server's `bound_at` is later than this, so the old chat never
   * closes a Change modal. The server's own clock on both sides: no browser clock skew.
   */
  boundBefore: string | null
  /**
   * When this opening started (browser clock, set by the opener's click). Only a `me` fetched
   * since then decides whether a token is asked for (review round 1 IN-04).
   */
  openedAt: number
  /**
   * The page's team chat is bound and the bot can post to it. The "Team chat connected" live
   * region beside the closed modal holds only while this is true, so a later Disconnect clears it
   * (review round 1 IN-02).
   */
  chatConnected: boolean
  onClose: () => void
}

/** A binding made after the modal opened, and one the bot can post to. */
const isNewBinding = (chat: TeamChat | undefined, boundBefore: string | null) =>
  !!chat?.bound &&
  !chat.broken &&
  (boundBefore === null ||
    (chat.bound_at !== null && Date.parse(chat.bound_at) > Date.parse(boundBefore)))

/**
 * Connect the team chat (D-17, D-30, UI-SPEC "Connect the team chat (Modal, lead)"): issue a
 * one-time startgroup link and /bindchat command, then wait for the bot to bind the chat. Opened
 * by `TeamChatLine`; it shares the page's `GET /telegram/team-chat` cache entry, so the line turns
 * to the new chat as soon as the modal sees it.
 */
export const ConnectTeamChatModal = ({
  open,
  mode,
  boundBefore,
  openedAt,
  chatConnected,
  onClose,
}: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const [flow, setFlow] = useState<Flow>({ phase: 'idle' })
  const waiting = flow.phase === 'waiting'
  const hasToken = flow.phase === 'waiting' || flow.phase === 'timedOut'
  // An expired token may still have been used just in time: a refocus that finds the new binding
  // closes the modal as usual.
  const pending = hasToken || flow.phase === 'expired'

  // The own-link check (T17): only while open. Nothing else on this page reads `me`. Every opening
  // asks the server again, and the cached copy counts only once a fetch made since the opening has
  // landed: a cached `me` may predate a /stop, and a token issued then would wait two minutes for
  // a /bindchat the bot ignores (review round 1 IN-04).
  const {
    data: cachedMe,
    fulfilledTimeStamp: meFetchedAt,
    isError: meError,
    isFetching: meFetching,
    refetch: refetchMe,
  } = useGetTelegramMeQuery(undefined, {
    skip: !open,
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
  })
  const me = cachedMe && meFetchedAt !== undefined && meFetchedAt >= openedAt ? cachedMe : undefined
  // Polling runs only while waiting and keeps going when the tab is unfocused, because the lead
  // is in Telegram, not here; coming back to the tab checks at once (D-30).
  const {
    data: chat,
    isFetching: chatFetching,
    refetch: refetchChat,
  } = useGetTeamChatQuery(undefined, {
    skip: !open,
    pollingInterval: open && waiting ? TEAM_WAIT_POLL_MS : 0,
    skipPollingIfUnfocused: false,
    refetchOnFocus: true,
  })
  const [createToken] = useCreateTeamChatTokenMutation()

  const newTabId = useId()
  const addRef = useRef<HTMLAnchorElement | HTMLButtonElement>(null)
  const settingsRef = useRef<HTMLButtonElement | HTMLAnchorElement>(null)
  const renewRef = useRef<HTMLButtonElement>(null)
  // Bumped on every close: a token that answers after the modal closed is dropped unseen.
  const session = useRef(0)
  const round = useRef(0)
  const started = useRef<Flow | null>(null)
  // The bound effect closes through the latest onClose without re-running when its identity
  // changes (that would toast twice).
  const onCloseRef = useRef(onClose)
  useEffect(() => {
    onCloseRef.current = onClose
  })

  // Decided while rendering, so no frame shows a stale step: a linked lead gets a token at once;
  // a binding that turns up while waiting drops the token and stops polling.
  if (open && flow.phase === 'idle' && me?.linked) setFlow({ phase: 'issuing' })
  if (open && pending && isNewBinding(chat, boundBefore)) {
    setFlow({ phase: 'bound', title: chat?.chat_title ?? null })
  }

  const close = () => {
    session.current += 1
    // A token still on the wire is dropped unseen, so its issuing state must not outlive the close:
    // rc-dialog skips afterClose when the modal reopens inside the close motion, and the reopened
    // modal would sit on the skeleton (review round 1 IN-01).
    started.current = null
    setFlow((f) => (f.phase === 'issuing' ? { phase: 'idle' } : f))
    onClose()
  }

  const startWindow = (bind: BindToken) => {
    round.current += 1
    setFlow({ phase: 'waiting', bind, round: round.current })
  }

  // One token per issuing state (Try again makes a new one). Read once, then dropped from the
  // mutation cache through the request's own handle (T-06-28).
  const issuing = flow.phase === 'issuing' ? flow : null
  useEffect(() => {
    if (!issuing || started.current === issuing) return
    started.current = issuing
    const mine = session.current
    const req = createToken()
    req
      .unwrap()
      .finally(() => req.reset())
      .then(
        (res) => {
          if (session.current !== mine) return
          startWindow({
            url: res.startgroup_url,
            command: res.command,
            expiresAt: res.expires_at,
            deadline: linkDeadline(res.expires_at),
          })
        },
        (e: unknown) => {
          if (session.current !== mine) return
          setFlow({ phase: 'error', code: getErrorCode(e) })
        },
      )
  }, [issuing, createToken])

  // One waiting window: after TEAM_WAIT_WINDOW_MS without a binding the modal stops polling.
  const waitingRound = flow.phase === 'waiting' ? flow.round : null
  useEffect(() => {
    if (waitingRound === null) return
    const timer = setTimeout(() => {
      setFlow((f) =>
        f.phase === 'waiting' && f.round === waitingRound ? { phase: 'timedOut', bind: f.bind } : f,
      )
    }, TEAM_WAIT_WINDOW_MS)
    return () => clearTimeout(timer)
  }, [waitingRound])

  // The token's own end (WR-04): the link and the command leave state and the DOM, and the modal
  // offers a new pair instead of a /bindchat the bot would silently ignore.
  const deadline = hasToken ? flow.bind.deadline : null
  useEffect(() => {
    if (deadline === null) return
    const timer = setTimeout(
      () =>
        setFlow((f) =>
          (f.phase === 'waiting' || f.phase === 'timedOut') && f.bind.deadline === deadline
            ? { phase: 'expired' }
            : f,
        ),
      Math.max(0, deadline - Date.now()),
    )
    return () => clearTimeout(timer)
  }, [deadline])

  // The chat is bound: the toast, then the modal closes (D-30).
  const boundTitle = flow.phase === 'bound' ? flow.title : undefined
  useEffect(() => {
    if (boundTitle === undefined) return
    message.success(
      <span style={{ overflowWrap: 'anywhere' }}>
        {boundTitle ? `Team chat connected: ${boundTitle}` : 'Team chat connected'}
      </span>,
    )
    session.current += 1
    onCloseRef.current()
  }, [boundTitle, message])

  // Opening focuses the primary (Contract 8): Add the bot to a chat, or Open Telegram settings.
  const showsAdd = hasToken
  const showsSettings = open && !!me && !me.linked
  const showsRenew = open && flow.phase === 'expired'
  useEffect(() => {
    if (showsAdd) addRef.current?.focus()
  }, [showsAdd])
  useEffect(() => {
    if (showsRenew) renewRef.current?.focus()
  }, [showsRenew])
  useEffect(() => {
    if (showsSettings) settingsRef.current?.focus()
  }, [showsSettings])

  const copyCommand = async (command: string) => {
    try {
      await navigator.clipboard.writeText(command)
      message.success('Command copied. Paste it in the team chat.')
    } catch {
      message.error("Couldn't copy. Select the command and copy it by hand.")
    }
  }

  const openSettings = () => {
    close()
    navigate(getRouteSettings('telegram'))
  }

  let body: ReactNode
  if (!me) {
    body = meError ? (
      <Alert
        type="error"
        showIcon
        title="Couldn't load your Telegram status."
        description="Check your connection and try again."
        action={
          <Button size="small" loading={meFetching} onClick={() => void refetchMe()}>
            Try again
          </Button>
        }
      />
    ) : (
      <Skeleton active paragraph={{ rows: 2 }} />
    )
  } else if (!me.linked) {
    // D-17: the bot binds a chat only when the lead's own linked Telegram sends the command, so a
    // token now would be wasted (T17).
    body = (
      <Flex vertical gap={16}>
        <Alert
          type="info"
          showIcon
          title="Connect your own Telegram first."
          description="The bot accepts the chat only from your Telegram account, so link it in Settings, then come back."
        />
        <div>
          <Button key="settings" ref={settingsRef} type="primary" onClick={openSettings}>
            Open Telegram settings
          </Button>
        </div>
      </Flex>
    )
  } else if (flow.phase === 'error') {
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't prepare the link."
        description={errorMessage(flow.code)}
        action={
          <Button size="small" onClick={() => setFlow({ phase: 'issuing' })}>
            Try again
          </Button>
        }
      />
    )
  } else if (flow.phase === 'expired') {
    body = (
      <Flex vertical gap={16} align="flex-start">
        <Text>The link and the command have expired. Get a new pair to connect the chat.</Text>
        <Button
          key="renew"
          ref={renewRef}
          type="primary"
          icon={<SendOutlined />}
          onClick={() => setFlow({ phase: 'issuing' })}
        >
          Get a new link
        </Button>
      </Flex>
    )
  } else if (flow.phase === 'waiting' || flow.phase === 'timedOut') {
    const { bind } = flow
    body = (
      <Flex vertical gap={16}>
        <ol style={{ margin: 0, paddingInlineStart: token.paddingLG }}>
          <li style={{ marginBottom: token.margin }}>
            <Flex vertical gap={8} align="flex-start">
              <Text>
                Open Telegram and pick the team chat. Telegram adds the bot and sends the command for
                you.
              </Text>
              {/* A plain t.me anchor (no preview, no script), never window.open after an await. Its
                  own key: AntD's Button keeps the first ref it got. */}
              <Button
                key="add"
                ref={addRef}
                type="primary"
                icon={<SendOutlined />}
                href={bind.url}
                target="_blank"
                rel="noopener noreferrer"
                aria-describedby={newTabId}
                onClick={(e) => {
                  // A sleeping laptop may wake after the deadline before the timer fires.
                  if (Date.now() < bind.deadline) return
                  e.preventDefault()
                  setFlow({ phase: 'expired' })
                }}
              >
                Add the bot to a chat
              </Button>
              <VisuallyHidden id={newTabId}>(opens in a new tab)</VisuallyHidden>
            </Flex>
          </li>
          <li style={{ marginBottom: token.margin }}>
            <Flex vertical gap={8} align="flex-start">
              <Text>
                If the chat has topics, or the bot is already in the chat, send this message in the
                chat yourself (in the topic for reports):
              </Text>
              <Text code style={{ overflowWrap: 'anywhere' }}>
                {bind.command}
              </Text>
              <Button
                type="link"
                icon={<CopyOutlined />}
                style={{ paddingInline: 0 }}
                onClick={() => void copyCommand(bind.command)}
              >
                Copy command
              </Button>
            </Flex>
          </li>
          <li>
            <Text>
              The bot replies "This chat will receive the team's Friday report." This window closes
              by itself.
            </Text>
          </li>
        </ol>
        {flow.phase === 'timedOut' ? (
          <Text>
            Still waiting for the chat. Send the command again, or{' '}
            <Button
              type="link"
              loading={chatFetching}
              style={{ paddingInline: 0, height: 'auto' }}
              onClick={() => void refetchChat()}
            >
              Check again
            </Button>
          </Text>
        ) : (
          <Space size={8}>
            <Spin size="small" />
            <Text>Waiting for the chat…</Text>
          </Space>
        )}
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          The link and the command work once, until {formatTimestamp(bind.expiresAt)}.
        </Text>
      </Flex>
    )
  } else {
    // issuing (and the frame between bound and closed)
    body = <Skeleton active paragraph={{ rows: 2 }} />
  }

  const connected =
    flow.phase === 'bound' || (flow.phase === 'idle' && !!flow.connected && chatConnected)

  return (
    <>
      {/* Beside the modal, so "Team chat connected" outlives its close. */}
      <VisuallyHidden aria-live="polite">{connected ? 'Team chat connected' : ''}</VisuallyHidden>
      <Modal
        open={open}
        title={mode === 'change' ? 'Connect a different team chat' : 'Connect the team chat'}
        onCancel={close}
        footer={<Button onClick={close}>Close</Button>}
        // The hidden modal keeps its last children unless they are destroyed: the token must not
        // linger in the DOM. Reopening issues a fresh token, which supersedes this one (D-17).
        destroyOnHidden
        afterClose={() => setFlow((f) => ({ phase: 'idle', connected: f.phase === 'bound' }))}
      >
        <VisuallyHidden aria-live="polite">{ANNOUNCE[flow.phase] ?? ''}</VisuallyHidden>
        {body}
      </Modal>
    </>
  )
}
