import { useId, useState } from 'react'
import { Button, Flex, Grid, Input } from 'antd'
import { LeftOutlined, RightOutlined } from '@ant-design/icons'
import { MIN_DAY, isDay, shiftDay } from '@/entities/Daily'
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
 * The date input keeps its own draft and commits it only on blur or Enter: a native picker emits
 * every partial year as a full value while you type (`0202-11-10` on the way to 2026), and each
 * of those must not push a history entry and a request. A draft that is not a day from `MIN_DAY`
 * to today goes back to the day on screen, with no message.
 */
export const DayNavigator = ({ day, today, onChange }: Props) => {
  const screens = Grid.useBreakpoint()
  const inputId = useId()
  const onToday = day >= today
  const [draft, setDraft] = useState(day)
  const [shown, setShown] = useState(day)
  // A new day on screen (the buttons, Back, a link) replaces the draft.
  if (day !== shown) {
    setShown(day)
    setDraft(day)
  }

  const commit = () => {
    if (isDay(draft) && draft >= MIN_DAY && draft <= today) {
      if (draft !== day) onChange(draft)
    } else {
      setDraft(day)
    }
  }

  const previous = (
    <Button
      icon={<LeftOutlined aria-hidden />}
      disabled={day <= MIN_DAY}
      onClick={() => onChange(shiftDay(day, -1))}
    >
      Previous day
    </Button>
  )
  const next = (
    <Button
      icon={<RightOutlined aria-hidden />}
      iconPlacement="end"
      disabled={onToday}
      onClick={() => onChange(shiftDay(day, 1))}
    >
      Next day
    </Button>
  )
  const back = !onToday && (
    <Button type="link" onClick={() => onChange(today)}>
      Back to today
    </Button>
  )
  const picker = (
    <div style={{ width: screens.md ? 160 : '100%' }}>
      <label htmlFor={inputId}>
        <VisuallyHidden>Day</VisuallyHidden>
      </label>
      <Input
        id={inputId}
        type="date"
        value={draft}
        min={MIN_DAY}
        max={today}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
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
