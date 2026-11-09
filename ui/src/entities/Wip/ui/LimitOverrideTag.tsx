import { Tag, Tooltip } from 'antd'

interface Props {
  /** The lead's personal limit for this person (`GET /team/settings` `overrides[].person_limit`). */
  limit: number
  /** The team per-person limit (`GET /team/settings` `wip.person_limit`). */
  teamLimit: number
}

/**
 * `limit 2` in a Team person card's name row (D-01c, UI-SPEC U10): a neutral outlined tag with
 * no icon, because a personal limit is a fact, not an alarm. Its meaning is the tooltip and the
 * aria-label (role="img", like `StuckTag`).
 */
export const LimitOverrideTag = ({ limit, teamLimit }: Props) => {
  const meaning = `A lead set a personal WIP limit of ${limit} (team limit ${teamLimit}).`
  return (
    <Tooltip title={meaning}>
      <Tag variant="outlined" role="img" aria-label={meaning} style={{ marginInlineEnd: 0 }}>
        {`limit ${limit}`}
      </Tag>
    </Tooltip>
  )
}
