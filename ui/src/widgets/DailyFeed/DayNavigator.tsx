import { useEffect, useId, useRef, useState } from 'react'
import { Button, Flex, Grid, Input } from 'antd'
import { LeftOutlined, RightOutlined } from '@ant-design/icons'
import { MIN_DAY, isDay, shiftDay } from '@/entities/Daily'
import { useLanguageContext } from '@/shared/lib/language'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

interface Props {
  /** The day on screen (`YYYY-MM-DD`, the server's team day). */
  day: string
  /** The server's team today; never the browser's date. */
  today: string
  /** A day from `MIN_DAY` up to `today` was picked. The page turns it into `?day=` (a push). */
  onChange: (day: string) => void
}

/**
 * Moving between team days on `/daily` (D-13; UI-SPEC "Day navigation", §6, U22): Previous day,
 * a native date input (no `dayjs`) with `min` = `MIN_DAY`, `max` = today and a visually hidden
 * label, Next day (disabled on today) and Back to today (only off today). Below `md` it wraps:
 * Previous · Next on one row, the date input full width on the next.
 *
 * The date input keeps its own draft. A change from a pointer pick (the native calendar, a phone's
 * picker: no keydown since the last pointer press) commits at once when it is a complete, real day
 * from `MIN_DAY` to today, since focus stays on the input there and no blur would come. Keyboard
 * edits (any keydown since the last pointer press: arrow steps, typed digits) commit only on blur
 * or Enter, so holding ArrowDown or typing `1` then `0` in the month pushes no day per step. The
 * partial years a native input emits while you type are all before `MIN_DAY` anyway. Blur and
 * Enter put a draft that is not such a day back to the day on screen, with no message. Each
 * commit is one push (the page's), so Back works. Every move starts
 * from the day last sent, not only the one on screen: the page's navigation may land after the
 * next event, so a typed day, then blur and Previous day, pushes the typed day once and then the
 * day before it.
 */
export const DayNavigator = ({ day, today, onChange }: Props) => {
  const screens = Grid.useBreakpoint()
  const { t } = useLanguageContext()
  const inputId = useId()
  const onToday = day >= today
  const [draft, setDraft] = useState(day)
  const [shown, setShown] = useState(day)
  // A new day on screen (the buttons, Back, a link) replaces the draft.
  if (day !== shown) {
    setShown(day)
    setDraft(day)
  }

  // A keydown came since the last pointer press: changes wait for blur or Enter.
  const keyed = useRef(false)

  // The day last sent to the page, until it is the day on screen.
  const sent = useRef<string | null>(null)
  useEffect(() => {
    sent.current = null
  }, [day])
  const current = () => sent.current ?? day

  const valid = (value: string) => isDay(value) && value >= MIN_DAY && value <= today
  /** One push per move: never the day already sent or on screen, never out of range. */
  const go = (to: string) => {
    if (!valid(to) || to === current()) return
    sent.current = to
    onChange(to)
  }

  // Blur and Enter: a valid draft goes on screen (once); anything else goes back.
  const commit = () => {
    if (valid(draft)) go(draft)
    else setDraft(day)
  }

  const previous = (
    <Button
      icon={<LeftOutlined aria-hidden />}
      disabled={day <= MIN_DAY}
      onClick={() => go(shiftDay(current(), -1))}
    >
      {t('daily.previousDay')}
    </Button>
  )
  const next = (
    <Button
      icon={<RightOutlined aria-hidden />}
      iconPlacement="end"
      disabled={onToday}
      onClick={() => go(shiftDay(current(), 1))}
    >
      {t('daily.nextDay')}
    </Button>
  )
  const back = !onToday && (
    <Button type="link" onClick={() => go(today)}>
      {t('daily.backToToday')}
    </Button>
  )
  const picker = (
    <div style={{ width: screens.md ? 160 : '100%' }}>
      <label htmlFor={inputId}>
        <VisuallyHidden>{t('daily.dayLabel')}</VisuallyHidden>
      </label>
      <Input
        id={inputId}
        type="date"
        value={draft}
        min={MIN_DAY}
        max={today}
        onPointerDown={() => {
          keyed.current = false
        }}
        onChange={(e) => {
          const value = e.target.value
          setDraft(value)
          if (!keyed.current) go(value)
        }}
        onBlur={commit}
        onKeyDown={(e) => {
          keyed.current = true
          if (e.key === 'Enter') commit()
        }}
      />
    </div>
  )

  if (screens.md) {
    return (
      <Flex align="center" gap={8} wrap>
        {previous}
        {picker}
        {next}
        {back}
      </Flex>
    )
  }
  return (
    <Flex vertical gap={8}>
      <Flex align="center" gap={8} wrap>
        {previous}
        {next}
        {back}
      </Flex>
      {picker}
    </Flex>
  )
}
