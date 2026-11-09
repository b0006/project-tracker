import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Alert, Button, Flex, Segmented, theme, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { useLocation, useSearchParams } from 'react-router-dom'
import {
  TZ_STATUSES,
  normaliseTzCode,
  normaliseTzSection,
  useGetTzOverviewQuery,
  type TzStatus,
} from '@/entities/TzItem'
import { selectIsLead } from '@/entities/User'
import { ImportTzButton, ImportTzModal } from '@/features/ImportTz'
import { APP_NAME } from '@/shared/const/app'
import { RoutePaths } from '@/shared/const/router'
import { historyEntryKey } from '@/shared/lib/historyEntryKey'
import { useDocumentTitle } from '@/shared/lib/hooks'
import {
  TzCoverage,
  TzCoverageSkeleton,
  type TzFilters,
  type TzItemTarget,
  type TzItemsNav,
  type TzScope,
} from '@/widgets/TzCoverage'

const { Title, Text } = Typography

type Scope = TzScope

const SCOPE_OPTIONS: { label: string; value: Scope }[] = [
  { label: 'Required', value: 'required' },
  { label: 'All items', value: 'all' },
]

/** `q` longer than this is ignored as if absent (the server's cap). */
const Q_MAX = 200
/** The search box's text reaches the URL (and the request) this long after the last keystroke. */
const SEARCH_DELAY_MS = 300

const isTzStatus = (v: string | null): v is TzStatus =>
  v !== null && (TZ_STATUSES as readonly string[]).includes(v)

/**
 * The Items filters from the URL (UI-SPEC Contract 1). An invalid value is ignored as if absent,
 * never an error: `section` through the ASCII-checked section regex (`chat` reads as CHAT),
 * `status` one of the four, the flags only as `1`, `q` up to 200 characters.
 */
const parseFilters = (params: URLSearchParams): TzFilters => {
  const q = params.get('q') ?? ''
  const status = params.get('status')
  return {
    section: normaliseTzSection(params.get('section') ?? ''),
    status: isTzStatus(status) ? status : null,
    uncovered: params.get('uncovered') === '1',
    differs: params.get('differs') === '1',
    q: q.length <= Q_MAX ? q : '',
  }
}

/**
 * `?item=`: the raw param and its code through `normaliseTzCode` (null when malformed, so no
 * request is built from it). An empty param is absent.
 */
const parseItem = (params: URLSearchParams): TzItemTarget | null => {
  const raw = params.get('item')
  if (raw === null || raw.trim() === '') return null
  return { raw, code: normaliseTzCode(raw) }
}

const FILTER_KEYS = ['section', 'status', 'uncovered', 'differs', 'q'] as const

/** Writes one filter into the URL params: flags as `1`, and an empty value removes the key. */
const writeFilter = <K extends keyof TzFilters>(
  params: URLSearchParams,
  key: K,
  value: TzFilters[K],
) => {
  if (value === null || value === false || value === '') params.delete(key)
  else params.set(key, value === true ? '1' : String(value))
}

/**
 * `/tz` (D-13): the ТЗ coverage for every signed-in user. It always says what is going on:
 * loading, failed with a way to retry, no ТЗ yet, or the coverage (with a warning when a refresh
 * failed). Members read it; the lead's controls (Import ТЗ in the header and in the empty page,
 * the status Selects) hide by role (absent, not disabled).
 */
