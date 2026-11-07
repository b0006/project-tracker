import type { CSSProperties } from 'react'
import { Typography, theme } from 'antd'

interface Props {
  text: string
  /** Caps the block and scrolls inside it, e.g. `60vh` in the submit preview. */
  maxHeight?: CSSProperties['maxHeight']
}

/**
 * A read-only block of plain text exactly as the server sent it (UI-SPEC "ChannelText"): line
 * breaks kept (`pre-wrap`), body font, selectable, so what the reader sees is what gets copied
 * into a chat. The text is rendered as a React text node, never as HTML.
 */
export const ChannelText = ({ text, maxHeight }: Props) => {
  const { token } = theme.useToken()
  return (
    <Typography.Paragraph
      style={{
        whiteSpace: 'pre-wrap',
        overflowWrap: 'anywhere',
        fontFamily: token.fontFamily,
        background: token.colorFillQuaternary,
        border: `1px solid ${token.colorBorderSecondary}`,
        borderRadius: token.borderRadius,
        padding: 16,
        margin: 0,
        userSelect: 'text',
        maxHeight,
        overflow: maxHeight !== undefined ? 'auto' : undefined,
      }}
    >
      {text}
    </Typography.Paragraph>
  )
}
