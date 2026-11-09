import { useEffect, useRef, useState } from 'react'
import { Button, Flex, Grid, Popover, Typography, theme } from 'antd'
import { HistoryOutlined } from '@ant-design/icons'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import type { TeamSettingsChange } from '../model/types'

const { Text } = Typography

/** `team_settings_service.HISTORY_LIMIT`: the server sends at most the last 20 changes. */
const HISTORY_LIMIT = 20

const TEAM_FIELD: Record<string, string> = {
  wip_person_limit: 'per-person limit',
  wip_blocked_extra: 'extra when blocked',
  wip_review_limit: 'review queue',
}

const OVERRIDE_PREFIX = 'override:'

type NameOf = (id: number) => string | undefined

const overrideId = (field: string): number | undefined => {
  if (!field.startsWith(OVERRIDE_PREFIX)) return undefined
  const id = Number(field.slice(OVERRIDE_PREFIX.length))
  return Number.isInteger(id) ? id : undefined
}

/**
 * One history row as a sentence (UI-SPEC "History row"): `Andrew changed review queue 5 → 7`.
 * A null value is the env default on a team field and "none" on a personal limit.
 */
const rowSentence = (c: TeamSettingsChange, nameOf?: NameOf): string => {
  const isOverride = c.field.startsWith(OVERRIDE_PREFIX)
  let what: string
  if (Object.hasOwn(TEAM_FIELD, c.field)) {
    what = TEAM_FIELD[c.field]
  } else if (isOverride) {
    const id = overrideId(c.field)
    const name = c.subject_user?.name || (id !== undefined ? nameOf?.(id) : undefined)
    what = `${name || 'a teammate'}'s limit`
  } else {
    what = 'a limit'
  }
  const value = (v: number | null) => (v === null ? (isOverride ? 'none' : 'default') : String(v))
  const who = c.changed_by.name || 'Someone'
  return `${who} changed ${what} ${value(c.old_value)} → ${value(c.new_value)}`
}

const Rows = ({ history, nameOf }: { history: TeamSettingsChange[]; nameOf?: NameOf }) => {
  const { token } = theme.useToken()
  const small = { fontSize: token.fontSizeSM }
  return (
    <Flex vertical gap={8}>
      {history.map((c) => (
        <Flex key={c.id} vertical gap={4} data-testid="wip-history-row">
          <Text>{rowSentence(c, nameOf)}</Text>
          <Text type="secondary" style={small}>
            {formatTimestamp(c.changed_at)}
          </Text>
        </Flex>
      ))}
      {history.length >= HISTORY_LIMIT && (
        <Text type="secondary" style={small}>
          Showing the last 20 changes.
        </Text>
      )}
    </Flex>
  )
}

/** Only mounted when an override row lacks `subject_user`, so the users list loads only then. */
const RowsWithUserNames = ({ history }: { history: TeamSettingsChange[] }) => {
  const { byId } = useUsersById()
  return <Rows history={history} nameOf={(id) => byId.get(id)?.name} />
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
 * Esc closes it and gives focus back to the link.
 */
export const WipHistoryPopover = ({ history, trigger = 'History' }: Props) => {
  const screens = Grid.useBreakpoint()
  const [open, setOpen] = useState(false)
  const link = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLDivElement>(null)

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
      if (e.key !== 'Escape') return
      setOpen(false)
      link.current?.focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  const needsNames = history.some((c) => c.field.startsWith(OVERRIDE_PREFIX) && !c.subject_user)

  const content = (
    <div
      ref={panel}
      role="dialog"
      aria-label="WIP limit history"
      tabIndex={-1}
      style={{
        maxWidth: 'min(400px, calc(100vw - 32px))',
        maxHeight: 320,
        overflowY: 'auto',
        overflowWrap: 'anywhere',
      }}
    >
      {history.length === 0 ? (
        <Text type="secondary">No changes yet. The limits are the server defaults.</Text>
      ) : needsNames ? (
        <RowsWithUserNames history={history} />
      ) : (
        <Rows history={history} />
      )}
    </div>
  )

  return (
    <Popover trigger="click" open={open} onOpenChange={setOpen} content={content}>
      <Button
        ref={link}
        type="link"
        // 24px from md, the 32px touch size below (Phase 2 touch rule).
        size={screens.md ? 'small' : 'middle'}
        icon={<HistoryOutlined aria-hidden />}
        aria-haspopup="dialog"
        aria-expanded={open}
      >
        {trigger}
      </Button>
    </Popover>
  )
}
