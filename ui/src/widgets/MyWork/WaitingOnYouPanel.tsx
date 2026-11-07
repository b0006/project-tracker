import type { MentionRow } from '@/entities/Team'

interface Props {
  /** `waiting_on_you` from `/me/work`; `undefined` while the first load runs. */
  items: MentionRow[] | undefined
  /** The server's `today` (TEAM_TZ), for the day labels. */
  today: string | undefined
}

/** RED scaffold for 03-07 Task 2: renders nothing until the panel is built. */
export const WaitingOnYouPanel = (_props: Props) => null
