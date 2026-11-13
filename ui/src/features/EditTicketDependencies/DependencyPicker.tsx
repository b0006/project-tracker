import { useRef, useState, type ReactNode } from 'react'
import { Select, Spin } from 'antd'
import { useSearchTicketsQuery, type SearchHit } from '@/entities/Ticket'
import { pickerOptions } from './pickerOptions'
import { useDebouncedValue } from './useDebouncedValue'

// The server answers at most this many hits per search (UI-SPEC Contract 1 "Search").
const SEARCH_LIMIT = 20

// The picker's `notFoundContent` lines (UI-SPEC "Picker notFoundContent").
const HINT = 'Type a key like UL-42 or words from the title.'
const NO_MATCH = 'No ticket matches.'
const SEARCH_FAILED = "Couldn't search. Try again."

interface Option {
  value: string
  label: string
  title: string
}

interface Props {
  /** The picker's accessible name, e.g. `Find a ticket UL-42 needs`. */
  ariaLabel: string
  /** The ticket the card is on: never offered. */
  self: string
  /** Every key already in Needs or Blocks: never offered (UI-SPEC P10). */
  excluded: readonly string[]
  /** A request of the card is running: show loading and ignore picks, keeping the search text
   *  and the popup, so the user picks again once it is done instead of losing the choice. */
  busy: boolean
  onPick: (hit: SearchHit) => void
  /** Fold back into the + button: blur with an empty search, or Esc. */
  onClose: (reason: 'blur' | 'escape') => void
}

/**
 * The + Needs / + Blocks search picker (D-12, UI-SPEC P9, P10, Contract 3): focused and open when
 * it appears, server search debounced by 250 ms, one option per ticket. After a pick it stays
 * open and cleared, so the next pick costs one click. Titles are React text only (T-09-27).
 */
export const DependencyPicker = ({ ariaLabel, self, excluded, busy, onPick, onClose }: Props) => {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(true)
  // A single Select always closes itself after a pick (a delayed close); this one stays open.
  const keepOpen = useRef(false)
  const debounced = useDebouncedValue(text)
  const q = debounced.trim()
  const search = useSearchTicketsQuery({ q, limit: SEARCH_LIMIT }, { skip: q === '' })

  const typed = text.trim() !== ''
  const settled = debounced === text
  const hits = typed && settled ? pickerOptions(search.currentData?.items, { self, excluded }) : []
  const options: Option[] = hits.map((h) => ({
    value: h.ticket_key,
    label: `${h.ticket_key} · ${h.title}`,
    title: h.title,
  }))

  let notFound: ReactNode = NO_MATCH
  if (!typed) notFound = HINT
  else if (!settled || search.isFetching) notFound = <Spin size="small" />
  else if (search.isError) notFound = SEARCH_FAILED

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
      showSearch={{ filterOption: false, searchValue: text, onSearch: setText }}
      options={options}
      loading={busy}
      notFoundContent={notFound}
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
        // IN-02: the card runs one request at a time and would drop this pick; leave the text
        // and the options as they are, so the same pick works once `busy` clears.
        if (busy) return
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
