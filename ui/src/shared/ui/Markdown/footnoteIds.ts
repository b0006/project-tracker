/** The sanitiser's prefix on every generated id (and aria-describedby). */
export const CLOBBER_PREFIX = 'user-content-'

/** The footnotes label's id as remark-rehype and the sanitiser leave it: the same in every
 * instance (remark-rehype does not prefix it), so Markdown renames it per instance. */
export const FOOTNOTE_LABEL_ID = `${CLOBBER_PREFIX}footnote-label`

/**
 * The prefix remark-rehype gives one Markdown instance's footnote ids, before the sanitiser adds
 * `user-content-` (R2 IN-02). Each instance gets its own, so footnotes in a comment never jump to
 * the ticket body's or the doc body's. A doc body keeps a fixed one (`Doc-`), so a footnote deep
 * link still lands after a reload. Both start with a capital letter: a heading slug is always
 * lowercase, so no heading can take a footnote's id (R2 IN-03).
 */
export const footnotePrefix = (docs: boolean, instanceId: string): string =>
  docs ? 'Doc-' : `Md${instanceId.replace(/[^A-Za-z0-9]/g, '')}-`

/** Whether a page anchor is a footnote, a footnote reference or the footnotes label. */
export const isFootnoteAnchor = (anchor: string): boolean =>
  /^user-content-(?:Doc|Md[A-Za-z0-9]*)-/.test(anchor)
