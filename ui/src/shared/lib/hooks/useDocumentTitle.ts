import { useEffect } from 'react'

/**
 * Sets `document.title` while the caller is mounted and puts the previous title back on unmount.
 * An undefined title (still loading, an error) leaves the current title alone.
 */
export const useDocumentTitle = (title: string | undefined) => {
  useEffect(() => {
    if (title === undefined) return
    const previous = document.title
    document.title = title
    return () => {
      document.title = previous
    }
  }, [title])
}
