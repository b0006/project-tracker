import { useId } from 'react'
import { Button, Flex, Grid, Input } from 'antd'
import { LeftOutlined, RightOutlined } from '@ant-design/icons'
import { isDay, shiftDay } from '@/entities/Daily'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

interface Props {
  /** The day on screen (`YYYY-MM-DD`, the server's team day). */
  day: string
  /** The server's team today; never the browser's date. */
  today: string
  /** A day up to `today` was picked. The page turns it into `?day=` (a push, so Back works). */
  onChange: (day: string) => void
}

/**
 * Moving between team days on `/daily` (D-13; UI-SPEC "Day navigation", §6, U22): Previous day,
 * a native date input (no `dayjs`) with `max` = today and a visually hidden label, Next day
 * (disabled on today) and Back to today (only off today). Below `md` it wraps: Previous · Next on
 * one row, the date input full width on the next.
 */
export const DayNavigator = ({ day, today, onChange }: Props) => {
  const screens = Grid.useBreakpoint()
  const inputId = useId()
  const onToday = day >= today

  const previous = (
    <Button icon={<LeftOutlined aria-hidden />} onClick={() => onChange(shiftDay(day, -1))}>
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
        value={day}
        max={today}
        onChange={(e) => {
          // A cleared input or a typed future day is not a day to show.
          const value = e.target.value
          if (isDay(value) && value <= today) onChange(value)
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
