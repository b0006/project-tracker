import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react'
import {
  Alert,
  App,
  Button,
  Flex,
  Grid,
  Popconfirm,
  Skeleton,
  Space,
  Spin,
  Switch,
  Typography,
  theme,
} from 'antd'
import {
  CheckCircleOutlined,
  CopyOutlined,
  DisconnectOutlined,
  InfoCircleOutlined,
  SendOutlined,
} from '@ant-design/icons'
import {
  useCreateTelegramLinkMutation,
  useDeleteTelegramLinkMutation,
  useGetTelegramMeQuery,
  useSetTelegramNotifyMutation,
  type TelegramMe,
} from '@/entities/Telegram'
import { errorMessage, getErrorCode, hasErrorCopy } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { linkDeadline } from '@/shared/lib/linkExpiry'
import { translate } from '@/shared/lib/i18n'
import type { Language } from '@/shared/const/languages'
import { useLanguageContext } from '@/shared/lib/language'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

import { commandHint } from './commandHint'

const { Text } = Typography

/** While waiting for /start, `GET /telegram/me` polls this often (D-29). */
export const WAIT_POLL_MS = 3000
/** How long one waiting window polls before the card says "Still not connected." (D-29). */
export const WAIT_WINDOW_MS = 120_000

/** The one-time deep link, held in component state only (UI-SPEC "Secrets in the browser"). */
interface DeepLink {
  url: string
  /** When the link stops working, on the browser clock (`linkDeadline`, review round 1 WR-04). */
  deadline: number
}

// The card's local state machine (UI-SPEC Contract 2): idle → issuing → waiting → (timedOut) →
// idle. The server's `me` decides off / not linked / linked. The link exists only while waiting
// or timed out, so dropping the state drops the URL. Once the link's 30 minutes are over the card
// drops it and offers a new one (`expired`, review round 1 WR-04). `connected` is idle after a
// link detected while waiting: it carries the toast and the focus move to the switch, once.
type Flow =
  | { phase: 'idle' }
  | { phase: 'issuing' }
  | { phase: 'waiting'; link: DeepLink; round: number }
  | { phase: 'timedOut'; link: DeepLink }
  | { phase: 'expired' }
  | { phase: 'connected' }

type FocusTarget = 'open' | 'switch' | 'connect' | 'renew'

type QuietHours = NonNullable<TelegramMe['quiet_hours']>

/** "Moscow time" from `Europe/Moscow`: the zone's last segment, as the server's `label` names it. */
const zoneName = (tz: string, language: Language) =>
  translate(language, 'telegram.zoneTime', { label: (tz.split('/').pop() ?? tz).replace(/_/g, ' ') })

// `quiet_hours` is null when the server has quiet hours off (TELEGRAM_QUIET_HOURS empty): then
// messages go out at any hour, so the copy makes no quiet-hours promise at all (UI-SPEC, A19).
// The sentences are built from `start`/`end`/`tz`, not from the en-dash `label`, so they read
// "between 22:00 and 09:00" and hold for a daytime window too (review round 1 WR-01).
const quietBetween = (q: QuietHours | null, language: Language) =>
  q
    ? translate(language, 'telegram.quietBetween', {
        start: q.start,
        end: q.end,
        zone: zoneName(q.tz, language),
      })
    : ''

const quietHelper = (q: QuietHours | null, language: Language) =>
  q
    ? translate(language, 'telegram.quietFrom', {
        start: q.start,
        end: q.end,
        zone: zoneName(q.tz, language),
      })
    : ''

const notLinkedBody = (me: TelegramMe, language: Language) =>
  translate(language, 'telegram.notLinkedBody', {
    quiet: quietBetween(me.quiet_hours, language),
  })

/** A Telegram username or profile handle with exactly one `@`, as React text. */
const at = (name: string) => `@${name.replace(/^@/, '')}`

/**
 * Settings → Telegram (TG-01, D-29, UI-SPEC "Settings → Telegram card"): connect through a
 * one-time /start deep link, wait for the bot to bind the chat, then show the link as active.
 * Rendered by `pages/SettingsPage` inside `<Card id="telegram" title="Telegram">`.
 */