export const TzPage = () => {
  const { token } = theme.useToken()
  const isLead = useSelector(selectIsLead)
  useDocumentTitle(`ТЗ · ${APP_NAME}`)
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  // Only the exact value `all` widens the scope; anything else is Required, as if absent (U27,
  // Contract 1: a bad URL param is ignored, never an error).
  const scope: Scope = searchParams.get('scope') === 'all' ? 'all' : 'required'
  // Ticket statuses, and the suggestions with them, change over MCP all day: refetch on focus,
  // reconnect and every visit (UI-SPEC U28).
  // `currentData`: the answer for this scope only, so a switch never shows the other scope's
  // numbers under the new choice (the skeleton shows until the answer lands). A failed refetch
  // of the same scope keeps it.
  const { currentData: data, isError, refetch } = useGetTzOverviewQuery(
    { scope },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const reload = <Button onClick={() => void refetch()}>Reload coverage</Button>
  // One Import ТЗ dialog for the header's button and the empty page's: it lives here, so the
  // empty page going away once the import applied leaves it (and its result step) open.
  const [importOpen, setImportOpen] = useState(false)
  const openImport = () => setImportOpen(true)

  // Every URL write starts from the latest params, never from a render's closure: react-router's
  // functional `setSearchParams` updater gets the params of the render that created it, so a
  // write armed earlier (the search debounce) would put back what changed since (CR-01).
  const paramsRef = useRef(searchParams)
  useLayoutEffect(() => {
    paramsRef.current = searchParams
  }, [searchParams])

  // The search text waiting for its 300 ms, with the history entry it was typed on. Every write
  // the page makes takes it along (a filter, a jump, the scope: what was typed is not lost). Once
  // the user is on another entry (a `?item=` link, Back, leaving the page) it is dropped, so it
  // can never undo that navigation. The entry is read from the browser history, which moves as
  // soon as a navigation starts: BrowserRouter commits it in a transition, and a lazy page keeps
  // this one mounted while its chunk loads, so the timer can fire in between (R2 WR-02). Text
  // typed during the page's own navigation belongs to the entry it goes to, and stays.
  const committedKey = useRef(location.key)
  useLayoutEffect(() => {
    committedKey.current = location.key
  }, [location.key])
  const entryKey = () => historyEntryKey(committedKey.current)
  const pendingQ = useRef<{
    text: string
    entry: string
    timer: ReturnType<typeof setTimeout>
  } | null>(null)
  const takePendingQ = (): string | null => {
    const pending = pendingQ.current
    if (pending === null) return null
    clearTimeout(pending.timer)
    pendingQ.current = null
    return pending.entry === entryKey() ? pending.text : null
  }
  useEffect(
    () => () => {
      if (pendingQ.current !== null) clearTimeout(pendingQ.current.timer)
      pendingQ.current = null
    },
    [],
  )

  // The Items filters, `?item=` and the scope live in the URL (U9): a filtered view is a
  // shareable link. Clicks push a history entry; the typed search replaces it.
  const updateParams = (mutate: (params: URLSearchParams) => void, replace = false) => {
    const params = new URLSearchParams(paramsRef.current)
    const q = takePendingQ()
    if (q !== null) writeFilter(params, 'q', q)
    mutate(params)
    paramsRef.current = params
    setSearchParams(params, { replace })
  }

  // The scope (absent = required); the other params stay as they are.
  const setScope = (next: Scope) =>
    updateParams((params) => {
      if (next === 'all') params.set('scope', 'all')
      else params.delete('scope')
    })

  const items: TzItemsNav = {
    scope,
    isLead,
    filters: parseFilters(searchParams),
    item: parseItem(searchParams),
    navKey: location.key,
    onSearchChange: (text) => {
      if (pendingQ.current !== null) clearTimeout(pendingQ.current.timer)
      const timer = setTimeout(() => {
        if (pendingQ.current?.entry !== entryKey()) {
          pendingQ.current = null
          return
        }
        updateParams((params) => params.delete('item'), true)
      }, SEARCH_DELAY_MS)
      pendingQ.current = { text, entry: entryKey(), timer }
    },
    onFiltersChange: (patch) =>
      updateParams((params) => {
        params.delete('item')
        for (const key of FILTER_KEYS) {
          if (key in patch) writeFilter(params, key, patch[key] as TzFilters[typeof key])
        }
      }),
    onClearFilters: () =>
      updateParams((params) => {
        params.delete('item')
        for (const key of FILTER_KEYS) params.delete(key)
      }),
    onShowAllItems: () => updateParams((params) => params.delete('item')),
    // The scope and the filters stay in the link, so the item opens in the same scope and Show
    // all items returns to the same list.
    itemHref: (code) => {
      const params = new URLSearchParams(searchParams)
      params.set('item', code)
      return `${RoutePaths.tz}?${params}`
    },
  }

  let body
  if (isError && !data) {
    // One query feeds the tiles, Sections and Uncovered, so one Alert replaces all three.
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the ТЗ coverage."
        description="Check your connection and try again."
        action={reload}
      />
    )
  } else if (!data) {
    body = <TzCoverageSkeleton />
  } else {
    // The empty state ("No ТЗ yet") is the widget's, and with it the items request is skipped.
    body = (
      <TzCoverage
        data={data}
        isLead={isLead}
        emptyActions={isLead ? <ImportTzButton primary onOpen={openImport} /> : undefined}
        items={items}
      />
    )
  }

  return (
    <Flex vertical gap={16}>
      <Flex gap={16} justify="space-between" align="flex-start" wrap>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          {/* The page's one level-1 heading, at the 24px of a level-3 Title: the card titles
              below are level 2 and the Items group headings level 3 (R2 IN-01). */}
          <Title
            level={1}
            style={{
              margin: 0,
              fontSize: token.fontSizeHeading3,
              lineHeight: token.lineHeightHeading3,
            }}
          >
            ТЗ coverage
          </Title>
          <Text type="secondary">
            The organizer&apos;s spec, item by item: what is built, what has tickets and what nobody
            has picked up yet.
          </Text>
        </div>
        <Flex gap={8} align="flex-start" wrap>
          <Flex vertical gap={4}>
            {/* AntD draws the selected segment on colorBgElevated, never colorPrimary (UI-SPEC). */}
            <Segmented<Scope>
              aria-label="Scope"
              options={SCOPE_OPTIONS}
              value={scope}
              onChange={setScope}
            />
            {scope === 'required' ? (
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                Optional items (VOICE) are left out.
              </Text>
            ) : null}
          </Flex>
          {/* The lead's import, after the scope switch (D-12); members never see it. */}
          {isLead && <ImportTzButton onOpen={openImport} />}
        </Flex>
      </Flex>
      {isError && data ? (
        // A failed background refetch: keep the last good coverage, but say it may be out of
        // date. It goes once a fetch succeeds (isError clears).
        <Alert
          type="warning"
          showIcon
          title="Couldn't refresh the ТЗ."
          description="What you see may be out of date. Check your connection and try again."
          action={reload}
        />
      ) : null}
      {body}
      {isLead && <ImportTzModal open={importOpen} onClose={() => setImportOpen(false)} />}
    </Flex>
  )
}
