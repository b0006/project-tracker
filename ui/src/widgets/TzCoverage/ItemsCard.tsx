import { memo, useEffect, useRef, useState, type Ref } from 'react'
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Empty,
  Flex,
  Grid,
  Input,
  Select,
  Skeleton,
  type InputRef,
} from 'antd'
import { SearchOutlined } from '@ant-design/icons'
import {
  TZ_STATUSES,
  tzStatusWord,
  useGetTzItemQuery,
  useListTzItemsQuery,
  type TzItemRow,
  type TzSectionRow,
  type TzStatus,
} from '@/entities/TzItem'
import { historyEntryKey } from '@/shared/lib/historyEntryKey'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { CountTitle } from './CountTitle'
import { ItemRow } from './ItemRow'
import { useCardBody } from './useCardBody'

export type TzScope = 'required' | 'all'

/** The Items filters, as the page parsed them from the URL (UI-SPEC Contract 1). */
export interface TzFilters {
  section: string | null
  status: TzStatus | null
  uncovered: boolean
  differs: boolean
  q: string
}

/** `?item=`: the raw param (React text in the warning) and its code, null when malformed. */
export interface TzItemTarget {
  raw: string
  code: string | null
}

/** What the page owns: the scope, the role, the URL params and their setters. */
export interface TzItemsNav {
  scope: TzScope
  /** The page passes the role; the widget reads none (FSD). */
  isLead: boolean
  filters: TzFilters
  item: TzItemTarget | null
  /**
   * Changes on every navigation (the location key): the search box then shows the URL's `q`
   * again, also when a navigation dropped text that was still waiting to be sent. Text typed
   * while that navigation was pending (on the history entry it lands on) stays in the box.
   */
  navKey?: string
  /**
   * Every keystroke in search. The page owns the 300 ms debounce, so a filter change or a jump
   * made meanwhile takes the typed text along instead of being undone by it (CR-01).
   */
  onSearchChange: (text: string) => void
  /** Sets these filters and drops `item`. */
  onFiltersChange: (patch: Partial<TzFilters>) => void
  /** Clears every filter (and `item`); the scope stays. */
  onClearFilters: () => void
  /** Drops `item`: the earlier filters, still in the URL, come back. */
  onShowAllItems: () => void
  /**
   * The link to one item's view (the Uncovered card's codes), built from the current URL so the
   * scope and the filters stay and Show all items brings them back.
   */
  itemHref?: (code: string) => string
}

export interface ItemsCardProps extends TzItemsNav {
  /** The Section filter's options, in the overview's order. */
  sections: TzSectionRow[]
  /** The overview's count of items whose tickets suggest another status (the lead's hint). */
  differsCount?: number
  /** The hint's Review them: turn Suggestion differs on and jump to the list. */
  onReviewDiffers?: () => void
}

/** The search box's cap, the server's `q` limit. */
const Q_MAX = 200

const REFETCH = { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true }

const ITEM_FORMS: CountForms = {
  one: 'item',
  ruOne: 'пункт',
  ruFew: 'пункта',
  ruMany: 'пунктов',
}
const STATUS_FORMS: CountForms = {
  one: 'status',
  many: 'statuses',
  ruOne: 'статус',
  ruFew: 'статуса',
  ruMany: 'статусов',
}

const hasFilters = (f: TzFilters) =>
  f.section !== null || f.status !== null || f.uncovered || f.differs || f.q !== ''

/**
 * The rows in the server's order (section order, then number), a heading before each section.
 * The heading sits inside its section's first row, so the list holds the rows only: a screen
 * reader counts 191 items for 191 rows, and the positions match (ui-core IN-02).
 * `busy`: the rows of the previous filters, dimmed until the next answer lands. Memoised: a URL
 * change or a refetch re-renders the card, not up to 191 rows (RTK Query keeps the list's identity
 * across an unchanged refetch, and each unchanged row's, through structural sharing).
 */
const ItemList = memo(function ItemList({
  items,
  isLead,
  busy = false,
}: {
  items: TzItemRow[]
  isLead: boolean
  busy?: boolean
}) {
  const { t } = useLanguageContext()
  return (
    <ul
      role="list"
      aria-label={t('tz.itemsAria')}
      aria-busy={busy || undefined}
      style={{ listStyle: 'none', margin: 0, padding: 0, opacity: busy ? 0.6 : undefined }}
    >
      {items.map((item, i) => {
        const newSection = i === 0 || items[i - 1].section !== item.section
        return (
          <ItemRow
            key={item.code}
            item={item}
            isLead={isLead}
            first={newSection}
            heading={newSection}
            firstInList={i === 0}
          />
        )
      })}
    </ul>
  )
})

const LoadError = ({ onReload }: { onReload: () => void }) => {
  const { t } = useLanguageContext()
  return (
    <Alert
      type="error"
      showIcon
      title={t('tz.itemsLoadFailed')}
      description={t('tz.checkConnection')}
      action={<Button onClick={onReload}>{t('tz.reloadItems')}</Button>}
    />
  )
}

