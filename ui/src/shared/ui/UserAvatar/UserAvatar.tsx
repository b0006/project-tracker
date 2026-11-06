import { Avatar } from 'antd'
import type { AvatarProps } from 'antd'

interface Props {
  name: string
  size?: AvatarProps['size']
  /** Chosen hex color (e.g. `#faad14`). Falls back to a deterministic hash of `name`. */
  color?: string | null
}

function initial(name: string): string {
  const t = name.trim()
  if (!t) return '?'
  return t[0].toUpperCase()
}

const PALETTE = [
  '#f56a00', '#7265e6', '#ffbf00', '#00a2ae',
  '#1677ff', '#52c41a', '#eb2f96', '#722ed1',
  '#13c2c2', '#fa541c',
]

function colorFor(name: string): string {
  let h = 0
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0
  return PALETTE[h % PALETTE.length]
}

export const UserAvatar = ({ name, size = 'default', color }: Props) => (
  <Avatar
    size={size}
    style={{ backgroundColor: color ?? colorFor(name), color: '#fff', fontWeight: 600 }}
  >
    {initial(name)}
  </Avatar>
)
