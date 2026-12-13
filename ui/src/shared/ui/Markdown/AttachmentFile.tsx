import { useEffect, useState, type AnchorHTMLAttributes, type MouseEvent, type ReactNode } from 'react'
import { App, theme } from 'antd'
import { attachmentId, errorMessage, fetchAttachment, getErrorCode, openAttachment } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

const fallbackName = (path: string) => `attachment-${attachmentId(path) ?? 'file'}`

interface LinkProps extends Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'> {
  /** `/api/v1/attachments/{id}` (from `attachmentPath`). */
  href: string
  children?: ReactNode
}

/**
 * A markdown link to an attachment (R2 WR-01). A plain navigation carries no token and lands on a
 * raw 401, so a click (or a middle click) fetches the file with the token instead: an image opens
 * in a new tab, any other file downloads. The href stays the real path, for Copy link address.
 */
export const AttachmentLink = ({ href, children, ...rest }: LinkProps) => {
  const { message } = App.useApp()
  const { language } = useLanguageContext()
  const open = (e: MouseEvent<HTMLAnchorElement>) => {
    e.preventDefault()
    openAttachment(href, fallbackName(href)).catch((err: unknown) => {
      message.error(
        errorMessage(
          getErrorCode(err) ?? (err instanceof TypeError ? 'network_error' : undefined),
          language,
        ),
      )
    })
  }
  return (
    <a
      {...rest}
      href={href}
      onClick={open}
      onAuxClick={(e) => {
        if (e.button === 1) open(e)
      }}
    >
      {children}
    </a>
  )
}

interface ImageProps {
  /** `/api/v1/attachments/{id}` (from `attachmentPath`). */
  path: string
  alt?: string
  /** Inside a link: a failed image is text, never a link inside a link (WR-04). */
  inLink: boolean
}

/**
 * A markdown image of an attachment, such as a pasted screenshot (R2 WR-01): `<img src>` cannot
 * send the token, so the file is fetched with it and shown from an object URL, revoked when the
 * image unmounts or its path changes. A file that is not a PNG, JPEG, GIF or WebP by the server's
 * sniffing, or that fails to load, shows as a link to the file instead.
 */
export const AttachmentImage = ({ path, alt, inLink }: ImageProps) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  // Keyed by path, so a new path shows the placeholder again with no reset inside the effect.
  // `src: null`: the fetch failed or the file is no image.
  const [loaded, setLoaded] = useState<{ path: string; src: string | null } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    let objectUrl: string | null = null
    fetchAttachment(path, controller.signal)
      .then((file) => {
        if (controller.signal.aborted) return
        if (file.inline) objectUrl = URL.createObjectURL(file.blob)
        setLoaded({ path, src: objectUrl })
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoaded({ path, src: null })
      })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path])

  const label = alt || t('attachment.defaultAlt')
  if (loaded?.path !== path) {
    return <span style={{ color: token.colorTextTertiary }}>{t('attachment.loadingFile', { name: label })}</span>
  }
  if (loaded.src) {
    return <img src={loaded.src} alt={alt ?? ''} style={{ maxWidth: '100%', borderRadius: 4 }} />
  }
  if (inLink) return <>{label}</>
  return <AttachmentLink href={path}>{label}</AttachmentLink>
}
