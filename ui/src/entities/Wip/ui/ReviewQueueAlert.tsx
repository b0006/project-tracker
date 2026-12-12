import { Alert } from 'antd'
import { Link } from 'react-router-dom'
import { getRouteActive } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { ReviewWip } from '../model/types'

interface Props {
  /** The review-queue state from `/me/work` or `/team/status` (`wip.review`, 05.4-05). */
  review: Pick<ReviewWip, 'count' | 'limit' | 'full' | 'over'>
}

/** The Active list already filters by status; the board has no status filter (UI-SPEC U9). */
const REVIEW_QUEUE_PATH = `${getRouteActive()}?status=IN_REVIEW`

/**
 * "Review queue is full (5/5). Review first." on My work and Team (D-07, UI-SPEC U8, U9): shown
 * once the queue reaches its limit (`full`), with its own wording once it is past it (`over`).
 * A soft warning, never an error, and it blocks nothing: the only action is a link to the queue.
 * The title interpolates numbers only (T-05.4-18).
 */
export const ReviewQueueAlert = ({ review }: Props) => {
  const { t } = useLanguageContext()
  if (!review.full) return null
  const title = review.over
    ? t('wip.reviewQueueOver', { count: review.count, limit: review.limit })
    : t('wip.reviewQueueFull', { count: review.count, limit: review.limit })
  return (
    <Alert
      type="warning"
      showIcon
      title={<span style={{ overflowWrap: 'anywhere' }}>{title}</span>}
      action={<Link to={REVIEW_QUEUE_PATH}>{t('wip.openReviewQueue')}</Link>}
    />
  )
}