const isNotFound = (error: unknown) =>
  typeof error === 'object' && error !== null && 'status' in error && error.status === 404

/**
 * `?item=` (D-14, UI-SPEC "Single item"): only that row, under an info Alert, focused once when it
 * lands. A malformed code sends no request; a malformed or unknown one gets the warning with the
 * raw param as React text. Show all items brings the list (and the earlier filters) back.
 */
const SingleItem = ({
  target,
  isLead,
  onShowAllItems,
}: {
  target: TzItemTarget
  isLead: boolean
  onShowAllItems: () => void
}) => {
  const { code } = target
  const { t } = useLanguageContext()
  const { currentData: item, isError, error, refetch } = useGetTzItemQuery(
    { code: code ?? '' },
    { skip: code === null, ...REFETCH },
  )
  const rowRef = useRef<HTMLDivElement>(null)
  const focusedFor = useRef<string | null>(null)
  useEffect(() => {
    if (!item || focusedFor.current === item.code) return
    focusedFor.current = item.code
    rowRef.current?.focus()
  }, [item])

  const showAll = (
    <Button type="link" size="small" onClick={onShowAllItems}>
      {t('tz.showAllItems')}
    </Button>
  )
  if (code === null || (isError && isNotFound(error))) {
    return (
      <Alert
        type="warning"
        showIcon
        title={t('tz.itemMissing', { raw: target.raw })}
        action={showAll}
      />
    )
  }
  let row
  if (item) {
    row = (
      <div ref={rowRef} tabIndex={-1} style={{ outline: 'none' }}>
        <ItemList items={[item]} isLead={isLead} />
      </div>
    )
  } else if (isError) {
    row = <LoadError onReload={() => void refetch()} />
  } else {
    row = <Skeleton active paragraph={{ rows: 2 }} />
  }
  return (
    <Flex vertical gap={16}>
      <Alert type="info" showIcon title={t('tz.showingOnly', { code })} action={showAll} />
      {row}
    </Flex>
  )
}

interface FilterBarProps {
  filters: TzFilters
  navKey?: string
  sections: TzSectionRow[]
  onSearchChange: TzItemsNav['onSearchChange']
  onFiltersChange: TzItemsNav['onFiltersChange']
  onClear: () => void
  searchRef: Ref<InputRef>
}

/**
 * The filter bar (UI-SPEC U9, U10): search, Section, Status, the two checkboxes and Clear filters,
 * full width one per line below md. Filtering is the server's (D-08). The search text lives here,
 * so a keystroke re-renders the bar only, never the list (ui-core WR-03); it reaches the URL (and
 * the request) 300 ms after the last keystroke, through the page's debounce. On every navigation,
 * and whenever the URL's q changes, the box shows the URL's q.
 */
const FilterBar = ({
  filters,
  navKey,
  sections,
  onSearchChange,
  onFiltersChange,
  onClear,
  searchRef,
}: FilterBarProps) => {
  const screens = Grid.useBreakpoint()
  const { language, t } = useLanguageContext()
  const wide = (px: number) => (screens.md ? px : '100%')
  const statusOptions = TZ_STATUSES.map((value) => ({
    value,
    label: tzStatusWord(value, language),
  }))
  const [searchText, setSearchText] = useState(filters.q)
  // The history entry the last keystroke was typed on, while that text may still be waiting.
  const [typedOn, setTypedOn] = useState<string | null>(null)
  const [synced, setSynced] = useState({ q: filters.q, navKey })
  if (filters.q !== synced.q || navKey !== synced.navKey) {
    setSynced({ q: filters.q, navKey })
    // Text typed while this navigation was pending (on the entry it lands on) is still waiting
    // for its 300 ms on the page, so the box keeps it (R2 WR-02).
    if (navKey === undefined || typedOn !== navKey) {
      setSearchText(filters.q)
      setTypedOn(null)
    }
  }
  const onSearchText = (text: string) => {
    setSearchText(text)
    if (navKey !== undefined) setTypedOn(historyEntryKey(navKey))
    onSearchChange(text)
  }
  const clear = () => {
    setSearchText('')
    onClear()
  }
  return (
    <Flex wrap gap={8} align="center">
      <Input
        ref={searchRef}
        allowClear
        aria-label={t('tz.searchAria')}
        placeholder={t('tz.searchPlaceholder')}
        prefix={<SearchOutlined aria-hidden />}
        maxLength={Q_MAX}
        value={searchText}
        onChange={(e) => onSearchText(e.target.value)}
        style={{ width: wide(240) }}
      />
      <Select<string>
        allowClear
        showSearch={{ optionFilterProp: 'label' }}
        aria-label={t('tz.sectionFilterAria')}
        placeholder={t('tz.allSections')}
        value={filters.section ?? undefined}
        onChange={(section) => onFiltersChange({ section: section ?? null })}
        options={sections.map((s) => ({ value: s.code, label: `${s.code} · ${s.title}` }))}
        style={{ width: wide(240) }}
      />
      <Select<TzStatus>
        allowClear
        aria-label={t('tz.statusFilterAria')}
        placeholder={t('tz.anyStatus')}
        value={filters.status ?? undefined}
        onChange={(status) => onFiltersChange({ status: status ?? null })}
        options={statusOptions}
        style={{ width: wide(160) }}
      />
      <Flex wrap gap={8} align="center">
        <Checkbox
          checked={filters.uncovered}
          onChange={(e) => onFiltersChange({ uncovered: e.target.checked })}
        >
          {t('tz.uncoveredOnly')}
        </Checkbox>
        <Checkbox
          checked={filters.differs}
          onChange={(e) => onFiltersChange({ differs: e.target.checked })}
        >
          {t('tz.suggestionDiffers')}
        </Checkbox>
      </Flex>
      {hasFilters(filters) || searchText !== '' ? (
        <Button type="link" onClick={clear}>
          {t('tz.clearFilters')}
        </Button>
      ) : null}
    </Flex>
  )
}