export const ConnectTelegram = () => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { t, language } = useLanguageContext()
  // The polite live region's words change only on state changes, never per poll (Contract 8).
  const ANNOUNCE: Partial<Record<Flow['phase'], string>> = {
    waiting: t('telegram.announceWaiting'),
    timedOut: t('telegram.announceTimedOut'),
    expired: t('telegram.announceExpired'),
    connected: t('telegram.announceConnected'),
  }
  const screens = Grid.useBreakpoint()
  // Below `sm` the main action of each row is block-level (UI-SPEC Responsive layout, T26).
  const phone = !screens.sm
  const [flow, setFlow] = useState<Flow>({ phase: 'idle' })
  const waiting = flow.phase === 'waiting'
  // Polling runs only while waiting. It keeps going when the tab is unfocused, because the
  // user is in Telegram, not here; coming back to the tab checks at once (T7).
  const {
    data: me,
    isError,
    isFetching,
    refetch,
  } = useGetTelegramMeQuery(undefined, {
    pollingInterval: waiting ? WAIT_POLL_MS : 0,
    skipPollingIfUnfocused: false,
    refetchOnFocus: true,
  })
  const [createLink] = useCreateTelegramLinkMutation()
  const [setNotify, { isLoading: savingNotify }] = useSetTelegramNotifyMutation()
  const [deleteLink] = useDeleteTelegramLinkMutation()

  const newTabId = useId()
  const switchLabelId = useId()
  const switchHelpId = useId()
  const openRef = useRef<HTMLAnchorElement | HTMLButtonElement>(null)
  const connectRef = useRef<HTMLButtonElement | HTMLAnchorElement>(null)
  const switchRef = useRef<HTMLButtonElement>(null)
  const renewRef = useRef<HTMLButtonElement>(null)
  const pendingFocus = useRef<FocusTarget | null>(null)
  const round = useRef(0)

  // Drops the link whose deadline is `of` (a newer link is left alone). Focus follows only when it
  // was on the row that goes away (Contract 8).
  const expireLink = useCallback((of: number) => {
    if (openRef.current && openRef.current === document.activeElement) pendingFocus.current = 'renew'
    setFlow((f) =>
      (f.phase === 'waiting' || f.phase === 'timedOut') && f.link.deadline === of ? { phase: 'expired' } : f,
    )
  }, [])

  // The link came in while waiting (or after the window, on Check again or a refocus): drop the
  // URL and stop polling. Done while rendering, so no frame shows the waiting row over a linked
  // `me`; the toast and the focus move follow in the effect below. An expired link may still have
  // been used just in time, so a refocus that finds the account linked counts too.
  const pending = flow.phase === 'waiting' || flow.phase === 'timedOut' || flow.phase === 'expired'
  if (pending && me?.linked) setFlow({ phase: 'connected' })
  else if (pending && me && !me.enabled) setFlow({ phase: 'idle' })
  // A later Disconnect (or /stop) leaves `connected`, so the live region stops saying "Telegram
  // connected" over a not-linked card (review round 1 IN-02).
  else if (flow.phase === 'connected' && me && !me.linked) setFlow({ phase: 'idle' })

  const connectedToast = t('telegram.announceConnected')
  useEffect(() => {
    if (flow.phase !== 'connected') return
    message.success(connectedToast)
    switchRef.current?.focus()
  }, [flow.phase, message, connectedToast])

  // One waiting window: after WAIT_WINDOW_MS without a link the card stops polling and says so.
  const waitingRound = flow.phase === 'waiting' ? flow.round : null
  useEffect(() => {
    if (waitingRound === null) return
    const timer = setTimeout(() => {
      setFlow((f) =>
        f.phase === 'waiting' && f.round === waitingRound ? { phase: 'timedOut', link: f.link } : f,
      )
    }, WAIT_WINDOW_MS)
    return () => clearTimeout(timer)
  }, [waitingRound])

  // The link's own end (WR-04): the card drops the URL from state and the DOM, and offers a new
  // link instead of one the bot would answer with "This link has expired".
  const deadline = flow.phase === 'waiting' || flow.phase === 'timedOut' ? flow.link.deadline : null
  useEffect(() => {
    if (deadline === null) return
    const timer = setTimeout(() => expireLink(deadline), Math.max(0, deadline - Date.now()))
    return () => clearTimeout(timer)
  }, [deadline, expireLink])

  // A focus move asked for by a handler lands once its target is on the page (Contract 8).
  useEffect(() => {
    const target = pendingFocus.current
    if (target === null) return
    const el = {
      open: openRef.current,
      connect: connectRef.current,
      switch: switchRef.current,
      renew: renewRef.current,
    }[target]
    if (!el) return
    pendingFocus.current = null
    el.focus()
  })

  const startWindow = (link: DeepLink) => {
    round.current += 1
    setFlow({ phase: 'waiting', link, round: round.current })
  }

  // A sleeping laptop may wake after the deadline before the timer fires: the click checks too.
  const openLink = (e: { preventDefault: () => void }, link: DeepLink) => {
    if (Date.now() >= link.deadline) {
      e.preventDefault()
      pendingFocus.current = 'renew'
      expireLink(link.deadline)
      return
    }
    startWindow(link)
  }

  const connect = async () => {
    setFlow({ phase: 'issuing' })
    try {
      const req = createLink()
      // Read the link once, then drop it from the mutation cache, through the request's own
      // handle (T-06-15). From here on it lives only in this component's state.
      const res = await req.unwrap().finally(() => req.reset())
      pendingFocus.current = 'open'
      startWindow({ url: res.url, deadline: linkDeadline(res.expires_at) })
    } catch (e: unknown) {
      setFlow({ phase: 'idle' })
      const code = getErrorCode(e)
      message.error(errorMessage(code, language))
      // The server may have lost its token or bot name: `me` then says Telegram is off.
      if (code === 'telegram_unavailable') void refetch()
    }
  }

  const cancel = () => {
    // No server call: the token expires by itself and the next Connect supersedes it (D-02).
    pendingFocus.current = 'connect'
    setFlow({ phase: 'idle' })
  }

  const saveNotify = async (enabled: boolean) => {
    try {
      await setNotify({ telegramNotifyRequest: { enabled } }).unwrap()
      message.success(enabled ? t('telegram.messagesOn') : t('telegram.messagesOff'))
    } catch (e: unknown) {
      const code = getErrorCode(e)
      message.error(hasErrorCopy(code) ? errorMessage(code, language) : t('settings.saveFailed'))
    }
  }

  // The Popconfirm's OK stays loading until this settles; `me` refetches through the tag.
  const disconnect = async () => {
    try {
      await deleteLink().unwrap()
      pendingFocus.current = 'connect'
      message.success(t('telegram.disconnected'))
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  const copyLink = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url)
      message.success(t('telegram.linkCopied'))
    } catch {
      message.error(t('telegram.copyFailed'))
    }
  }

  const live = <VisuallyHidden aria-live="polite">{ANNOUNCE[flow.phase] ?? ''}</VisuallyHidden>

  let body: ReactNode
  if (!me) {
    body = isError ? (
      <Alert
        type="error"
        showIcon
        title={t('telegram.loadError')}
        description={t('settings.checkConnection')}
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            {t('telegram.reload')}
          </Button>
        }
      />
    ) : (
      <Skeleton active paragraph={{ rows: 2 }} />
    )
  } else if (!me.enabled) {
    // D-26: no bot token on the server. The bell is untouched, so there is nothing to do here.
    body = <Text type="secondary">{t('telegram.notSetUp')}</Text>
  } else if (me.linked) {
    body = (
      <Flex vertical gap={16}>
        <Flex vertical gap={8}>
          <Space size={4} align="start">
            <CheckCircleOutlined aria-hidden style={{ color: token.colorSuccess }} />
            <Text style={{ overflowWrap: 'anywhere' }}>
              {me.telegram_username ? (
                <>
                  {t('telegram.connectedAs')} <Text strong>{at(me.telegram_username)}</Text>
                </>
              ) : (
                t('telegram.connected')
              )}
              {me.linked_at ? ` ${t('telegram.since', { when: formatTimestamp(me.linked_at, undefined, undefined, language) })}.` : '.'}
            </Text>
          </Space>
          {/* D-01, T9: a neutral hint, never a block. The handle is the saved one from `me`, not
              whatever is typed in the Profile card above. */}
          {me.handle_mismatch && me.telegram_handle && me.telegram_username && (
            <Space size={4} align="start">
              <InfoCircleOutlined
                aria-hidden
                style={{ fontSize: token.fontSizeSM, color: token.colorTextSecondary }}
              />
              <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
                {t('telegram.handleMismatch', {
                  profile: at(me.telegram_handle),
                  telegram: at(me.telegram_username),
                })}
              </Text>
            </Space>
          )}
        </Flex>
        <Flex vertical gap={8}>
          <Flex align="center" gap={8}>
            {/* Never optimistic (T10): it shows the saved value until the PUT answers. */}
            <Switch
              ref={switchRef}
              checked={me.notify}
              loading={savingNotify}
              aria-labelledby={switchLabelId}
              aria-describedby={switchHelpId}
              onChange={(enabled) => void saveNotify(enabled)}
            />
            <Text id={switchLabelId}>{t('telegram.sendMessages')}</Text>
          </Flex>
          <Text id={switchHelpId} type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {me.notify
              ? t('telegram.messagesOnHelper', { quiet: quietHelper(me.quiet_hours, language) })
              : t('telegram.messagesOffHelper')}
          </Text>
        </Flex>
        <div>
          <Popconfirm
            trigger="click"
            title={t('telegram.disconnectTitle')}
            description={t('telegram.disconnectDesc')}
            okText={t('telegram.disconnect')}
            cancelText={t('telegram.keepConnected')}
            okButtonProps={{ danger: true }}
            onConfirm={disconnect}
          >
            <Button danger icon={<DisconnectOutlined />}>
              {t('telegram.disconnect')}
            </Button>
          </Popconfirm>
        </div>
      </Flex>
    )
  } else if (flow.phase === 'waiting' || flow.phase === 'timedOut') {
    const timedOut = flow.phase === 'timedOut'
    const { link } = flow
    body = (
      <Flex vertical gap={16}>
        <div>
          {timedOut ? (
            <Text strong>{t('telegram.stillNotConnected')}</Text>
          ) : (
            <Space size={8}>
              <Spin size="small" />
              <Text strong>{t('telegram.waitingForTelegram')}</Text>
            </Space>
          )}
          <Text type="secondary" style={{ display: 'block' }}>
            {timedOut ? (
              t('telegram.timedOutBody')
            ) : (
              <>
                {t('telegram.pressStartBefore')}
                <Text strong>{t('telegram.start')}</Text>
                {t('telegram.pressStartAfter')}
              </>
            )}
          </Text>
          <VisuallyHidden id={newTabId}>{t('notifications.opensNewTab')}</VisuallyHidden>
        </div>
        <Flex wrap gap={8}>
          {/* A real anchor, not window.open after an await: popup blockers (iOS Safari) refuse
              that, and t.me hands over to the Telegram app on phones (T6). */}
          {/* Its own key: AntD's Button keeps the first ref it got, so the Connect button must not
              turn into this one in place. */}
          <Button
            key="open"
            ref={openRef}
            type="primary"
            icon={<SendOutlined />}
            href={link.url}
            target="_blank"
            rel="noopener noreferrer"
            aria-describedby={newTabId}
            block={phone}
            onClick={(e) => openLink(e, link)}
          >
            {t('telegram.openTelegram')}
          </Button>
          {timedOut ? (
            <Button type="link" loading={isFetching} onClick={() => void refetch()}>
              {t('telegram.checkAgain')}
            </Button>
          ) : (
            <Button type="link" icon={<CopyOutlined />} onClick={() => void copyLink(link.url)}>
              {t('telegram.copyLink')}
            </Button>
          )}
          <Button onClick={cancel}>{t('telegram.cancel')}</Button>
        </Flex>
      </Flex>
    )
  } else if (flow.phase === 'expired') {
    body = (
      <Flex vertical gap={16}>
        <div>
          <Text strong style={{ display: 'block' }}>
            {t('telegram.linkExpired')}
          </Text>
          <Text type="secondary">
            {t('telegram.expiredBodyBefore')}
            <Text strong>{t('telegram.start')}</Text>
            {t('telegram.expiredBodyAfter')}
          </Text>
        </div>
        <Flex wrap gap={8}>
          <Button
            key="renew"
            ref={renewRef}
            type="primary"
            icon={<SendOutlined />}
            block={phone}
            onClick={() => void connect()}
          >
            {t('telegram.getNewLink')}
          </Button>
          <Button onClick={cancel}>{t('telegram.cancel')}</Button>
        </Flex>
      </Flex>
    )
  } else {
    body = (
      <Flex vertical gap={16}>
        <div>
          <Text strong style={{ display: 'block' }}>
            {t('telegram.getMessages')}
          </Text>
          <Text type="secondary">{notLinkedBody(me, language)}</Text>
        </div>
        <Flex wrap gap={8}>
          <Button
            key="connect"
            ref={connectRef}
            type="primary"
            icon={<SendOutlined />}
            loading={flow.phase === 'issuing'}
            block={phone}
            onClick={() => void connect()}
          >
            {t('telegram.connectTelegram')}
          </Button>
        </Flex>
      </Flex>
    )
  }

  return (
    <>
      {live}
      {me?.enabled ? (
        <Flex vertical gap={16}>
          {body}
          <Text type="secondary" style={{ fontSize: token.fontSizeSM, overflowWrap: 'anywhere' }}>
            {commandHint(me.bot_username, language)}
          </Text>
        </Flex>
      ) : (
        body
      )}
    </>
  )
}
