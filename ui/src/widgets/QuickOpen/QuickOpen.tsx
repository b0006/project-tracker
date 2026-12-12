import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { AutoComplete, Input, Modal, Spin, Typography, theme } from 'antd'
import { PlusOutlined, SearchOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  TicketKey,
  formatTicketKey,
  parseTicketRef,
  useGetTicketQuery,
  useSearchTicketsQuery,
  type SearchHit,
} from '@/entities/Ticket'
import { CreateTicketModal } from '@/features/CreateTicket'
import { getErrorCode } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

const SEARCH_LIMIT = 8
const DEBOUNCE_MS = 250

// AutoComplete reports a picked row through onChange as well as onSelect. Row values carry this
// prefix so onChange can tell a pick from typing and leave the query alone.
const ROW = 'quick-open-row:'
const NEW_ROW = `${ROW}new`
const NEW_QUERY_ROW = `${ROW}new-query`
const STATUS_ROW = `${ROW}status`
const ticketRow = (key: string) => `${ROW}open:${key}`

const ellipsis: CSSProperties = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 }

interface Option {
  value: string
  label: ReactNode
  disabled?: boolean
  title?: string
}
interface OptionGroup {
  label: ReactNode
  title?: string
  options: Option[]
}

const useDebounced = (value: string, ms: number) => {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return debounced
}

const isNotFound = (error: unknown) =>
  getErrorCode(error) === 'not_found' ||
  (typeof error === 'object' && error !== null && 'status' in error && error.status === 404)

/**
 * FTS5 snippets wrap matches in `<b>…</b>`. The rest is user-authored text, so the snippet is
 * split on exactly those two markers into text and <Text strong> nodes. Nothing is ever parsed
 * as HTML: `<img onerror=…>` in a comment shows up as those characters (T-02-07).
 */
const renderSnippet = (snippet: string): ReactNode[] => {
  const nodes: ReactNode[] = []
  let bold = false
  snippet.split(/(<\/?b>)/).forEach((part, i) => {
    if (part === '<b>') bold = true
    else if (part === '</b>') bold = false
    else if (part) nodes.push(bold ? <Text strong key={i}>{part}</Text> : part)
  })
  return nodes
}

interface RowProps {
  id: number
  ticketKey: string
  title: string
  hint?: ReactNode
  snippet?: ReactNode
}

const TicketRow = ({ id, ticketKey, title, hint, snippet }: RowProps) => {
  const { token } = theme.useToken()
  return (
    <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: token.marginXXS, minWidth: 0 }}>
        <TicketKey id={id} ticketKey={ticketKey} />
        <span title={title} style={{ ...ellipsis, flex: 1 }}>{title}</span>
        {hint && <Text type="secondary" style={{ flex: 'none' }}>{hint}</Text>}
      </div>
      {snippet && (
        <div style={{ ...ellipsis, fontSize: token.fontSizeSM, color: token.colorTextSecondary }}>{snippet}</div>
      )}
    </div>
  )
}

const statusRow = (label: ReactNode): Option => ({ value: STATUS_ROW, disabled: true, label })

const hitOption = (h: SearchHit, commentPrefix: string): Option => ({
  value: ticketRow(h.ticket_key),
  title: `${h.ticket_key} ${h.title}`,
  label: (
    <TicketRow
      id={h.ticket_id}
      ticketKey={h.ticket_key}
      title={h.title}
      snippet={
        h.kind === 'comment' || h.snippet ? (
          <>
            {h.kind === 'comment' && commentPrefix}
            {renderSnippet(h.snippet)}
          </>
        ) : undefined
      }
    />
  ),
})

interface SearchProps {
  onOpenTicket: (key: string) => void
  onCreate: (title?: string) => void
  onClose: () => void
}

