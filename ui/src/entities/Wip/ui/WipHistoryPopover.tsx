import { useEffect, useRef, useState } from 'react'
import { Button, Flex, Grid, Popover, Typography, theme } from 'antd'
import { HistoryOutlined } from '@ant-design/icons'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import type { TeamSettingsChange } from '../model/types'

const { Text } = Typography

/** `team_settings_service.HISTORY_LIMIT`: the server sends at most the last 20 changes. */
const HISTORY_LIMIT = 20

const TEAM_FIELD: Record<string, TranslationKey> = {
  wip_person_limit: 'wip.fieldPerPerson',
  wip_blocked_extra: 'wip.fieldExtraWhenBlocked',
  wip_review_limit: 'wip.fieldReviewQueue',
}

const OVERRIDE_PREFIX = 'override:'

const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'

type T = (key: TranslationKey, params?: Record<string, string | number>) => string

/**
 * One history row as a sentence (UI-SPEC "History row"): `Andrew changed review queue 5 → 7`.
 * A null value is the env default on a team field and "none" on a personal limit.
 */
const rowSentence = (c: TeamSettingsChange, t: T): string => {
  const isOverride = c.field.startsWith(OVERRIDE_PREFIX)
  let what: string
  if (Object.hasOwn(TEAM_FIELD, c.field)) {
    what = t(TEAM_FIELD[c.field])
  } else if (isOverride) {
    // The server names every override target (`subject_user`); users are deactivated, never
    // deleted, so it is missing only for a gone row, which no users list could name either.
    what = t('wip.overrideLimit', { name: c.subject_user?.name || t('wip.aTeammate') })
  } else {
    what = t('wip.aLimit')
  }
  const value = (v: number | null) =>
    v === null ? (isOverride ? t('wip.noneValue') : t('wip.defaultValue')) : String(v)
  const who = c.changed_by.name || t('wip.someone')
  return t('wip.historyChanged', { who, what, from: value(c.old_value), to: value(c.new_value) })
}

const Rows = ({ history }: { history: TeamSettingsChange[] }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const small = { fontSize: token.fontSizeSM }
  return (
    <Flex vertical gap={8}>
      {history.map((c) => (
        <Flex key={c.id} vertical gap={4} data-testid="wip-history-row">
          <Text>{rowSentence(c, t)}</Text>
          <Text type="secondary" style={small}>
            {formatTimestamp(c.changed_at, undefined, undefined, language)}
          </Text>
        </Flex>
      ))}
      {history.length >= HISTORY_LIMIT && (
        <Text type="secondary" style={small}>
          {t('wip.showingLast20')}
        </Text>
      )}
    </Flex>
  )
}

interface Props {
  /** The settings history, newest first (the server's order). */
  history: TeamSettingsChange[]
  /** The link label. */
  trigger?: string
}

/**
 * Who changed which WIP limit and when (D-01b, UI-SPEC U40), for leads and members alike: a
 * **History** link that opens a click Popover. The content stays inside a 320px viewport
 * (`min(400px, 100vw - 32px)` wide, 320px tall with its own scroll). Names are React text only.
 * Focus (UI-SPEC §12): the panel takes it on open; Tab and Shift+Tab stay inside it while it is
 * open (the content is a portal at the end of <body>, so the browser's Tab order would leave the
 * page), so it is `aria-modal` while open; Esc, an outside click and a second click on the link
 * close it, and focus goes back to the link (without scrolling the page) unless the click put it
 * on another control.
 */
export const WipHistoryPopover = ({ history, trigger }: Props) => {
  const { t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const [open, setOpen] = useState(false)
  const link = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  // The focus check after a close; cleared if the popover unmounts first.
  const closeTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(closeTimer.current), [])
  const focusLink = () => link.current?.focus({ preventScroll: true })

  // The content is a portal at the end of <body>: focus it on open, so a keyboard user lands in
  // it and can scroll it with the arrow keys (UI-SPEC §12).
  useEffect(() => {
    if (!open) return
    const id = setTimeout(() => panel.current?.focus({ preventScroll: true }), 0)
    return () => clearTimeout(id)
  }, [open])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false)
        focusLink()
        return
      }
      const box = panel.current
      if (e.key !== 'Tab' || !box || !box.contains(document.activeElement)) return
      // Cycle through what the panel can focus (today only the panel itself).
      const stops = [
        box,
        ...Array.from(box.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
          (el) => !el.hasAttribute('disabled'),
        ),
      ]
      const at = stops.indexOf(document.activeElement as HTMLElement)
      const next = (at + (e.shiftKey ? -1 : 1) + stops.length) % stops.length
      e.preventDefault()
      stops[next].focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  // AntD closes on the outside mousedown, before the browser moves focus: look once it has. Focus
  // left in the hidden panel, or dropped to <body>, goes back to the link; a control the click
  // focused keeps it.
  const onOpenChange = (next: boolean) => {
    setOpen(next)
    if (next) return
    clearTimeout(closeTimer.current)
    closeTimer.current = setTimeout(() => {
      const active = document.activeElement
      const lost = !active || active === document.body || panel.current?.contains(active)
      if (lost) focusLink()
    }, 0)
  }

  const content = (
    <div
      ref={panel}
      role="dialog"
      // Tab stays inside while it is open (the trap above), so it behaves modally.
      aria-modal="true"
      aria-label={t('wip.historyDialog')}
      tabIndex={-1}
      style={{
        maxWidth: 'min(400px, calc(100vw - 32px))',
        maxHeight: 320,
        overflowY: 'auto',
        overflowWrap: 'anywhere',
      }}
    >
      {history.length === 0 ? (
        <Text type="secondary">{t('wip.noChanges')}</Text>
      ) : (
        <Rows history={history} />
      )}
    </div>
  )

  return (
    <Popover trigger="click" open={open} onOpenChange={onOpenChange} content={content}>
      <Button
        ref={link}
        type="link"
        // 24px from md, the 32px touch size below (Phase 2 touch rule).
        size={screens.md ? 'small' : 'middle'}
        icon={<HistoryOutlined aria-hidden />}
        aria-haspopup="dialog"
        aria-expanded={open}
      >
        {trigger ?? t('wip.history')}
      </Button>
    </Popover>
  )
}
