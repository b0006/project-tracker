import type { UserResponse } from '@/shared/api'

// The wire shape comes from the OpenAPI schema, so `role` and `must_change_password` follow
// the backend without a hand-kept copy.
export type User = UserResponse