const QuickOpenSearch = ({ onOpenTicket, onCreate, onClose }: SearchProps) => {
  const { t } = useLanguageContext()
  const [query, setQuery] = useState('')
  const text = query.trim()
  const ref = parseTicketRef(text)
  const debounced = useDebounced(text, DEBOUNCE_MS)
  const searchable = ref === null && text.length >= 2

  const ticket = useGetTicketQuery(ref ?? 0, { skip: ref === null })
  const search = useSearchTicketsQuery(
    { q: debounced, limit: SEARCH_LIMIT },
    { skip: !searchable || debounced !== text },
  )

  const newQueryRow: Option = {
    value: NEW_QUERY_ROW,
    title: t('quickOpen.newTicketWith', { text }),
    label: (
      <span style={ellipsis}>
        <PlusOutlined /> {t('quickOpen.newTicketWith', { text })}
      </span>
    ),
  }

  // Free text waiting for the debounce or the response. The New-ticket row is the only enabled row
  // then, so the option list makes it active; Enter now would create a ticket when the user meant
  // the first hit. Enter is ignored until the results land; a click on the row still works.
  const searchPending = searchable && (debounced !== text || (!search.currentData && !search.isError))

  let options: (Option | OptionGroup)[]
  if (!text) {
    // Cmd+K, Enter still creates a ticket (UI-SPEC U3).
    options = [{ value: NEW_ROW, label: <span><PlusOutlined /> {t('board.newTicket')}</span> }]
  } else if (ref !== null) {
    const key = formatTicketKey(ref)
    const found = ticket.currentData
    if (found) {
      options = [{
        value: ticketRow(found.key),
        title: `${found.key} ${found.title}`,
        label: (
          <TicketRow
            id={found.id}
            ticketKey={found.key}
            title={found.title}
            hint={t('quickOpen.openTicket')}
          />
        ),
      }]
    } else if (ticket.isError) {
      options = [
        statusRow(
          isNotFound(ticket.error)
            ? t('quickOpen.notExist', { key })
            : t('quickOpen.searchFailed'),
        ),
      ]
    } else {
      // Loading: no rows, so notFoundContent shows the Spin. The option list re-picks its active
      // row only when the row count changes, so a placeholder row here would leave the loaded
      // ticket row inactive and Enter would do nothing.
      options = []
    }
  } else if (!searchable) {
    options = [newQueryRow]
  } else if (searchPending) {
    options = [statusRow(<Spin size="small" />), newQueryRow]
  } else if (search.isError || !search.currentData) {
    options = [statusRow(t('quickOpen.searchFailed')), newQueryRow]
  } else {
    // One row per ticket, keeping the first hit (the server puts an exact key hit first).
    const seen = new Set<number>()
    const tickets: Option[] = []
    const comments: Option[] = []
    const commentPrefix = t('quickOpen.commentPrefix')
    for (const h of search.currentData.items) {
      if (seen.has(h.ticket_id)) continue
      seen.add(h.ticket_id)
      ;(h.kind === 'comment' ? comments : tickets).push(hitOption(h, commentPrefix))
    }
    options = []
    if (tickets.length === 0 && comments.length === 0) {
      options.push(statusRow(t('quickOpen.noMatch', { text })))
    }
    if (tickets.length > 0) {
      options.push({
        label: t('quickOpen.groupTickets'),
        title: t('quickOpen.groupTickets'),
        options: tickets,
      })
    }
    if (comments.length > 0) {
      options.push({
        label: t('quickOpen.groupComments'),
        title: t('quickOpen.groupComments'),
        options: comments,
      })
    }
    options.push(newQueryRow)
  }

  const onSelect = (value: string | undefined) => {
    if (!value) return
    if (value === NEW_ROW) onCreate()
    else if (value === NEW_QUERY_ROW) onCreate(text)
    else if (value.startsWith(`${ROW}open:`)) onOpenTicket(value.slice(`${ROW}open:`.length))
  }

  const containerRef = useRef<HTMLDivElement>(null)

  return (
    <div
      ref={containerRef}
      // Capture phase: runs before the option list's own Enter handling (WR-UI-02).
      onKeyDownCapture={(e) => {
        if (e.key === 'Enter' && searchPending) {
          e.preventDefault()
          e.stopPropagation()
        }
      }}
    >
      <AutoComplete
        open
        virtual={false}
        defaultActiveFirstOption
        value={query}
        options={options}
        onChange={(v: string | undefined) => {
          if (typeof v === 'string' && v.startsWith(ROW)) return
          setQuery(v ?? '')
        }}
        onSelect={onSelect}
        // The option list stops Escape from reaching the Modal while it is open, so close here.
        onKeyDown={(e) => {
          if (e.key === 'Escape') onClose()
        }}
        notFoundContent={<Spin size="small" />}
        // Inside the modal, so the list moves with it while the modal animates in.
        getPopupContainer={() => containerRef.current ?? document.body}
        style={{ width: '100%' }}
      >
        <Input
          size="large"
          autoFocus
          prefix={<SearchOutlined />}
          aria-label={t('quickOpen.searchAria')}
          placeholder={t('quickOpen.placeholder')}
        />
      </AutoComplete>
    </div>
  )
}

interface Props {
  open: boolean
  onClose: () => void
  /** Runs once the palette has closed; AppShell returns focus to where Cmd+K was pressed. */
  afterClose?: () => void
}

/**
 * Cmd/Ctrl+K palette (D-04, UI-SPEC "Quick open", U3). An empty query offers New ticket. A ticket
 * ref (UL-42, ul-42, 42, #42) shows that ticket, and Enter opens it. Other text of two or more
 * characters searches tickets and comments. The create modal lives here, outside the palette's
 * Modal, so it stays open after the palette closes.
 */
export const QuickOpen = ({ open, onClose, afterClose }: Props) => {
  const navigate = useNavigate()
  const [create, setCreate] = useState<{ open: boolean; title?: string }>({ open: false })
  // A New-ticket pick hands focus to the create modal, so the palette must not pull it back.
  const handedOff = useRef(false)

  return (
    <>
      <Modal
        open={open}
        onCancel={onClose}
        title={null}
        footer={null}
        closable={false}
        width={560}
        destroyOnHidden
        afterClose={() => {
          if (handedOff.current) handedOff.current = false
          else afterClose?.()
        }}
      >
        <QuickOpenSearch
          onClose={onClose}
          onOpenTicket={(key) => {
            onClose()
            navigate(getRouteTicket(key))
          }}
          onCreate={(title) => {
            handedOff.current = true
            onClose()
            setCreate({ open: true, title })
          }}
        />
      </Modal>
      <CreateTicketModal
        open={create.open}
        defaultTitle={create.title}
        onClose={() => setCreate({ open: false })}
      />
    </>
  )
}
