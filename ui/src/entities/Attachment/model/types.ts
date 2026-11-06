export interface Attachment {
  id: number
  ticket_id: number | null
  comment_id: number | null
  uploader_id: number
  filename: string
  mime_type: string
  size_bytes: number
  url: string
  created_at: string
}
