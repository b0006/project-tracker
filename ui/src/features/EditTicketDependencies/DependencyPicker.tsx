import { useMemo, useRef, useState } from 'react'
import { Select } from 'antd'
import { useSearchTicketsQuery, type SearchHit } from '@/entities/Ticket'
import { useDebouncedValue } from './useDebouncedValue'

// The server answers at most this many hits per search (UI-SPEC Contract 1 "Search").
const SEARCH_LIMIT = 20

interface Option {
  value: string
  label: string
  title: string
}

interface Props {
  /** The picker's accessible name, e.g. `Find a ticket UL-42 needs`. */
  ariaLabel: string
  /** Keys never offered: the ticket itself and every key already in Needs or Blocks. */
  excluded: readonly string[]
  /** A request of the card is running: show loading; the card ignores picks meanwhile. */
  busy: boolean
  onPick: (hit: SearchHit) => void
  /** Fold back into the + button (blur with an empty search, Esc). */
  onClose: (reason: 'blur' | 'escape') => void
}

/**
 * The + Needs / + Blocks search picker (D-12, UI-SPEC P9, Contract 3): focused and open when it
 * appears, server search debounced by 250 ms, one option per ticket hit. After a pick it stays
 * open and cleared for the next one. Titles are React text only (T-09-27).
 */
export const DependencyPicker = ({ ariaLabel, excluded, busy, onPick, onClose }: Props) => {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(true)
  // A single Select always closes after a pick (a delayed close); this card keeps it open.
  const keepOpen = useRef(false)
  const debounced = useDebouncedValue(text)
  const q = debounced.trim()
  const search = useSearchTicketsQuery({ q, limit: SEARCH_LIMIT }, { skip: q === '' })

  const hits = useMemo(() => {
    const skip = new Set(excluded)
    return (search.currentData?.items ?? []).filter(
      (h) => h.kind === 'ticket' && !skip.has(h.ticket_key),
    )
  }, [search.currentData, excluded])
  const options: Option[] = hits.map((h) => ({
    value: h.ticket_key,
    label: `${h.ticket_key} · ${h.title}`,
    title: h.title,
  }))

  return (
    <Select<string | null, Option>
      aria-label={ariaLabel}
      placeholder="Key or title…"
      value={null}
      autoFocus
      open={open}
      onOpenChange={(next) => {
        if (!next && keepOpen.current) {
          keepOpen.current = false
          return
        }
        setOpen(next)
      }}
      showSearch={{
        filterOption: false,
        searchValue: text,
        onSearch: setText,
      }}
      options={options}
      loading={busy}
      notFoundContent="No ticket matches."
      // Wider than the ~300px column, never wider than the screen (the ТЗ card's UAT 6 cap).
      popupMatchSelectWidth={false}
      styles={{ popup: { root: { maxWidth: 'min(480px, calc(100vw - 48px))' } } }}
      style={{ width: '100%' }}
      optionRender={(o) => (
        <span
          title={o.data.title}
          style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
        >
          {o.label}
        </span>
      )}
      onChange={(key) => {
        const hit = hits.find((h) => h.ticket_key === key)
        if (!hit) return
        keepOpen.current = true
        setText('')
        onPick(hit)
      }}
      onBlur={() => {
        if (text.trim() === '') onClose('blur')
      }}
      onKeyDown={(e) => {
        if (e.key === 'Escape') onClose('escape')
      }}
    />
  )
}
