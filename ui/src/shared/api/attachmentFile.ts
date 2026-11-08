import { API_BASE_URL } from './apiConfig'
import { refreshAccessToken } from './rtkApi'
import { getAccessToken } from './tokenManager'

/**
 * Attachment files for links and images in markdown (R2 WR-01). `GET /api/v1/attachments/{id}`
 * takes only a Bearer token, and the access token lives in memory, so neither a plain link nor
 * `<img src>` can load one: both would get a 401. These helpers fetch the file with the token and
 * hand it over as a blob (the CSP allows `blob:` images), the way `widgets/AttachmentsPanel` does.
 */

// The attachment route, as a path on this origin; a query or hash after the id is ignored.
const ATTACHMENT_PATH = /^\/api\/v1\/attachments\/(\d+)(?=[?#]|$)/

/** `/api/v1/attachments/{id}` for a same-origin path to an attachment, otherwise null. */
export const attachmentPath = (path: string): string | null => {
  const id = ATTACHMENT_PATH.exec(path)?.[1]
  return id ? `/api/v1/attachments/${id}` : null
}

/** The attachment id in an attachment path, for a fallback file name. */
export const attachmentId = (path: string): string | null => ATTACHMENT_PATH.exec(path)?.[1] ?? null

// Only these server-sniffed types are images (D-22): the server serves everything else as an
// opaque download, and so do we. An SVG or HTML file never gets an image/* type in this set.
const INLINE_TYPES: ReadonlySet<string> = new Set(['image/png', 'image/jpeg', 'image/gif', 'image/webp'])

export interface AttachmentFile {
  /** Typed only from the server's sniffed type, and only for the inline images above. */
  blob: Blob
  /** From `Content-Disposition` (unreadable cross-origin in dev without an exposed header). */
  filename: string | null
  /** A PNG, JPEG, GIF or WebP the browser may show. */
  inline: boolean
}

const request = (path: string, signal?: AbortSignal) =>
  fetch(`${API_BASE_URL}${path}`, {
    headers: { Authorization: `Bearer ${getAccessToken() ?? ''}` },
    signal,
  })

const dispositionFilename = (header: string | null): string | null => {
  if (!header) return null
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header)?.[1]
  if (encoded) {
    try {
      return decodeURIComponent(encoded)
    } catch {
      // Malformed: fall back to the ASCII name.
    }
  }
  return /filename="([^"]*)"/i.exec(header)?.[1] || null
}

/**
 * Fetches an attachment with the in-memory token. A 401 (the token expired since the page loaded)
 * refreshes once and retries, as the RTK base query does. A failure throws `{ status, data }`, so
 * `getErrorCode` maps it like an RTK error; a network failure throws the fetch's TypeError.
 */
export async function fetchAttachment(path: string, signal?: AbortSignal): Promise<AttachmentFile> {
  let r = await request(path, signal)
  if (r.status === 401) {
    const { token } = await refreshAccessToken()
    if (token) r = await request(path, signal)
  }
  if (!r.ok) {
    const data: unknown = await r.json().catch(() => undefined)
    throw { status: r.status, data }
  }
  const type = (r.headers.get('Content-Type') ?? '').split(';')[0].trim().toLowerCase()
  const inline = INLINE_TYPES.has(type)
  const blob = new Blob([await r.arrayBuffer()], {
    type: inline ? type : 'application/octet-stream',
  })
  return { blob, filename: dispositionFilename(r.headers.get('Content-Disposition')), inline }
}

/** Saves a blob under a file name through a temporary download link. */
export function saveBlob(blob: Blob, filename: string): void {
  const href = URL.createObjectURL(blob)
  const link = Object.assign(document.createElement('a'), { href, download: filename })
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Revoke on the next tick: revoking synchronously can cancel the download (Safari, Firefox).
  setTimeout(() => URL.revokeObjectURL(href), 0)
}

// How long an image opened in a new tab keeps its blob URL; revoking it at once blanks the tab.
const OPENED_URL_TTL_MS = 60_000

/**
 * Opens an attachment as the server serves it, but with the token: an inline image in a new tab,
 * any other file (or an image the browser's popup blocker refused) as a download.
 */
export async function openAttachment(path: string, fallbackName: string): Promise<void> {
  const file = await fetchAttachment(path)
  const name = file.filename ?? fallbackName
  if (file.inline) {
    const href = URL.createObjectURL(file.blob)
    // No `noopener`: with it window.open returns null, so a blocked popup could not fall back to a
    // download. The tab holds only our own image blob, so there is no opener for a page to abuse.
    if (window.open(href, '_blank')) {
      setTimeout(() => URL.revokeObjectURL(href), OPENED_URL_TTL_MS)
      return
    }
    URL.revokeObjectURL(href)
  }
  saveBlob(file.blob, name)
}