/**
 * The Items card (D-08, D-13, UI-SPEC U10, U11): every ТЗ item the server returns for the scope
 * and the URL filters, with its text, status and tickets. Never a Table and never paged: at most
 * 191 rows. Ticket statuses, and the suggestions with them, change over MCP all day: refetch on
 * focus, reconnect and every visit.
 */
export const ItemsCard = ({
  scope,
  isLead,
  filters,
  item,
  navKey,
  sections,
  onSearchChange,
  onFiltersChange,
  onClearFilters,
  onShowAllItems,
  differsCount = 0,
  onReviewDiffers,
  headingRef,
}: ItemsCardProps & { headingRef?: Ref<HTMLDivElement> }) => {
  const cardBody = useCardBody()
  const { language, t } = useLanguageContext()
  const searchRef = useRef<InputRef>(null)

  // Clear filters (the bar's link and the empty state's button) puts the cursor back in search.
  const clear = () => {
    onClearFilters()
    searchRef.current?.focus()
  }

  const q = filters.q.trim()
  const { data, currentData, isFetching, isError, refetch } = useListTzItemsQuery(
    {
      scope,
      section: filters.section ?? undefined,
      status: filters.status ?? undefined,
      uncovered: filters.uncovered || undefined,
      differs: filters.differs || undefined,
      q: q === '' ? undefined : q,
    },
    { skip: item !== null, ...REFETCH },
  )

  let body
  let count: number | undefined
  if (item !== null) {
    body = <SingleItem target={item} isLead={isLead} onShowAllItems={onShowAllItems} />
  } else {
    // `data` may still be the previous filters' answer while this one loads (`busy`): its rows
    // stay, dimmed and busy, but its count and its "nothing matches" are not this filter's.
    const busy = isFetching && currentData === undefined
    let list
    if (isError && !currentData) {
      list = <LoadError onReload={() => void refetch()} />
    } else if (!data || (busy && data.items.length === 0)) {
      list = <Skeleton active paragraph={{ rows: 8 }} />
    } else if (data.items.length === 0) {
      count = 0
      list = (
        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('tz.noMatches')}>
          {hasFilters(filters) ? <Button onClick={clear}>{t('tz.clearFilters')}</Button> : null}
        </Empty>
      )
    } else {
      // The title counts the rows the current filters return: bare while they load.
      count = busy ? undefined : data.items.length
      list = <ItemList items={data.items} isLead={isLead} busy={busy} />
    }
    body = (
      <Flex vertical gap={16}>
        <FilterBar
          filters={filters}
          navKey={navKey}
          sections={sections}
          onSearchChange={onSearchChange}
          onFiltersChange={onFiltersChange}
          onClear={clear}
          searchRef={searchRef}
        />
        {isLead && differsCount > 0 && onReviewDiffers ? (
          // The lead's hint (U15): members never get it (absent, not disabled).
          <Alert
            type="info"
            showIcon
            title={
              differsCount === 1
                ? t('tz.differsOne', { statuses: counted(differsCount, language, STATUS_FORMS) })
                : t('tz.differsMany', { statuses: counted(differsCount, language, STATUS_FORMS) })
            }
            action={
              <Button type="link" size="small" onClick={onReviewDiffers}>
                {t('tz.reviewThem')}
              </Button>
            }
          />
        ) : null}
        {list}
      </Flex>
    )
  }

  const title = (
    <CountTitle
      id="tz-items-heading"
      ref={headingRef}
      tabIndex={-1}
      title={t('tz.items')}
      count={count}
      unit={ITEM_FORMS}
    />
  )
  return (
    <Card title={title} styles={cardBody}>
      {body}
    </Card>
  )
}
