import type { MouseEvent, ReactNode } from 'react'
import { Anchor, Typography, theme, type AnchorProps } from 'antd'
import type { DocSectionRef } from '@/entities/Doc'
import { useLanguageContext } from '@/shared/lib/language'
import { hasOutline, jumpToHeading, replaceHash } from './lib/outline'

const { Text } = Typography

type AnchorLinkItemProps = NonNullable<AnchorProps['items']>[number]

/** Level 2 and 3 sections, each level 3 nested under the level 2 before it (h1 and h4 left out). */
const outlineItems = (sections: DocSectionRef[]): AnchorLinkItemProps[] => {
  const items: AnchorLinkItemProps[] = []
  for (const section of sections) {
    if (section.level !== 2 && section.level !== 3) continue
    const item: AnchorLinkItemProps = {
      key: section.anchor,
      // Unencoded: AntD Anchor finds the target with getElementById on the raw text after `#`.
      href: `#${section.anchor}`,
      // Plain text: AntD renders it as React text, ellipsizes it and repeats it as the link's
      // `title`, so a long heading is still readable on hover.
      title: section.heading,
    }
    const parent = items.at(-1)
    if (section.level === 3 && parent) {
      parent.children = [...(parent.children ?? []), item]
    } else {
      items.push(item)
    }
  }
  return items
}

interface Props {
  sections: DocSectionRef[]
  /** Called after an item is followed (the drawer closes). */
  onNavigate?: (anchor: string) => void
}

/**
 * "On this page" (D-16, UI-SPEC Contract 6): the page's h2 and h3 sections as an AntD Anchor,
 * which highlights the section in view. A click jumps straight to the heading, focuses it and
 * sets the hash with replaceState (no history entry); headings and titles are React text.
 */
export const DocOutline = ({ sections, onNavigate }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  if (!hasOutline(sections)) return null

  const onClick = (event: MouseEvent<HTMLElement>, link: { title: ReactNode; href: string }) => {
    // Our own instant jump; AntD's animated scroll then has nowhere to go.
    event.preventDefault()
    const anchor = link.href.slice(1)
    jumpToHeading(anchor)
    replaceHash(anchor)
    onNavigate?.(anchor)
  }

  return (
    <nav aria-label={t('docs.onThisPage')} style={{ minWidth: 0 }}>
      <Text
        type="secondary"
        style={{ fontSize: token.fontSizeSM, display: 'block', marginBottom: 8 }}
      >
        {t('docs.onThisPage')}
      </Text>
      <Anchor
        affix={false}
        // Headings sit under the fixed header: the same 80px as their scroll-margin-top.
        targetOffset={80}
        replace
        items={outlineItems(sections)}
        onClick={onClick}
      />
    </nav>
  )
}
