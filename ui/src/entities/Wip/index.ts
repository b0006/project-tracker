import './api/cacheTags'

export type { Wip, WipLimits, ReviewWip, PersonWip } from './model/types'
// The WIP read is generated from the OpenAPI schema (tag `team`); the rest of the UI reaches it
// only through this barrel. Run `npm run codegen` after changing the route.
export { useGetWipQuery } from '@/shared/api'
