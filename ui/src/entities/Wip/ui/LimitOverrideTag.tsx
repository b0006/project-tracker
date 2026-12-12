import { Tag, Tooltip } from 'antd'
import { useLanguageContext } from '@/shared/lib/language'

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
  const { t } = useLanguageContext()
  const meaning = t('wip.limitOverride', { limit, teamLimit })
  return (
    <Tooltip title={meaning}>
      <Tag variant="outlined" role="img" aria-label={meaning} style={{ marginInlineEnd: 0 }}>
        {t('wip.limitTag', { limit })}
      </Tag>
    </Tooltip>
  )
}
