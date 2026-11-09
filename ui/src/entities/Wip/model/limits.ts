/**
 * The D-01a ranges of the three team WIP limits and of a personal override, as the client checks
 * them before a Save. They mirror `api/src/core/wip.py`; the server stays the authority and
 * answers 422 `invalid_wip_limit` with its own range, which the UI never shows as text.
 */
export const WIP_LIMIT_RANGES = {
  person_limit: { min: 1, max: 5 },
  blocked_extra: { min: 0, max: 3 },
  review_limit: { min: 1, max: 20 },
} as const

export type WipLimitField = keyof typeof WIP_LIMIT_RANGES

/** The three team fields in display order. */
export const WIP_LIMIT_FIELDS: readonly WipLimitField[] = [
  'person_limit',
  'blocked_extra',
  'review_limit',
]

/** A personal limit replaces `person_limit` for one teammate, so it takes the same range. */
export const OVERRIDE_RANGE = { min: 1, max: 5 } as const
