export interface ApiTokenListItem {
  id: number
  name: string
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}

export interface ApiTokenCreateResponse {
  id: number
  name: string
  token: string // raw, shown once
  created_at: string
}
